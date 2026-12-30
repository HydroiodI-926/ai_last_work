"""一键运行当前实现的课程实验。默认在 replay/ 下输出，保留原版 reports/。

用法:
  python ml/train.py --all            # 跑全部
  python ml/train.py --supervised     # 只跑有监督网格搜索
  python ml/train.py --recommend      # 只跑推荐对比
"""
import argparse
import json
import os
import time

import numpy as np

import cluster
import data as D
import llm_client
import recommend as RC
import supervised as SV

REPORT_DIR = os.path.join("replay", "baseline")


def _dump(name, obj):
    os.makedirs(REPORT_DIR, exist_ok=True)
    with open(f"{REPORT_DIR}/{name}.json", "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)


def _md(name, lines):
    os.makedirs(REPORT_DIR, exist_ok=True)
    with open(f"{REPORT_DIR}/{name}.md", "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


def metrics(y, p):
    acc = float((y == p).mean())
    f1s = []
    for c in sorted(set(y) | set(p)):
        tp = int(((y == c) & (p == c)).sum())
        fp = int(((y != c) & (p == c)).sum())
        fn = int(((y == c) & (p != c)).sum())
        f1s.append(2 * tp / (2 * tp + fp + fn) if tp else 0.0)
    return {"accuracy": round(acc, 4), "macro_f1": round(float(np.mean(f1s)), 4)}


def run_supervised(d, features="count"):
    tr, te = D.train_test_split(list(range(len(d["texts"]))), 0.25, seed=7)
    X, y, vocab, labels = D.build_text_matrix(d["texts"], fit_indices=tr, features=features)
    Xtr, Xte, ytr, yte = X[tr], X[te], y[tr], y[te]
    rows = []
    for name, kw_grid in [("logreg", {"lr": [0.2, 0.5], "l2": [0.001, 0.01, 0.1]}),
                          ("knn", {"k": [3, 5, 9]}),
                          ("nb", {}),
                          ("tree", {"max_depth": [3, 6, 10]})]:
        keys = list(kw_grid)
        for combo in _grid(kw_grid):
            kw = dict(zip(keys, combo))
            t0 = time.time()
            m = SV.MODELS[name](**kw).fit(Xtr, ytr)
            mt = metrics(yte, m.predict(Xte))
            rows.append({"model": name, **kw, **mt, "sec": round(time.time() - t0, 2)})
    rows.sort(key=lambda r: -r["macro_f1"])
    _dump("supervised", {"features": features, "n_features": len(vocab), "labels": labels, "n_train": len(tr), "n_test": len(te),
                         "results": rows})
    _md("supervised", ["# 有监督模型基线", "",
                       f"训练 {len(tr)} 条 / 测试 {len(te)} 条, 标签 {labels}", "",
                       "| 模型 | 参数 | Accuracy | Macro-F1 | 耗时(s) |",
                       "|---|---|---|---|---|"] +
                      [f"| {r['model']} | {({k: v for k, v in r.items() if k not in ('model','accuracy','macro_f1','sec')})} "
                       f"| {r['accuracy']} | {r['macro_f1']} | {r['sec']} |" for r in rows])
    return rows


def _grid(spec):
    if not spec:
        return [()]
    out = [()]
    for v in spec.values():
        out = [c + (x,) for c in out for x in v]
    return out


def run_cluster(d):
    R = D.build_matrix(d["inter"], len(d["users"]), len(d["items"]))
    X = R / (np.linalg.norm(R, axis=1, keepdims=True) + 1e-9)
    res = cluster.choose_k(X, ks=(2, 3, 4, 5, 6, 8))
    best = max(res, key=lambda r: r[1])
    _dump("cluster", {"grid": [{"k": k, "silhouette": round(s, 4), "inertia": round(i, 1)}
                               for k, s, i in res],
                      "best_k": best[0], "best_silhouette": round(best[1], 4)})
    _md("cluster", ["# K-Means 用户分群", "", "| k | silhouette | inertia |", "|---|---|---|"] +
                   [f"| {k} | {round(s, 4)} | {round(i, 1)} |" for k, s, i in res] +
                   ["", f"最优 k = {best[0]} (silhouette={round(best[1], 4)})"])


def _leave_out(R, ratio=0.2, seed=42):
    """按用户留出一部分交互作为测试集, 返回 (R_train, R_test)。"""
    rng = np.random.default_rng(seed)
    Rtr, Rte = np.zeros_like(R), np.zeros_like(R)
    for i in range(R.shape[0]):
        idx = np.where(R[i] > 0)[0]
        if len(idx) < 2:
            Rtr[i, idx] = R[i, idx]
            continue
        rng.shuffle(idx)
        cut = max(1, int(len(idx) * ratio))
        Rte[i, idx[:cut]] = 1.0
        Rtr[i, idx[cut:]] = 1.0
    return Rtr, Rte


def run_recommend(d, epochs=40, objective="full"):
    users, items = d["users"], d["items"]
    R = D.build_matrix(d["inter"], len(users), len(items))
    Rtr, Rte = _leave_out(R)
    W = np.zeros((len(users), len(users)), dtype=np.float32)
    for a, b, w in D.social_edges(d["social"], len(users)):
        W[a, b] = W[b, a] = w
    out = {}
    for name, model in [("popularity", RC.Popularity()),
                        ("itemknn", RC.ItemKNN(topk=30)),
                        ("mf", RC.MF(k=16, epochs=epochs, seed=42, objective=objective)),
                        ("socialmf", RC.SocialMF(k=16, epochs=epochs, alpha=0.6, seed=42, objective=objective))]:
        t0 = time.time()
        model.fit(Rtr) if name != "socialmf" else model.fit(Rtr, W)
        S = model.score(Rtr)
        p10 = RC.precision_at_k(Rtr, Rte, S, 10)
        r10 = RC.recall_at_k(Rtr, Rte, S, 10)
        cp, nc = RC.cold_start_users(Rtr, Rte, S, 10)
        out[name] = {"p@10": round(p10, 4), "r@10": round(r10, 4),
                     "cold_p@10": round(cp, 4), "cold_users": nc,
                     "sec": round(time.time() - t0, 1)}
    for key in ("mf", "socialmf"):
        out[key]["objective"] = objective
    _dump("recommend", out)
    _md("recommend", ["# 推荐算法对比（至少两次互动者留出 20%，向下取整且至少留一条）", "",
                      "| 算法 | P@10 | R@10 | 冷启动 P@10 | 冷启动用户数 | 耗时(s) |",
                      "|---|---|---|---|---|---|"] +
                     [f"| {k} | {v['p@10']} | {v['r@10']} | {v['cold_p@10']} | {v['cold_users']} | {v['sec']} |"
                      for k, v in out.items()])


def evidence_counts(texts, predictions):
    """分别统计全部消息里有非空原文摘录的条数，及风险判定中能按下标定位的条数。"""
    excerpts = risks = located = degraded = 0
    for row, pred in zip(texts, predictions, strict=True):
        text, fragment = row["text"], pred["evidence"]
        excerpts += int(bool(fragment) and fragment in text)
        degraded += int(pred["status"] == "degraded")
        if pred["label"] == "normal":
            continue
        risks += 1
        pos = pred["evidence_span"]
        if pos and 0 <= pos[0] < pos[1] <= len(text) and text[pos[0]:pos[1]] == fragment:
            located += 1
    return {"evidence_in_text": f"{excerpts}/{len(texts)}",
            "risk_located": located, "risk_total": risks,
            "risk_location_rate": located / risks if risks else None, "degraded": degraded}


def run_llm(d):
    cli = llm_client.LLMClient()
    texts = d["texts"][:200]
    t0 = time.time()
    preds = [cli.moderate(t["text"]) for t in texts]
    y = np.array([t["label"] for t in texts])
    p = np.array([r["label"] for r in preds])
    mt = metrics(y, p)
    ev = evidence_counts(texts, preds)
    risk = f"{ev['risk_located']}/{ev['risk_total']}" if ev["risk_total"] else "无风险判定"
    out = {"backend": cli.backend, "model": cli.model, **mt, **ev,
           "sec": round(time.time() - t0, 1)}
    _dump("llm", out)
    _md("llm", ["# 大模型审核模块基线", "",
                f"- 后端: {cli.backend} / 模型: {cli.model}",
                f"- Accuracy: {mt['accuracy']}, Macro-F1: {mt['macro_f1']}",
                f"- 有非空原文摘录的消息占全部消息 {ev['evidence_in_text']}",
                f"- 风险判定中能按下标定位的证据 {risk}，降级消息共 {ev['degraded']} 条",
                f"- 200 条耗时: {out['sec']}s"])


def main():
    global REPORT_DIR
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="data", help="课程 CSV 目录")
    ap.add_argument("--out", default=REPORT_DIR, help="结果目录，默认 replay/baseline")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--supervised", action="store_true")
    ap.add_argument("--cluster", action="store_true")
    ap.add_argument("--recommend", action="store_true")
    ap.add_argument("--llm", action="store_true")
    ap.add_argument("--epochs", type=int, default=40)
    ap.add_argument("--features", choices=("count", "binary", "bigram"), default="count",
                    help="单字计数、单字出现或单字与相邻双字")
    ap.add_argument("--objective", choices=("positive", "masked", "full"), default="full",
                    help="逐条正反馈、批量正反馈或批量全矩阵")
    a = ap.parse_args()
    REPORT_DIR = a.out
    original = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "reports")
    if os.path.normcase(os.path.realpath(REPORT_DIR)) == os.path.normcase(os.path.realpath(original)):
        ap.error("reports 根目录保存原版输出，请用其他 --out 目录")
    d = D.load_all(a.data)
    if a.all or a.supervised:
        run_supervised(d, a.features)
    if a.all or a.cluster:
        run_cluster(d)
    if a.all or a.recommend:
        run_recommend(d, a.epochs, a.objective)
    if a.all or a.llm:
        run_llm(d)
    print("done ->", REPORT_DIR)


if __name__ == "__main__":
    main()
