"""只在 D2 的原训练池和补充训练语料上拟合，按旧场景选门槛。"""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import sys
from collections import Counter

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "ml"))
import audit_generalization as ag  # noqa: E402
from llm_client import offline_decision  # noqa: E402
from supervised import LogisticRegression  # noqa: E402

TRAIN = ROOT / "extensions/audit/train/audit_language.csv"
DEVELOPMENT = [ROOT / "extensions/audit/cases" / p for p in ("campus_audit_cases.csv", "campus_audit_holdout.csv")]
LOG = ROOT / "reports/llm/audit_selection.json"
THRESHOLDS = (0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 0.95)


def read_rows(path):
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def inputs():
    d2 = read_rows(ROOT / "data/texts.csv")
    split = json.loads((ROOT / "reports/hparam/lr/split.json").read_text(encoding="utf-8"))
    indices = split["train_pool_idx"]
    expected = np.random.default_rng(split["split_seed"]).permutation(len(d2))[:675].tolist()
    if indices != expected or set(indices) & set(split["test_idx"]):
        raise ValueError("原训练划分不匹配")
    additions = read_rows(TRAIN)
    dev = [r for f in DEVELOPMENT for r in read_rows(f)]
    train = [d2[i] for i in indices] + additions
    extra_texts = {ag.compact(r["text"])[0] for r in additions}
    if len(extra_texts) != len(additions) or extra_texts & {ag.compact(r["text"])[0] for r in d2 + dev}:
        raise ValueError("补充训练集存在重复或与旧材料混用")
    return train, dev, split["split_seed"]


def design_matrix(train):
    # 词频门槛、特征词表只由拟合样本决定。保留出现过的语境特征。
    vectors = [ag.features(ag.compact(r["text"])[0])[0] for r in train]
    counts = Counter(name for v in vectors for name in v)
    keys = sorted(k for k, n in counts.items() if n >= 3 or not k.startswith("字"))
    cols = {k: i for i, k in enumerate(keys)}
    X = np.zeros((len(train), len(keys)), dtype=np.float64)
    for i, vec in enumerate(vectors):
        for name, value in vec.items():
            if name in cols:
                X[i, cols[name]] = value
    y = np.array([ag.LABELS.index(r["label"]) for r in train])
    return X, y, keys


def make_model(learner, keys):
    return {"labels": list(ag.LABELS), "bias": learner.b_.round(6).tolist(),
            "weights": dict(zip(keys, learner.w_.round(6).tolist())), "threshold": 1.0}


def train_model():
    train, dev, seed = inputs()
    X, y, keys = design_matrix(train)
    grid, models = [], {}
    for lr in (0.1, 0.5):
        for l2 in (0.0001, 0.01):
            learner = LogisticRegression(lr=lr, l2=l2, epochs=400).fit(X, y)
            model = make_model(learner, keys)
            models[lr, l2] = model
            for threshold in THRESHOLDS:
                model["threshold"] = threshold
                predictions = [ag.classify(r["text"], offline_decision, model)[0] for r in dev]
                matrix = np.zeros((4, 4), dtype=int)
                for row, prediction in zip(dev, predictions):
                    matrix[ag.LABELS.index(row["label"]), ag.LABELS.index(prediction)] += 1
                divisor = np.maximum(matrix.sum(0) + matrix.sum(1), 1)
                grid.append({"lr": lr, "l2": l2, "threshold": threshold,
                             "normal_blocked": int(matrix[0, 1:].sum()),
                             "risk_allowed": int(matrix[1:, 0].sum()),
                             "macro_f1": round(float((2 * matrix.diagonal() / divisor).mean()), 6)})
    # 旧场景中正常消息最多新增 1 次误拦。在此范围内比较 F1，平手取更高阈值。
    best = min(grid, key=lambda r: (max(r["normal_blocked"] - 1, 0), -r["macro_f1"],
                                    r["normal_blocked"], -r["threshold"]))
    model = models[best["lr"], best["l2"]]
    model["threshold"] = best["threshold"]
    sources = [ROOT / "data/texts.csv", TRAIN] + DEVELOPMENT
    summary = {"train_n": len(train), "d2_train_n": 675, "split_seed": seed, "epochs": 400,
               "features": len(keys), "development": len(dev), "development_labels": dict(Counter(
                   r["label"] for r in dev)),
               "selection": "先限制正常误拦不超过1条，超出则先最小化超额。再按 Macro-F1 降序、误拦升序、阈值降序。",
               "sha256_lf": {f.relative_to(ROOT).as_posix(): hashlib.sha256(
                   f.read_text(encoding="utf-8").encode()).hexdigest() for f in sources},
               "best": best, "grid": grid}
    return model, summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true", help="重训并验证系数、搜索日志，不写文件")
    mode.add_argument("--save", action="store_true", help="保存模型系数和选择记录")
    args = parser.parse_args()
    output, report = train_model()
    if args.save:
        ag.MODEL.write_text(json.dumps(output, ensure_ascii=False, separators=(",", ":")) + "\n",
                            encoding="utf-8")
        LOG.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    else:
        saved = ag.load_model()
        if (saved["threshold"] != output["threshold"] or saved["weights"].keys() != output["weights"].keys()
                or saved["labels"] != output["labels"] or json.loads(LOG.read_text(encoding="utf-8")) != report):
            sys.exit("离线模型配置或验证结果有变化")
        for field in ("bias", "weights"):
            a, b = saved[field], output[field]
            if field == "weights":
                a, b = ([m[k] for k in output["weights"]] for m in (a, b))
            np.testing.assert_allclose(a, b, atol=1.1e-6, rtol=0)
    print("OK", report["train_n"], "rows", report["features"], "features", report["best"])
