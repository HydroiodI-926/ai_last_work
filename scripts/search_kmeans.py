#!/usr/bin/env python
"""Day 2 / 2.2-2.3 — K-Means 超参数搜索入口（可独立执行）.

用法（cwd = ai_last_work-A 根）:
    python scripts/search_kmeans.py --data data --config configs/hparam.json --out reports/hparam

协议（冻结，docs/schema.md §3.2）:
  * R = ml/data.py:build_matrix(inter, 320, 60)（0/1 隐式反馈）
  * X = R / (np.linalg.norm(R, axis=1, keepdims=True) + 1e-9)   # ml/train.py:86 同一归一化
  * 候选 k: configs/hparam.json 的 kmeans.ks = (2,3,4,5,6,8)
  * 多种子: kmeans.seeds = 42..46；iters = 100
  * 每个 (k, seed) 记录: silhouette, 最终 inertia, n_iter（实际迭代轮数）, 逐轮 inertia 曲线

输出（--out = reports/hparam）:
  <out>/kmeans/search_log.csv        每个 (k, seed) 一行
  <out>/kmeans/summary_by_k.csv      按 k 聚合（跨种子均值等，供 Day 3 选参）
  <out>/kmeans/selected.json         聚合结果（Day 3 用）
  <out>/curves/kmeans/<combo_id>.csv 逐轮 inertia（来自实际迭代, 不是拟合公式）
  <out>/curves/index_kmeans.json     曲线清单
"""
import argparse
import csv
import json
import os
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _p in (os.path.join(ROOT, "ml"), ROOT):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import data as D  # noqa: E402
import cluster as C  # noqa: E402

KM_FIELDS = ["combo_id", "k", "seed", "iters", "status", "n_iter", "converged",
             "silhouette", "inertia", "sec", "curve_file"]
CURVE_FIELDS = ["iteration", "inertia"]


def main(argv=None):
    ap = argparse.ArgumentParser(description="Day 2 K-Means hyperparameter search (k x seed)")
    ap.add_argument("--data", default="data")
    ap.add_argument("--config", default="configs/hparam.json")
    ap.add_argument("--out", default="reports/hparam")
    args = ap.parse_args(argv)

    with open(args.config, encoding="utf-8") as f:
        cfg = json.load(f)
    kc = cfg["kmeans"]
    ks = [int(x) for x in kc["ks"]]
    seeds = [int(x) for x in kc["seeds"]]
    iters = int(kc["iters"])

    d = D.load_all(args.data)
    inter = d["inter"]
    R = D.build_matrix(inter, len(d["users"]), len(d["items"]))
    X = R / (np.linalg.norm(R, axis=1, keepdims=True) + 1e-9)

    out = args.out
    os.makedirs(os.path.join(out, "kmeans"), exist_ok=True)
    os.makedirs(os.path.join(out, "curves", "kmeans"), exist_ok=True)

    rows = []
    curve_index = []
    idx = 0
    for k in ks:
        for seed in seeds:
            cid = "km%02d" % idx
            idx += 1
            curve_rel = "curves/kmeans/%s.csv" % cid
            t0 = time.perf_counter()
            try:
                hist = []
                labels, centroids, inertia = C.kmeans(X, k, seed=seed, iters=iters, history=hist)
                sil = C.silhouette(X, labels)
                sec = time.perf_counter() - t0
                with open(os.path.join(out, curve_rel), "w", encoding="utf-8", newline="") as f:
                    w = csv.DictWriter(f, fieldnames=CURVE_FIELDS)
                    w.writeheader()
                    for h in hist:
                        w.writerow({"iteration": h["iter"], "inertia": round(float(h["inertia"]), 6)})
                curve_index.append({"combo_id": cid, "path": curve_rel, "n_rows": len(hist)})
                rows.append({
                    "combo_id": cid, "k": k, "seed": seed, "iters": iters, "status": "ok",
                    "n_iter": len(hist), "converged": (len(hist) < iters),
                    "silhouette": round(float(sil), 6), "inertia": round(float(inertia), 4),
                    "sec": round(sec, 4), "curve_file": curve_rel,
                })
            except Exception as e:
                sec = time.perf_counter() - t0
                rows.append({"combo_id": cid, "k": k, "seed": seed, "iters": iters,
                             "status": "failed", "n_iter": "", "converged": "",
                             "silhouette": "", "inertia": "", "sec": round(sec, 4),
                             "curve_file": "", "error": repr(e)})
                print("FAILED", cid, repr(e))

    with open(os.path.join(out, "kmeans", "search_log.csv"), "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=KM_FIELDS)
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in KM_FIELDS})

    # ---- 按 k 聚合（跨种子）----
    by_k = {}
    for r in rows:
        if r["status"] == "ok":
            by_k.setdefault(int(r["k"]), []).append(r)
    summary = []
    for k in ks:
        rs = by_k.get(k, [])
        sils = [float(r["silhouette"]) for r in rs]
        ines = [float(r["inertia"]) for r in rs]
        nits = [int(r["n_iter"]) for r in rs]
        s42 = next((float(r["silhouette"]) for r in rs if int(r["seed"]) == 42), None)
        summary.append({
            "k": k, "n_seeds": len(rs),
            "mean_silhouette": round(float(np.mean(sils)), 6) if sils else "",
            "max_silhouette": round(float(np.max(sils)), 6) if sils else "",
            "min_silhouette": round(float(np.min(sils)), 6) if sils else "",
            "std_silhouette": round(float(np.std(sils)), 6) if sils else "",
            "mean_inertia": round(float(np.mean(ines)), 2) if ines else "",
            "mean_n_iter": round(float(np.mean(nits)), 2) if nits else "",
            "seed42_silhouette": s42 if s42 is not None else "",
        })
    with open(os.path.join(out, "kmeans", "summary_by_k.csv"), "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(summary[0].keys()))
        w.writeheader()
        w.writerows(summary)

    best = max(summary, key=lambda r: (float(r["mean_silhouette"] or -1), -int(r["k"])))
    sel = {
        "task": "Day 2 / 2.2 K-Means 多种子聚合 (供 Day 3 选参)",
        "criterion": "max mean_silhouette across seeds",
        "best_k_by_mean_silhouette": best["k"],
        "best_mean_silhouette": best["mean_silhouette"],
        "per_k": summary,
        "note": "seed=42 一列是 docs/schema.md §3.2 基线协议的单种子参考值",
    }
    with open(os.path.join(out, "kmeans", "selected.json"), "w", encoding="utf-8") as f:
        json.dump(sel, f, ensure_ascii=False, indent=2)

    with open(os.path.join(out, "curves", "index_kmeans.json"), "w", encoding="utf-8") as f:
        json.dump({"kind": "kmeans", "curves": curve_index}, f, ensure_ascii=False)

    print("search_kmeans: %d combos (%d k x %d seeds), best_k_by_mean_silhouette=%s mean_silhouette=%s"
          % (len(rows), len(ks), len(seeds), best["k"], best["mean_silhouette"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
