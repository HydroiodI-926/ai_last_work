#!/usr/bin/env python
"""Day 3 / 3.1 — 选参的跨种子稳定性证据（只用 675 train pool，绝不碰 225 封存 test）。

做两件事：
  1) LR: 在 675 train pool 内，用多个 validation split seed 重新切 540/135，
     对所有 30 个 l2 x lr 组合重跑（只读 X/y 与 train pool 的索引）。
  2) K-Means: 读 Day 2 的 kmeans/search_log.csv（k x 5 seeds）汇总每个 seed 的 best k。

❌ 不读取/不使用 `reports/hparam/lr/split.json` 的 test_idx（225）；不重跑 search_lr.py
   （它会再次评估封存测试集）。本脚本不调用封存测试集任何指标。

用法（cwd = ai_last_work-A）:
    python scripts/selection_stability.py --data data --config configs/hparam.json --out reports/hparam
输出:
    <out>/selection_stability.json
    <out>/selection_stability.csv         # LR 30 组合跨 seed 汇总
    <out>/selection_stability_kmeans.csv  # k 跨 seed 汇总（来自 Day 2 search_log）
"""
import argparse
import csv
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _p in (os.path.join(ROOT, "ml"), ROOT):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import data as D  # noqa: E402
import supervised as SV  # noqa: E402

# 预先固定的额外 validation split 种子（原 seed 20261217 来自 configs/hparam.json）
EXTRA_VALIDATION_SEEDS = [20261218, 20261219, 20261220, 20261221]


def _macro_f1(y_true, y_pred):
    """与 ml/train.py:metrics() 同口径的 macro-F1。"""
    y_true = np.asarray(y_true)
    y_pred = np.asarray(y_pred)
    f1s = []
    for c in set(y_true.tolist()):
        tp = int(((y_true == c) & (y_pred == c)).sum())
        fp = int(((y_true != c) & (y_pred == c)).sum())
        fn = int(((y_true == c) & (y_pred != c)).sum())
        f1s.append(2 * tp / (2 * tp + fp + fn) if tp else 0.0)
    return float(np.mean(f1s))


