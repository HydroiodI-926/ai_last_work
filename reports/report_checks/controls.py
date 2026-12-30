"""隔离 F05、F06 修复效果。固定现有搜索空间，在相同输入和划分上比较。
初版行为按 33cd7ed 的 ml/supervised.py 和 ml/cluster.py 复现。
"""
import argparse
from pathlib import Path
import json
import csv
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "ml"))
import cluster
import data
import supervised


def old_lr(x, y, rate, l2, epochs):
    """初始实现的偏置按均值更新，权重项按样本求和。"""
    w = np.zeros((x.shape[1], int(y.max()) + 1))
    b = np.zeros(w.shape[1])
    target = supervised._onehot(y, w.shape[1])
    for _ in range(epochs):
        residual = supervised._softmax(x @ w + b) - target
        w -= rate * (x.T @ residual + l2 * w)
        b -= rate * residual.mean(axis=0)
    return w, b


def f1(y, pred):
    # 使用课程的四类等权口径，保留六位小数核对搜索日志。
    scores = []
    for lab in np.unique(y):
        tp = ((y == lab) & (pred == lab)).sum()
        scores.append(2 * tp / ((y == lab).sum() + (pred == lab).sum()))
    return round(float(np.mean(scores)), 6)


def lr(rows):
    pool, _ = data.train_test_split(list(range(len(rows))), 0.25, seed=7)
    fit, val = data.train_test_split(pool, 0.2, seed=20261217)
    x, y, _, _ = data.build_text_matrix(rows, fit_indices=fit)
    x = x.astype(np.float64)
    out = []
    with (ROOT / "reports/hparam/lr/search_log.csv").open(encoding="utf-8-sig") as fh:
        for trial in csv.DictReader(fh):
            rate, decay = float(trial["lr"]), float(trial["l2"])
            epochs = int(trial["epochs"])
            w, bias = old_lr(x[fit], y[fit], rate, decay, epochs)
            old = f1(y[val], (x[val] @ w + bias).argmax(axis=1))
            model = supervised.LogisticRegression(lr=rate, l2=decay, epochs=epochs)
            pred = model.fit(x[fit], y[fit]).predict(x[val])
            new = f1(y[val], pred)
            if new != float(trial["val_macro_f1"]):
                raise ValueError("无法复现验证集指标 " + trial["combo_id"])
            out.append({"id": trial["combo_id"], "rate": rate, "l2": decay, "epochs": epochs,
                        "before": old, "after": new})
    diff = [r["after"] - r["before"] for r in out]
    return {"split": [7, 20261217], "fit": len(fit), "validation": len(val),
            "wins_ties_losses": [sum(v > 0 for v in diff), diff.count(0), sum(v < 0 for v in diff)],
            "best_before": max(x["before"] for x in out), "best_after": max(x["after"] for x in out),
            "lr02": next(x for x in out if x["id"] == "lr02"), "grid": out}


def kmeans_initial(x, k, seed):
    """按 33cd7ed 逐轮复现全零初始标签与停止条件。"""
    rng = np.random.default_rng(seed)
    x = np.asarray(x, dtype=np.float64)
    centers = x[rng.choice(len(x), k, replace=False)].copy()
    labels = np.zeros(len(x), dtype=int)
    for _ in range(100):
        new = ((x[:, None, :] - centers[None, :, :]) ** 2).sum(axis=2).argmin(axis=1)
        if np.array_equal(new, labels):
            break
        labels = new
        for j in range(k):
            if (labels == j).any():
                centers[j] = x[labels == j].mean(axis=0)
    return labels, centers, float(((x - centers[labels]) ** 2).sum())


def clustering(d):
    r = data.build_matrix(d["inter"], len(d["users"]), len(d["items"]))
    # 与 scripts/search_kmeans.py 使用相同的归一化。
    x = r / (np.linalg.norm(r, axis=1, keepdims=True) + 1e-9)
    runs = []
    with (ROOT / "reports/hparam/kmeans/search_log.csv").open(encoding="utf-8-sig") as fh:
        for trial in csv.DictReader(fh):
            k, seed = int(trial["k"]), int(trial["seed"])
            initial = kmeans_initial(x, k, seed)
            fixed = cluster.kmeans(x, k, seed=seed)
            old_s = round(cluster.silhouette(x, initial[0]), 6)
            new_s = round(cluster.silhouette(x, fixed[0]), 6)
            if new_s != float(trial["silhouette"]):
                raise ValueError("聚类结果与搜索日志不符 " + trial["combo_id"])
            runs.append({"seed": seed, "k": k, "same_clusters": bool(np.array_equal(initial[0], fixed[0])),
                         "silhouette_before": old_s, "silhouette_after": new_s})
    example = np.array([[0.0], [3.0], [6.0]])
    first = kmeans_initial(example, 1, 42)
    second = cluster.kmeans(example, 1, seed=42)
    return {"identical_partitions": sum(r["same_clusters"] for r in runs),
            "counterexample": {"x": [0, 3, 6], "k": 1, "seed": 42,
                               "centers": [float(first[1][0, 0]), float(second[1][0, 0])],
                               "inertia": [first[2], second[2]]}, "grid": runs}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    opt = parser.parse_args()
    files = data.load_all(str(ROOT / "data"))
    report = {"lr": lr(files["texts"]), "kmeans": clustering(files)}
    if opt.check:
        if report != json.loads(Path(__file__).with_suffix(".json").read_text("utf8")):
            raise SystemExit("修复前后对照与归档不符")
        print("OK", report["lr"]["wins_ties_losses"], report["kmeans"]["identical_partitions"])
    else:
        print(json.dumps(report, ensure_ascii=False, indent=2))
