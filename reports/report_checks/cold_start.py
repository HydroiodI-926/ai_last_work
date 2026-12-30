"""复核补充实验。运行 python -B reports/report_checks/cold_start.py --check。
默认只向标准输出写 JSON，选择 --check 才对照归档。本脚本不改动线上排序。
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
import hashlib
import json
from pathlib import Path
import sys

import numpy as np

BASE = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(BASE / p) for p in ("ml", "scripts", "reports/rec/original")]
import data
import train
import recommend as current
import recommend_original as original
from experiment_recommendation import ranking_hits
from legacy_neighbors import TieOrder

SEEDS = tuple(range(52, 72))
K = 10
# 固定参数，不从下述留出结果调权重或筛选种子。
PARAMS = dict(k=16, alpha=0.6, epochs=40, seed=42)


def friend_knn(scores, r_train, w, cold):
    """只调整训练互动不足 3 的行。先按个人历史篇数标准化，再对有互动的好友加权。"""
    degree = r_train.sum(axis=1)
    unit = scores.astype(np.float64) / np.maximum(degree[:, None], 1)
    combined = scores.astype(np.float64).copy()
    for u in np.flatnonzero(cold):
        weights = w[u].astype(np.float64) * (degree > 0)
        if weights.sum() > 0:
            social = (weights / weights.sum()) @ unit
            combined[u] = (unit[u] + social) / 2 if degree[u] else social
    return combined


def predictions(train_r, w, users, items):
    cold = train_r.sum(axis=1) < 3
    scores = {}
    scores["item"] = current.ItemKNN(topk=30).fit(train_r).score(train_r)
    for key, module in (("old", original), ("fixed", current)):
        kwargs = {"objective": "positive"} if module is current else {}
        scores[key] = module.SocialMF(**PARAMS, **kwargs).fit(train_r, w).score(train_r)
    scores["weighted"] = scores["fixed"].copy()
    scores["group"] = scores["fixed"].copy()
    groups = np.array([u["group_id"] for u in users])
    cats = np.array([it["category"] for it in items])
    for u in np.flatnonzero(cold):
        scores["weighted"][u] = w[u].astype(np.float64) @ scores["fixed"]
        same = groups == groups[u]
        same[u] = False
        freq = train_r[same].sum(axis=0)
        scores["group"][u] = [freq[cats == c].sum() for c in cats]
    scores["friend_item"] = friend_knn(scores["item"], train_r, w, cold)
    if not np.array_equal(scores["friend_item"][~cold], scores["item"][~cold]):
        raise ValueError("非冷启动用户的分数发生变化")
    return cold, scores


def legacy_hits(a, b, scores, choices, method, users):
    """先按旧实现对整行排序，再过滤训练项。仅对第十位同分的行保留顺序。"""
    hits = np.zeros(len(a), dtype=int)
    for i in users:
        row = scores[i]
        candidates = np.flatnonzero(a[i] == 0)
        ranked = np.argsort(row)[::-1]
        ranked = ranked[a[i, ranked] == 0]
        selected = ranked[:K]
        if len(ranked) > K and row[ranked[K-1]] == row[ranked[K]]:
            # 下标相对于该用户按帖子编号升序的未互动候选集合。
            order = np.searchsorted(candidates, ranked)
            keep = choices.select(f"{method}:{i}", -row[candidates], order, K)
            selected = candidates[keep]
        hits[i] = int(b[i, selected].sum())
    return hits


def trial(seed, r, w, d, tie, saved=None):
    choices = TieOrder(saved)
    a, b = train._leave_out(r, ratio=0.2, seed=seed)
    if (a * b).any() or not np.array_equal(a + b, r):
        raise ValueError("留出数据有重合或遗漏")
    cold, scores = predictions(a, w, d["users"], d["items"])
    row = {"seed": seed, "cold_users": int(cold.sum()), "cold_positives": int(b[cold].sum()),
           "train_entries": int(a.sum()), "test_entries": int(b.sum()),
           "test_sha256": hashlib.sha256(b.astype("uint8").tobytes()).hexdigest(),
           "hits": {}, "cold_hits_both_ties": {}}
    users = range(len(a)) if tie == "numpy_argsort_desc" else np.flatnonzero(cold)
    for name, s in scores.items():
        current_hits = ranking_hits(a, b, s, k=K, tie_rule="item_id_asc")
        historical = legacy_hits(a, b, s, choices, name, users)
        row["cold_hits_both_ties"][name] = {
            "item_id_asc": int(current_hits[cold].sum()),
            "numpy_argsort_desc": int(historical[cold].sum()),
        }
        counts = historical if tie == "numpy_argsort_desc" else current_hits
        row["hits"][name] = {"all": int(counts.sum()), "cold": int(counts[cold].sum())}
    live = ranking_hits(a, b, scores["group"], k=K, tie_rule="numpy_argsort_desc")
    return row, choices.finish(), int(live[cold].sum())


def run(saved=None, jobs=1):
    d = data.load_all(str(BASE / "data"))
    n = len(d["users"])
    r = data.build_matrix(d["inter"], n, len(d["items"]))
    w = np.zeros((n, n), dtype=np.float32)
    for i, j, weight in data.social_edges(d["social"], n):
        w[i, j] = w[j, i] = weight
    # 先核对原协议。该条与新 20 次对照不混合，原算法沿用旧同分顺序。
    seeds = (42, *SEEDS)
    args = [(s, r, w, d, "numpy_argsort_desc" if s == 42 else "item_id_asc",
             None if saved is None else saved[str(s)]) for s in seeds]
    if jobs == 1:
        trials = [trial(*args_one) for args_one in args]
    else:
        with ProcessPoolExecutor(max_workers=jobs) as pool:
            futures = [pool.submit(trial, *item) for item in args]
            trials = [job.result() for job in futures]
    original_run = trials[0][0]
    orders = {str(seed): result[1] for seed, result in zip(seeds, trials, strict=True)}
    archive = json.loads((BASE / "reports/rec/eval_summary.json").read_text("utf8"))
    for key, variant in [("old", "original"), ("fixed", "fix_social"),
                       ("weighted", "cold_neighbor_score_avg"), ("group", "cold_group_category_prior")]:
        if original_run["hits"][key]["cold"] != archive["variants"][variant]["cold_hits_20"]:
            raise ValueError("首轮记录核对失败 " + key)
    records = [result[0] for result in trials[1:]]
    if any(row["cold_users"] != 20 or row["cold_positives"] != 17 for row in records):
        raise ValueError("冷启动分母变化")
    summary = {}
    for model in records[0]["hits"]:
        h = [z["hits"][model]["cold"] for z in records]
        all_hits = sum(z["hits"][model]["all"] for z in records)
        summary[model] = {"cold_hits": sum(h), "cold_p10": round(sum(h) / (20*K*len(records)), 8),
                          "all_hits": all_hits, "all_p10": round(all_hits / (n*K*len(records)), 8),
                          "per_split_range": [min(h), max(h)]}
    tied_results = {
        t: {name: sum(z["cold_hits_both_ties"][name][t] for z in records)
            for name in summary}
        for t in ("numpy_argsort_desc", "item_id_asc")
    }
    paired = {}
    for key, ref in (("fixed", "old"), ("weighted", "fixed"), ("group", "fixed"),
                     ("friend_item", "item"), ("friend_item", "fixed")):
        diffs = [a["hits"][key]["cold"] - a["hits"][ref]["cold"] for a in records]
        paired[key + "_vs_" + ref] = {"win": sum(x>0 for x in diffs), "tie": diffs.count(0),
                                      "loss": sum(x<0 for x in diffs)}
    if saved is not None:
        print("同组先验，20 轮旧版本机", sum(t[2] for t in trials[1:]),
              "旧版同分重放", tied_results["numpy_argsort_desc"]["group"],
              "按编号排序", tied_results["item_id_asc"]["group"])
    return {"legacy_neighbors": orders, "training": PARAMS, "holdout": "per-user 20%, same 320 users, exclude train interactions",
            "fixed_seed42_numpy_ties": original_run, "order": "descending raw score, then ascending item ID",
            "origin": "D1 and D3 only; group uses generated group_id; friend_item never reads group_id",
            "seeds": list(SEEDS), "summary": summary, "paired": paired,
            "cold_hits_by_tie_rule": tied_results, "runs": records}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--jobs", type=int, choices=range(1, 9), default=4,
                        help="独立留出实验的并行进程数，使用 1 可串行运行")
    args = parser.parse_args()
    if args.check:
        archive = json.loads((HERE / "cold_start.json").read_text(encoding="utf8"))
        result = run(archive["legacy_neighbors"], jobs=args.jobs)
        if result != archive:
            raise SystemExit("冷启动结果与存档不一致，请检查版本、输入和同分排序。")
        print("OK reports/report_checks/cold_start.json")
    else:
        print(json.dumps(run(jobs=args.jobs), ensure_ascii=False, indent=2))
