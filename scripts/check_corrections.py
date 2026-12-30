"""检查生成、读取和建模的一致性。在临时目录重建新版，原始输入不写回。"""
import argparse
import json
import hashlib
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "ml"), str(ROOT / "scripts")]
import data
import recommend
import train
from experiment_classification import build_protocol_splits, normalize_template, LABEL_TEMPLATES
from experiment_recommendation import ranking_hits
from supervised import LogisticRegression
from legacy_neighbors import TieOrder

ARCHIVE = ROOT / "reports/report_checks/corrections.json"
INTENT = {t: label for label, patterns in LABEL_TEMPLATES.items() for t in patterns}
SEED = 20260101


def require(ok, message):
    if not ok:
        raise ValueError(message)


def check_data():
    raw = data.load_all(ROOT / "data", raw=True)
    d = data.load_all(ROOT / "data")
    with tempfile.TemporaryDirectory() as output:
        subprocess.run([sys.executable, "-B", str(ROOT / "scripts/gen_data.py"),
                        "--out", output, "--seed", str(SEED)], stdout=subprocess.DEVNULL, check=True)
        require(data.load_all(output, raw=True) == d, "生成器和默认读取结果不一致")
    for name in ("users", "items", "texts", "social"):
        require(raw[name] == d[name], name + " 意外改变")
    events = d["inter"]
    require(len(events) == 5290 and len(d["texts"]) == 900 and len(d["social"]) == 971,
            "课程规模不符")
    times = []
    start = datetime(2026, 3, 1)
    for old, event, ctx in zip(raw["inter"], events, d["context"], strict=True):
        require(all(old[k] == event[k] for k in old if k not in ("ts", "hour")), "非时间字段改变")
        ts = datetime.fromisoformat(event["ts"])
        times.append(ts)
        seconds = (ts - start).total_seconds()
        require(0 <= seconds < 14 * 86400 and
                60 * seconds == (datetime.fromisoformat(old["ts"]) - start).total_seconds(),
                "分钟偏移不匹配")
        require(all(ctx[k] == event[k] for k in ("user_id", "item_id", "hour", "device"))
                and int(ctx["hour"]) == ts.hour and int(ctx["is_evening"]) == (ts.hour >= 18)
                and int(ctx["is_weekend"]) == (ts.weekday() >= 5), "情境与互动不符")
    r = data.build_matrix(events, len(d["users"]), len(d["items"]))
    r0 = data.build_matrix(raw["inter"], len(d["users"]), len(d["items"]))
    require(np.array_equal(r, r0) and r.sum() == len(events), "互动矩阵改变或出现重复")
    noise = sum(int(e["is_noise"]) for e in events)
    require(noise == len(events) // 20, "误点标记数不符")
    for seed in range(42, 72):
        before, after = train._leave_out(r0, seed=seed), train._leave_out(r, seed=seed)
        require(all(np.array_equal(x, y) for x, y in zip(before, after)), "推荐划分改变")
    tr, te = train._leave_out(r, seed=42)
    cold = tr.sum(axis=1) < 3
    return d, r, {
        "seed": SEED, "interactions": len(events), "simulated_noise": noise,
        "raw_cold": int((r.sum(axis=1) < 3).sum()), "train_cold": int(cold.sum()),
        "cold_with_test": int((te[cold].sum(axis=1) > 0).sum()),
        "same_holdouts": list(range(42, 72)),
        "start": str(min(times)), "end": str(max(times)),
        "evening": sum(t.hour >= 18 for t in times), "weekend": sum(t.weekday() >= 5 for t in times),
        "source_label_changes": 0}


def classify(rows, fit, val, features="count", template_targets=False):
    """只在附加对照中替换拟合行的目标。验证行始终用原标签，所有输入特征只取文本。"""
    subset = [rows[i] for i in fit + val]
    if template_targets:
        for i in range(len(fit)):
            row = subset[i]
            subset[i] = dict(row, label=INTENT[normalize_template(row["text"])])
    x, y, vocab, _ = data.build_text_matrix(subset, fit_indices=range(len(fit)), features=features)
    x = x.astype(np.float64)
    n = len(fit)
    model = LogisticRegression(lr=0.1, l2=0.0001, epochs=400).fit(x[:n], y[:n])
    pred = model.predict(x[n:])
    scores = []
    for c in range(4):
        a, b = pred == c, y[n:] == c
        scores.append(2 * (a & b).sum() / max(1, a.sum() + b.sum()))
    return {"features": len(vocab), "correct": int((pred == y[n:]).sum()),
            "macro_f1": round(float(np.mean(scores)), 6)}


def text_controls(rows):
    for row in rows:
        diff = row["label"] != INTENT[normalize_template(row["text"])]
        require(row["label_source"] == ("groupB" if diff else "groupA"), "消息来源与生成句式不符")
    pool, test = data.train_test_split(list(range(len(rows))), 0.25, seed=7)
    fit, val = data.train_test_split(pool, 0.2, seed=20261217)
    splits = [("row", fit, val)] + [
        (s["split_id"], s["fit"], s["val"]) for s in build_protocol_splits(rows, pool)
        if s["protocol"] == "sentence_template"]
    trials = []
    for name, a, b in splits:
        require(not (set(a + b) & set(test)) and not set(a) & set(b), "分类划分泄漏")
        trial = {"split": name, "fit": len(a), "val": len(b)}
        for kind in ("count", "binary", "bigram"):
            trial[kind] = classify(rows, a, b, kind)
        trial["template_targets"] = classify(rows, a, b, template_targets=True)
        trials.append(trial)
    return {"split_seed": 7, "validation_seed": 20261217,
            "groupB": {name: sum(rows[i]["label_source"] == "groupB" for i in part)
                       for name, part in (("fit", fit), ("val", val), ("test", test))},
            "trials": trials,
            "template_macro_f1": {kind: round(float(np.mean([t[kind]["macro_f1"] for t in trials[1:]])), 6)
                                  for kind in ("count", "binary", "bigram", "template_targets")}}


def reconstruction(d, r):
    """与 20 次冷启动实验同一组留出。两种重构范围使用相同批量更新及同分规则。"""
    w = np.zeros((len(r), len(r)), dtype=np.float32)
    for i, j, weight in data.social_edges(d["social"], len(r)):
        w[i, j] = w[j, i] = weight
    records = []
    for seed in range(52, 72):
        a, b = train._leave_out(r, seed=seed)
        cold = a.sum(axis=1) < 3
        trial = {"seed": seed, "cold": int(cold.sum()), "hits": {}}
        for objective in ("masked", "full"):
            param = dict(k=16, epochs=40, seed=42, lr=0.01, lam=0.05, objective=objective)
            for key, model in (("MF", recommend.MF(**param).fit(a)),
                               ("SocialMF", recommend.SocialMF(**param, alpha=0.6).fit(a, w))):
                scores = model.score(a)
                require(np.isfinite(scores).all(), "矩阵分解未收敛")
                hits = ranking_hits(a, b, scores, tie_rule="item_id_asc")
                trial["hits"][key + "_" + objective] = {"cold": int(hits[cold].sum()),
                                                       "all": int(hits.sum())}
        records.append(trial)
    summary = {}
    for name in records[0]["hits"]:
        hits = sum(t["hits"][name]["cold"] for t in records)
        summary[name] = {"cold_hits": hits, "cold_p10": hits / (10 * sum(t["cold"] for t in records)),
                         "overall_p10": round(sum(t["hits"][name]["all"] for t in records)
                                              / (10 * len(r) * len(records)), 6)}
    return {"summary": summary, "records": records}


def original_epochs(d, r):
    """只改轮数。在相同划分下用归档原程序测量，检查三组参考数字能否重现。"""
    sys.path.insert(0, str(ROOT / "reports/rec/original"))
    import recommend_original as original
    a, b = train._leave_out(r, seed=42)
    w = np.zeros((len(r), len(r)), dtype=np.float32)
    for i, j, weight in data.social_edges(d["social"], len(r)):
        w[i, j] = w[j, i] = weight
    runs = []
    for epochs in (15, 25, 40):
        for name, model in (("MF", original.MF(epochs=epochs).fit(a)),
                            ("SocialMF", original.SocialMF(epochs=epochs).fit(a, w))):
            scores = model.score(a)
            runs.append({"model": name, "epochs": epochs,
                         "precision": round(original.precision_at_k(a, b, scores), 4),
                         "recall": round(original.recall_at_k(a, b, scores), 4),
                         "cold": round(original.cold_start_users(a, b, scores)[0], 4)})
    return runs


def knn_ties(texts, replay=None):
    """在相同的 675/225 行上统计零距离冲突及旧排序，验证新投票不受训练顺序影响。"""
    from supervised import KNN
    choices = TieOrder(replay)
    pool, test = data.train_test_split(list(range(len(texts))), 0.25, seed=7)
    x, y, _, labels = data.build_text_matrix(texts, fit_indices=pool)
    xt, yt = x[pool], y[pool]
    ties = []
    for i in test:
        same = np.all(xt == x[i], axis=1)
        if same.sum() > 3 and np.unique(yt[same]).size > 1:
            ties.append(texts[i]["text_id"])
    result = {"conflicting_exact_matches_over_3": len(ties), "samples": ties}
    # 两个 k 共用原版排序的前五名，保存的下标按种子 7 的训练行顺序解释。
    neighbors = []
    for i in test:
        dist = np.sqrt(((xt - x[i]) ** 2).sum(axis=1))
        idx = choices.select(texts[i]["text_id"], dist, np.argsort(dist), 5)
        neighbors.append((idx, dist[idx]))
    result["legacy_neighbors"] = choices.finish()
    for k in (3, 5):
        old = []
        for idx, distances in neighbors:
            votes = {}
            for j, distance in zip(idx[:k], distances[:k]):
                votes[yt[j]] = votes.get(yt[j], 0) + 1. / (distance + 1e-6)
            old.append(max(votes, key=votes.get))
        pred = KNN(k).fit(xt, yt).predict(x[test])
        reverse = KNN(k).fit(xt[::-1], yt[::-1]).predict(x[test])
        require(np.array_equal(pred, reverse), "KNN 训练顺序改变了投票")
        result[str(k)] = {"old": train.metrics(y[test], np.array(old)), "fixed": train.metrics(y[test], pred),
                          "changed": int((pred != old).sum()), "class_order": labels}
    return result


def run(replay=None):
    d, r, facts = check_data()
    paths = ("scripts/legacy_neighbors.py", "scripts/gen_data.py", "ml/data.py", "ml/recommend.py", "scripts/check_corrections.py",
             "scripts/experiment_classification.py", "scripts/experiment_recommendation.py",
             "ml/supervised.py", "ml/train.py", "reports/rec/original/recommend_original.py")
    digests = {p: hashlib.sha256((ROOT / p).read_bytes().replace(b"\r\n", b"\n")).hexdigest() for p in paths}
    knn = knn_ties(d["texts"], replay)
    if replay is not None:
        native = knn_ties(d["texts"])
        for k in ("3", "5"):
            require(native[k]["fixed"] == knn[k]["fixed"], "新版 KNN 随旧版排序改变")
            print(f"k={k} 旧版本机 {native[k]['old']['macro_f1']:.4f}，"
                  f"旧版同距重放 {knn[k]['old']['macro_f1']:.4f}，修正后 {knn[k]['fixed']['macro_f1']:.4f}")
    return {"sources_lf": digests, "course": facts, "classification": text_controls(d["texts"]),
            "reconstruction": reconstruction(d, r), "original_epochs": original_epochs(d, r),
            "knn": knn}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    if args.check:
        saved = json.loads(ARCHIVE.read_text(encoding="utf-8"))
        results = run(saved["knn"]["legacy_neighbors"])
        require(results == saved, "修正实验与存档不符")
        print("OK", ARCHIVE.relative_to(ROOT))
    else:
        print(json.dumps(run(), ensure_ascii=False, indent=2))