def main(argv=None):
    ap = argparse.ArgumentParser(description="Day 3 / 3.1 cross-seed selection stability")
    ap.add_argument("--data", default="data")
    ap.add_argument("--config", default="configs/hparam.json")
    ap.add_argument("--out", default="reports/hparam")
    args = ap.parse_args(argv)

    with open(args.config, encoding="utf-8") as f:
        cfg = json.load(f)
    lc = cfg["lr"]
    epochs = int(lc["epochs"])
    grid = [(float(a), float(b)) for a in lc["grid"]["l2"] for b in lc["grid"]["lr"]]
    val_seeds = [int(lc["validation_seed"])] + EXTRA_VALIDATION_SEEDS

    with open(os.path.join(args.out, "lr", "search_log.csv"), encoding="utf-8", newline="") as f:
        srows = list(csv.DictReader(f))
    # Day 2 的 val 分数（seed 20261217 时）用于对照
    day2 = {r["combo_id"]: r for r in srows}
    combo_ids = [r["combo_id"] for r in srows]

    d = D.load_all(args.data)
    X, y, vocab, labels = D.build_text_matrix(d["texts"])
    X = np.asarray(X, dtype=np.float64)
    y = np.asarray(y)

    # 只取 675 train pool —— 与 Day2 split.json 的 train_pool_idx 一致；不使用 test_idx
    tr_pool, te_idx = D.train_test_split(list(range(len(y))), lc["test_ratio"], seed=int(lc["split_seed"]))
    assert len(tr_pool) == 675 and len(te_idx) == 225
    # 安全断言：以下所有索引都不在 te_idx 中
    tr_pool_set = set(int(i) for i in tr_pool)
    assert not (tr_pool_set & set(int(i) for i in te_idx))

    per_seed = {}
    for seed in val_seeds:
        sub_fit, sub_val = D.train_test_split(list(range(len(tr_pool))),
                                               lc["validation_ratio"], seed=seed)
        fit_idx = [tr_pool[i] for i in sub_fit]
        val_idx = [tr_pool[i] for i in sub_val]
        assert not (set(fit_idx) & set(te_idx)) and not (set(val_idx) & set(te_idx))
        Xf, yf, Xv, yv = X[fit_idx], y[fit_idx], X[val_idx], y[val_idx]
        res = {}
        for cid, (l2, lr) in zip(combo_ids, grid):
            m = SV.LogisticRegression(lr=lr, epochs=epochs, l2=l2).fit(Xf, yf)
            f1 = _macro_f1(yv, m.predict(Xv))
            loss = float(m.loss(Xv, yv))
            res[cid] = {"val_macro_f1": round(f1, 6), "val_loss": round(loss, 6)}
        per_seed[seed] = res

    # 每个 seed 用与 Day2 相同的规则选一个 winner: max val_macro_f1 -> min val_loss -> combo_id
    per_seed_best = {}
    for seed in val_seeds:
        top = max(per_seed[seed][c]["val_macro_f1"] for c in combo_ids)
        pool = [c for c in combo_ids if per_seed[seed][c]["val_macro_f1"] == top]
        pool.sort(key=lambda c: (per_seed[seed][c]["val_loss"], c))
        per_seed_best[seed] = pool[0]

    rows = []
    for cid, (l2, lr) in zip(combo_ids, grid):
        f1s = [per_seed[s][cid]["val_macro_f1"] for s in val_seeds]
        losses = [per_seed[s][cid]["val_loss"] for s in val_seeds]
        rows.append({
            "combo_id": cid, "l2": l2, "lr": lr,
            "val_macro_f1_day2": float(day2[cid]["val_macro_f1"]),
            "val_macro_f1_mean": round(float(np.mean(f1s)), 6),
            "val_macro_f1_std": round(float(np.std(f1s)), 6),
            "val_macro_f1_min": round(float(np.min(f1s)), 6),
            "val_macro_f1_max": round(float(np.max(f1s)), 6),
            "val_loss_mean": round(float(np.mean(losses)), 6),
            "n_seeds": len(val_seeds),
        })
    rows.sort(key=lambda r: (-r["val_macro_f1_mean"], r["val_loss_mean"], r["combo_id"]))
    for i, r in enumerate(rows):
        r["rank_by_mean"] = i + 1

    # 选参稳定性：跨 seed winner 是否一致
    from collections import Counter
    winner_counts = Counter(per_seed_best.values())
    mean_best = rows[0]["combo_id"]

    # K-Means：读 Day2 search_log，按 seed 看 best k
    with open(os.path.join(args.out, "kmeans", "search_log.csv"), encoding="utf-8", newline="") as f:
        krows = list(csv.DictReader(f))
    kseeds = sorted(set(int(r["seed"]) for r in krows))
    by_seed_best_k = {}
    for s in kseeds:
        rs = [r for r in krows if int(r["seed"]) == s]
        best = max(rs, key=lambda r: float(r["silhouette"]))
        by_seed_best_k[str(s)] = int(best["k"])
    kmwins = Counter(by_seed_best_k.values())
    with open(os.path.join(args.out, "kmeans", "summary_by_k.csv"), encoding="utf-8", newline="") as f:
        ksum = list(csv.DictReader(f))

    out = {
        "task": "Day 3 / 3.1 cross-seed stability (validation-only, 675 train pool only)",
        "note": "从未使用 225 封存 test_idx；不重跑 search_lr.py；test 评估沿用 Day2 selection.json 的 1 次记录",
        "frozen_split": {"split_seed": int(lc["split_seed"]), "n_train_pool": 675,
                         "n_test_sealed": 225, "n_fit": 540, "n_val": 135},
        "validation_seeds": val_seeds,
        "extra_validation_seeds_source": "scripts/selection_stability.py:EXTRA_VALIDATION_SEEDS",
        "lr": {
            "candidate_count": len(rows),
            "epochs": epochs,
            "metric": "val_macro_f1 (macro-F1 on the 135-row validation split)",
            "per_seed_best": {str(k): v for k, v in per_seed_best.items()},
            "winner_counts": dict(winner_counts),
            "mean_rank1_combo": mean_best,
            "per_seed": {str(k): v for k, v in per_seed.items()},
            "rows": rows,
        },
        "kmeans": {
            "seeds": kseeds,
            "by_seed_best_k": by_seed_best_k,
            "winner_counts": dict(kmwins),
            "summary_by_k": ksum,
        },
    }
    with open(os.path.join(args.out, "selection_stability.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    with open(os.path.join(args.out, "selection_stability.csv"), "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    with open(os.path.join(args.out, "selection_stability_kmeans.csv"), "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(ksum[0].keys()))
        w.writeheader()
        w.writerows(ksum)

    print("selection_stability: lr candidates=%d seeds=%s mean_rank1=%s winner_counts=%s"
          % (len(rows), val_seeds, mean_best, dict(winner_counts)))
    print("kmeans by_seed_best_k=%s winner_counts=%s" % (by_seed_best_k, dict(kmwins)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
