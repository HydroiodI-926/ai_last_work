#!/usr/bin/env python3
"""推荐种子 42–51 的 10 次留出实验；模型初始化固定 seed=42。"""
import csv
from decimal import Decimal, ROUND_HALF_UP
import hashlib
import json
import platform
import subprocess
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "ml"))
import data as D  # noqa: E402
import recommend as RC  # noqa: E402
import train as T  # noqa: E402

RESULTS = ROOT / "results"
SEEDS = list(range(42, 52))


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def ranking_hits(R_train, R_test, scores, k=10, tie_rule="item_id_asc"):
    """返回逐用户命中数；同分排序口径显式记录，不改变候选池。"""
    hits = np.zeros(R_train.shape[0], dtype=int)
    for i in range(R_train.shape[0]):
        if tie_rule == "numpy_argsort_desc":
            ranked = [j for j in np.argsort(scores[i])[::-1] if R_train[i, j] == 0][:k]
        elif tie_rule == "item_id_asc":
            candidates = np.flatnonzero(R_train[i] == 0)
            ranked = sorted(candidates, key=lambda j: (-float(scores[i, j]), int(j)))[:k]
        else:
            raise ValueError(tie_rule)
        hits[i] = int(R_test[i, ranked].sum()) if ranked else 0
    return hits


def _stats(rows, numerator, denominator):
    """先用命中次数和分母计算每轮，再在汇总末尾四舍五入。"""
    values = [Decimal(r[numerator]) / Decimal(r[denominator]) for r in rows]
    mean = sum(values) / len(values)
    std = (sum((x - mean)**2 for x in values) / len(values)).sqrt()

    def rounded(x):
        return float(x.quantize(Decimal("0.000001"), rounding=ROUND_HALF_UP))

    return {"n": len(values), "mean": rounded(mean), "std_population": rounded(std),
            "min": rounded(min(values)), "max": rounded(max(values)),
            "values": [rounded(x) for x in values]}


