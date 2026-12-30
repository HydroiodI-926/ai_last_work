#!/usr/bin/env python3
"""复核报告的数据、分群和 lr02。默认打印 JSON，--check 与已存汇总比对。"""
import argparse
import csv
import hashlib
import json
import math
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "reports/hparam"
sys.path.insert(0, str(ROOT / "ml"))
import cluster  # noqa: E402
import data as D  # noqa: E402
from supervised import LogisticRegression  # noqa: E402


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def check(actual, expected, field):
    """计数和顺序精确比较，浮点允许归档保留六位小数带来的舍入误差。"""
    if isinstance(actual, dict) and isinstance(expected, dict) and actual.keys() == expected.keys():
        for key in actual:
            check(actual[key], expected[key], f"{field}.{key}")
    elif isinstance(actual, float) and isinstance(expected, (int, float)):
        if not math.isclose(actual, expected, rel_tol=0, abs_tol=5e-7):
            raise SystemExit(f"{field}: {actual} != {expected}")
    elif actual != expected:
        raise SystemExit(f"{field} 与归档不一致")


def snapshot_id():
    # docs/schema.md 的原快照用 CRLF。仅在内存中统一行尾，兼容 Git 检出的 LF。
    hashes = {}
    for name in ("users", "items", "social", "interactions", "texts", "context"):
        path = ROOT / "data" / (name + ".csv")
        content = path.read_text(encoding="utf-8").replace("\n", "\r\n")
        hashes[path.name] = hashlib.sha256(content.encode()).hexdigest()
    return hashlib.sha256(json.dumps(hashes, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def data_facts(d):
    users, items, texts = d["users"], d["items"], d["texts"]
    rows, context = d["inter"], d["context"]
    ages = [int(u["age"]) for u in users]
    dwell = [int(r["dwell_sec"]) for r in rows]
    times = [datetime.fromisoformat(r["ts"]) for r in rows]
    noise = sum(int(r["is_noise"]) for r in rows)
    sources = Counter(t["label_source"] for t in texts)

    # 对齐 D1、D4 后用时间戳独立判定晚间和周六日。
    keys = ("user_id", "item_id", "hour", "device")
    check(len(context), len(rows), "context.rows")
    if any(c[k] != r[k] for c, r in zip(context, rows) for k in keys):
        raise SystemExit("context 与 interactions 未逐行对齐")
    if any(int(c["hour"]) != t.hour for c, t in zip(context, times)):
        raise SystemExit("context.hour 与 interactions.ts 不一致")
    flags = [int(c["is_weekend"]) for c in context]
    evening = [t.hour >= 18 for t in times]
    weekend = [t.weekday() >= 5 for t in times]
    return {
        "users": len(users), "age_range": [min(ages), max(ages)],
        "departments": dict(Counter(u["dept"] for u in users)),
        "items": len(items), "categories": dict(Counter(i["category"] for i in items)),
        "social_edges": len(d["social"]), "interactions": len(rows),
        "actions": dict(Counter(r["action"] for r in rows)),
        "dwell_sec_range": [min(dwell), max(dwell)],
        "ts_range": [str(min(times)), str(max(times))],
        "calendar_days_inclusive": (max(times).date() - min(times).date()).days + 1,
        "days_with_interactions": len({t.date() for t in times}),
        "is_noise_count": noise, "is_noise_rate": round(noise / len(rows), 6),
        "texts": len(texts), "distinct_texts": len({t["text"] for t in texts}),
        "labels": dict(Counter(t["label"] for t in texts)), "label_source": dict(sources),
        "groupB_rate": round(sources["groupB"] / len(texts), 6),
        "context": {
            "aligned_rows": len(flags), "is_weekend_ones": sum(flags),
            "hour_ge_18": sum(evening), "sat_or_sun": sum(weekend),
            "matches_hour_ge_18": sum(f == e for f, e in zip(flags, evening)),
            "matches_sat_or_sun": sum(f == w for f, w in zip(flags, weekend)),
            "mismatches_sat_or_sun": sum(f != w for f, w in zip(flags, weekend)),
            "flagged_on_sat_or_sun": sum(f and w for f, w in zip(flags, weekend)),
        },
    }


def kmeans_facts(d):
    users = d["users"]
    R = D.build_matrix(d["inter"], len(users), len(d["items"]))
    X = R / (np.linalg.norm(R, axis=1, keepdims=True) + 1e-9)
    seed, k, history = 42, 2, []
    labels, _, inertia = cluster.kmeans(X, k, seed=seed, history=history)
    groups = np.array([u["group_id"] for u in users])
    return {
        "source": "scripts/experiment_evidence.py:run_cluster",
        "features": "binary interaction matrix, row L2 normalized", "shape": list(X.shape),
        "seed": seed, "k": k, "cluster_sizes": np.bincount(labels, minlength=k).tolist(),
        "generation_group_by_cluster": {
            g: np.bincount(labels[groups == g], minlength=k).tolist() for g in sorted(set(groups))
        },
        "centroid_updates": len(history), "inertia": round(float(inertia), 6),
        "silhouette": round(cluster.silhouette(X, labels), 6),
    }


def lr_facts(texts, cfg):
    split = read_json(REPORT / "lr/split.json")
    selection = read_json(REPORT / "lr/selection.json")
    pool, test = D.train_test_split(list(range(len(texts))), cfg["test_ratio"], cfg["split_seed"])
    X, y, vocab, labels = D.build_text_matrix(texts, fit_indices=pool)
    X = X.astype(np.float64)
    fit, val = D.train_test_split(pool, cfg["validation_ratio"], cfg["validation_seed"])
    split_info = {"split_seed": cfg["split_seed"], "validation_seed": cfg["validation_seed"],
                  "test_ratio": cfg["test_ratio"], "validation_ratio": cfg["validation_ratio"],
                  "n_train_pool": len(pool), "n_test_sealed": len(test), "n_fit": len(fit), "n_val": len(val)}
    for key, value in {**split_info, "texts_n": len(y), "n_features": len(vocab), "label_order": labels,
                       "train_pool_idx": pool, "test_idx": test, "fit_idx": fit, "val_idx": val}.items():
        check(value, split[key], "split." + key)

    # 从原搜索日志复核并列组数与决胜次序，验证损失含 L2 惩罚。
    with (REPORT / "lr/search_log.csv").open(encoding="utf-8", newline="") as f:
        runs = [r for r in csv.DictReader(f) if r["status"] == "ok"]
    top = max(float(r["val_macro_f1"]) for r in runs)
    tied = [r for r in runs if float(r["val_macro_f1"]) == top]
    best = min(tied, key=lambda r: (float(r["val_loss"]), r["combo_id"]))
    params = {"lr": float(best["lr"]), "l2": float(best["l2"]), "epochs": int(best["epochs"])}
    check(len(runs), selection["candidate_count"], "candidate_count")
    check(best["combo_id"], selection["selected_combo"], "selected_combo")
    check(params, selection["selected_params"], "selected_params")
    check(top, selection["selected_metrics"]["val"]["macro_f1"], "val.macro_f1")
    check(float(best["val_loss"]), selection["selected_metrics"]["val"]["loss"], "val.loss")
    check(len(test), selection["sealed_test"]["n"], "sealed_test.n")

    # 按原选择在完整训练池重拟合。矩阵行是真实标签，列是预测标签。
    model = LogisticRegression(**params).fit(X[pool], y[pool])
    matrix = np.zeros((len(labels), len(labels)), dtype=int)
    np.add.at(matrix, (y[test], model.predict(X[test])), 1)
    f1 = 2 * matrix.diagonal() / (matrix.sum(axis=0) + matrix.sum(axis=1))
    scores = {"accuracy": float(matrix.trace() / len(test)), "macro_f1": float(f1.mean()),
              "loss": float(model.loss(X[test], y[test]))}
    for key, value in scores.items():
        check(value, selection["sealed_test"][key], "sealed_test." + key)
    return {
        "source": ["scripts/search_lr.py", "reports/hparam/lr/split.json",
                   "reports/hparam/lr/search_log.csv", "reports/hparam/lr/selection.json"],
        "features": "character counts, vocabulary fit on 675 training rows for the final model; 540 fit rows during selection",
        "shape": list(X.shape), "vocab_size": len(vocab), "split": split_info, "candidate_count": len(runs),
        "top_val_macro_f1": top, "tied_at_top": len(tied), "val_loss_with_l2": float(best["val_loss"]),
        "selected_combo": best["combo_id"], "params": params, "label_order": labels,
        "confusion_true_by_predicted": matrix.tolist(), "correct": int(matrix.trace()),
        "test": {key: round(value, 6) for key, value in scores.items()},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="复算并核对仓库汇总")
    args = parser.parse_args()
    cfg = read_json(ROOT / "configs/hparam.json")
    snapshot = snapshot_id()
    check(snapshot, cfg["data"]["snapshot_id"], "data.snapshot_id")
    d = D.load_all(ROOT / "data", raw=True)
    facts = {"source": "data/ (configs/hparam.json)", "snapshot_id_crlf": snapshot,
             "data": data_facts(d), "kmeans": kmeans_facts(d), "lr": lr_facts(d["texts"], cfg["lr"])}
    if args.check:
        check(facts, read_json(REPORT / "model_facts.json"), "model_facts")
        print("OK reports/hparam/model_facts.json")
        lr, km = facts["lr"], facts["kmeans"]
        print(f"{lr['selected_combo']} 命中 {lr['correct']}/{lr['split']['n_test_sealed']}，"
              f"Macro-F1={lr['test']['macro_f1']:.6f}")
        print(f"种子 {km['seed']}，k={km['k']}，人数 {km['cluster_sizes']}，"
              f"轮廓系数 {km['silhouette']:.6f}")
    else:
        print(json.dumps(facts, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