def main():
    RESULTS.mkdir(exist_ok=True)
    data = D.load_all(str(ROOT / "data"))
    users, items = data["users"], data["items"]
    R = D.build_matrix(data["inter"], len(users), len(items))
    W = np.zeros((len(users), len(users)), dtype=np.float32)
    for a, b, weight in D.social_edges(data["social"], len(users)):
        W[a, b] = W[b, a] = weight
    runs, cold_rows, split_checks = [], [], []
    for split_seed in SEEDS:
        started = time.perf_counter()
        R_train, R_test = T._leave_out(R, ratio=0.2, seed=split_seed)
        holdout = np.argwhere(R_test > 0)
        holdout_sha = hashlib.sha256(
            ";".join("%d:%d" % (i, j) for i, j in holdout).encode("ascii")).hexdigest()
        cold = np.where((R_train > 0).sum(axis=1) < 3)[0]
        split_checks.append({
            "split_seed": split_seed, "train_pos": int(R_train.sum()), "test_pos": int(R_test.sum()),
            "overlap": int(((R_train > 0) & (R_test > 0)).sum()),
            "users_with_test_pos": int(((R_test > 0).sum(axis=1) > 0).sum()),
            "cold_users": len(cold),
            "cold_users_with_test_pos": int((R_test[cold].sum(axis=1) > 0).sum()),
            "holdout_sha256": holdout_sha,
        })
        factories = [
            ("popularity", lambda: RC.Popularity(), False),
            ("itemknn", lambda: RC.ItemKNN(topk=30), False),
            ("mf", lambda: RC.MF(k=16, epochs=40, seed=42, objective="positive"), False),
            ("socialmf_fixed", lambda: RC.SocialMF(k=16, epochs=40, alpha=0.6, seed=42, objective="positive"), True),
        ]
        for model_name, factory, social in factories:
            model = factory()
            model.fit(R_train, W) if social else model.fit(R_train)
            scores = model.score(R_train).astype(np.float64)
            for tie_rule in ("numpy_argsort_desc", "item_id_asc"):
                hits = ranking_hits(R_train, R_test, scores, 10, tie_rule)
                total_hits = int(hits.sum())
                run = {
                    "split_seed": split_seed, "init_seed": 42, "model": model_name,
                    "tie_rule": tie_rule, "k": 10, "epochs": 40 if model_name in ("mf", "socialmf_fixed") else "",
                    "n_users": len(users), "denominator_p_at_10": len(users) * 10,
                    "hits": total_hits, "p_at_10": total_hits / (len(users) * 10),
                    "recall_denominator": int(R_test.sum()),
                    "recall_at_10": total_hits / float(R_test.sum()),
                    "cold_users": len(cold), "cold_users_with_test_pos": int((R_test[cold].sum(axis=1) > 0).sum()),
                    "cold_denominator": len(cold) * 10, "cold_hits": int(hits[cold].sum()),
                    "cold_p_at_10": float(hits[cold].sum()) / (len(cold) * 10) if len(cold) else "",
                }
                runs.append(run)
                for user_index in cold:
                    cold_rows.append({
                        "split_seed": split_seed, "init_seed": 42, "model": model_name, "tie_rule": tie_rule,
                        "user_id": users[user_index]["user_id"],
                        "train_interactions": int((R_train[user_index] > 0).sum()),
                        "test_positives": int(R_test[user_index].sum()),
                        "has_test_positive": int(R_test[user_index].sum() > 0),
                        "hits_at_10": int(hits[user_index]), "k": 10,
                    })
        print("finished split", split_seed, "seconds", round(time.perf_counter() - started, 2), flush=True)
    run_fields = list(runs[0])
    with (RESULTS / "rec_runs.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=run_fields)
        writer.writeheader()
        writer.writerows(runs)
    with (RESULTS / "rec_cold_users.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(cold_rows[0]))
        writer.writeheader()
        writer.writerows(cold_rows)
    with (RESULTS / "rec_splits.json").open("w", encoding="utf-8") as handle:
        json.dump(split_checks, handle, ensure_ascii=False, indent=2)

    summary, pairwise = {}, {}
    for model_name in ("popularity", "itemknn", "mf", "socialmf_fixed"):
        for tie_rule in ("numpy_argsort_desc", "item_id_asc"):
            subset = [r for r in runs if r["model"] == model_name and r["tie_rule"] == tie_rule]
            key = model_name + "|" + tie_rule
            summary[key] = {
                "p_at_10": _stats(subset, "hits", "denominator_p_at_10"),
                "recall_at_10": _stats(subset, "hits", "recall_denominator"),
                "cold_p_at_10": _stats(subset, "cold_hits", "cold_denominator"),
            }
            summary[key]["cold_users_per_split"] = sorted({r["cold_users"] for r in subset})
            summary[key]["cold_users_with_test_pos_per_split"] = sorted({r["cold_users_with_test_pos"] for r in subset})
        for baseline in ("mf", "socialmf_fixed"):
            for tie_rule in ("numpy_argsort_desc", "item_id_asc"):
                left = {r["split_seed"]: r["hits"] for r in runs if r["model"] == "itemknn" and r["tie_rule"] == tie_rule}
                right = {r["split_seed"]: r["hits"] for r in runs if r["model"] == baseline and r["tie_rule"] == tie_rule}
                differences = [left[s] - right[s] for s in SEEDS]
                pairwise["itemknn_minus_%s|%s" % (baseline, tie_rule)] = {
                    "hit_differences_by_seed": dict(zip(SEEDS, differences)),
                    "positive_in_all_10_splits": all(x > 0 for x in differences),
                    "nonnegative_in_all_10_splits": all(x >= 0 for x in differences),
                }
    archived_path = ROOT / "reports" / "rec" / "eval_summary.json"
    archived = json.loads(archived_path.read_text(encoding="utf-8")) if archived_path.exists() else {}
    output = {
        "schema": "supplementary-recommendation-stability/v1",
        "git_commit": subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip(),
        "environment": {"python": sys.version.split()[0], "numpy": np.__version__, "os": platform.platform()},
        "protocol": {"split_seeds": SEEDS, "init_seed": 42, "k": 10, "epochs": 40,
                     "socialmf": "positive 逐条正反馈，只修正社交项方向",
                     "rounding": "整数计数和分母先计算各轮，再汇总，末尾四舍五入至六位",
                     "tie_rules": {"numpy_argsort_desc": "保留旧实验 np.argsort 同分顺序",
                                   "item_id_asc": "未舍入分数降序，同分按 item_id 升序"},
                     "cold_start": "训练交互数 < 3；P@10 分母为全部冷启动用户数×10，并另报其中有留出正例的人数"},
        "data_sha256": {name: sha256(ROOT / "data" / name) for name in
                        ("users.csv", "items.csv", "interactions.csv", "social.csv")},
        "archived_single_seed_reference": archived.get("baselines_original", {}),
        "archived_reference_note": "这里只是原 seed=42 历史对照；10 次均值完全由 results/rec_runs.csv 重新计算。",
        "split_checks": split_checks, "summary": summary, "pairwise_hit_comparison": pairwise,
    }
    with (RESULTS / "rec_summary.json").open("w", encoding="utf-8") as handle:
        json.dump(output, handle, ensure_ascii=False, indent=2)
    print(json.dumps({key: value["p_at_10"] for key, value in summary.items()}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
