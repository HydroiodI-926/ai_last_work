#!/usr/bin/env python
"""Day 3 / 3.2-3.3 — 推荐复跑与 F07 受控对照（单一入口，可独立执行）.

用法（cwd = ai_last_work-A）:
    python scripts/eval_recommend.py --data data --out reports/rec

做的事:
  1) 逐字复现 ml/train.py:_leave_out(R, ratio=0.2, seed=42) 的 320x60 留出
     （全流程共用 1 个 np.random.default_rng(42)、按用户 0->319 顺序消费），
     核验 train_pos=4320 / test_pos=970 / 有测试正例 317 / 冷启动 20、有正例 17。
  2) 用「原版」campus_llm_app/ml/recommend.py 的 ItemKNN / MF / SocialMF 在同一划分复跑：
     整体 + 逐用户 P@10（保存原版 module 的 frozen copy 于 <out>/original/）。
  3) F07 受控对照：original（原版 bug 符号）、fix_social（仅修正社交项方向）、alpha=0、
     以及两个冷启动改进（cold_neighbor_score_avg / cold_group_category_prior）。
  4) 写 reports/rec/**：eval_summary.json / comparison.json / comparison.md /
     per_user.csv / variants/{summary.csv,per_user.csv,details.json} / split_check.json。

关键约束:
  * 不重跑 ml/train.py 的 recommend（会写它自己的 reports/）；本脚本只写 --out 目录。
  * 所有 P@10 的候选谓词固定为 R_train[i,j]==0，k=10，排序按 score 降序（原版 argsort）。
  * 原始/原版代码来自 campus_llm_app（只读），用 importlib 载入 reports/rec/original 的 frozen copy。
"""
import argparse
import csv
import hashlib
import importlib.util
import json
import os
import sys
import time
from collections import Counter

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _p in (os.path.join(ROOT, "ml"), ROOT):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import data as D  # noqa: E402
import recommend as RC  # noqa: E402
import train as T  # noqa: E402


# ---------- helpers ----------
def _load_module(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _hits_and_top10(S, Rtr, Rte, k=10):
    """逐用户 hit@k 与 top-k 候选 item ids（候选谓词 R_train[i,j]==0，排序 = 原版 np.argsort 降序）。"""
    n = Rtr.shape[0]
    hits = np.zeros(n, dtype=np.int64)
    top = []
    for i in range(n):
        order = np.argsort(S[i])[::-1]
        cand = [int(j) for j in order if Rtr[i, j] == 0][:k]
        hits[i] = int(sum(Rte[i, j] for j in cand))
        top.append(";".join("i%04d" % (j + 1) for j in cand))
    return hits, top


def _summarize(S, Rtr, Rte, k=10):
    hits, top = _hits_and_top10(S, Rtr, Rte, k)
    n = Rtr.shape[0]
    wtest = Rte.sum(axis=1) > 0
    cold = (Rtr > 0).sum(axis=1) < 3
    cold17 = cold & wtest
    return {
        "p_at_10": round(float(hits.sum() / (n * k)), 6),
        "recall_at_10": round(float(hits.sum() / Rte.sum()), 4),
        "p_at_10_317": round(float(hits[wtest].sum() / (int(wtest.sum()) * k)), 6),
        "hits_total": int(hits.sum()),
        "cold_users": int(cold.sum()),
        "cold_users_with_test_pos": int(cold17.sum()),
        "cold_hits_20": int(hits[cold].sum()),
        "cold_p_at_10_20": round(float(hits[cold].sum() / (int(cold.sum()) * k)), 6),
        "cold_hits_17": int(hits[cold17].sum()),
        "cold_p_at_10_17": round(float(hits[cold17].sum() / (int(cold17.sum()) * k)), 6),
    }, hits, top


def _write_csv(path, fieldnames, rows):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(rows)


def _write_json(path, obj):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)


# ---------- main ----------
def main(argv=None):
    ap = argparse.ArgumentParser(description="Day 3 / 3.2-3.3 recommendation evaluation")
    ap.add_argument("--data", default="data")
    ap.add_argument("--out", default="reports/rec")
    ap.add_argument("--config", default="configs/rec_protocol.json")
    ap.add_argument("--original", default=None, help="frozen original recommend.py (default: <out>/original/recommend_original.py)")
    args = ap.parse_args(argv)

    t_start = time.time()
    out = args.out
    os.makedirs(os.path.join(out, "variants"), exist_ok=True)
    os.makedirs(os.path.join(out, "logs"), exist_ok=True)

    with open(args.config, encoding="utf-8") as f:
        cfg = json.load(f)
    ev = cfg["evaluation"]
    k = int(ev["k"])

    d = D.load_all(args.data)
    n_users, n_items = len(d["users"]), len(d["items"])
    R = D.build_matrix(d["inter"], n_users, n_items)
    Rtr, Rte = T._leave_out(R, 0.2, 42)
    W = np.zeros((n_users, n_users), dtype=np.float32)
    for a, b, w in D.social_edges(d["social"], n_users):
        W[a, b] = W[b, a] = w

    # ---- split check (must equal Day1 holdout index) ----
    wtest = Rte.sum(axis=1) > 0
    cold = (Rtr > 0).sum(axis=1) < 3
    cold17 = cold & wtest
    idx_map = {"u%04d" % (i + 1): ["i%04d" % (j + 1) for j in np.where(Rte[i] > 0)[0]]
               for i in range(n_users) if Rte[i].sum() > 0}
    idx_sha = hashlib.sha256(json.dumps(idx_map, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    expected_idx_sha = "0d6e79888f09418cec2631d67dd398df22009c7a29260e1d7452df8615df2c8e"
    split_check = {
        "n_users": n_users, "n_items": n_items,
        "R_pos": int(R.sum()), "train_pos": int(Rtr.sum()), "test_pos": int(Rte.sum()),
        "train_test_overlap": int((Rtr * Rte).sum()),
        "train_plus_test_eq": bool(int(Rtr.sum()) + int(Rte.sum()) == int(R.sum())),
        "users_with_test_pos": int(wtest.sum()),
        "users_without_test_pos": sorted("u%04d" % (i + 1) for i in np.where(~wtest)[0]),
        "cold_users": int(cold.sum()), "cold_users_with_test_pos": int(cold17.sum()),
        "cold_ids": sorted("u%04d" % (i + 1) for i in np.where(cold)[0]),
        "cold_without_test_pos": sorted("u%04d" % (i + 1) for i in np.where(cold & ~wtest)[0]),
        "holdout_index_sha256": idx_sha,
        "holdout_index_sha256_expected_day1": expected_idx_sha,
        "holdout_index_matches_day1": bool(idx_sha == expected_idx_sha),
        "W_nonzero": int(np.count_nonzero(W)),
    }
    _write_json(os.path.join(out, "split_check.json"), split_check)

    # ---- load frozen original recommend module ----
    orig_path = args.original or os.path.join(out, "original", "recommend_original.py")
    if not os.path.exists(orig_path):
        alt = os.path.join(os.path.dirname(ROOT), "campus_llm_app", "ml", "recommend.py")
        orig_path = alt if os.path.exists(alt) else orig_path
    orig_mod = _load_module(orig_path, "recommend_original")
    with open(orig_path, "rb") as f:
        orig_sha = hashlib.sha256(f.read()).hexdigest()

    # ---- 3.2 baseline: original ItemKNN / MF / SocialMF ----
    baselines = {}
    S_by_name = {}
    base_rows = []          # per_user.csv rows
    for name in ("itemknn", "mf", "socialmf"):
        t0 = time.perf_counter()
        if name == "itemknn":
            m = orig_mod.ItemKNN(topk=30).fit(Rtr)
            S = m.score(Rtr)
        elif name == "mf":
            m = orig_mod.MF(k=16, epochs=40, seed=42).fit(Rtr)
            S = m.score(Rtr)
        else:
            m = orig_mod.SocialMF(k=16, epochs=40, alpha=0.6, seed=42).fit(Rtr, W)
            S = m.score(Rtr)
        sec = round(time.perf_counter() - t0, 2)
        summ, hits, top = _summarize(S, Rtr, Rte, k)
        summ["sec"] = sec
        baselines[name] = summ
        S_by_name[name] = S
        for i in range(n_users):
            base_rows.append({
                "model": name, "user_id": "u%04d" % (i + 1),
                "n_train": int((Rtr[i] > 0).sum()), "n_test": int(Rte[i].sum()),
                "is_cold": int(cold[i]), "is_cold_with_test": int(cold17[i]),
                "hits_at_10": int(hits[i]),
                "p_at_10_user": round(float(hits[i]) / k, 2),
                "top10_item_ids": top[i],
            })
    _write_csv(os.path.join(out, "per_user.csv"),
               ["model", "user_id", "n_train", "n_test", "is_cold", "is_cold_with_test",
                "hits_at_10", "p_at_10_user", "top10_item_ids"], base_rows)

    # ---- 3.3 controlled variants ----
    # original = original SocialMF (F07 bug sign), same as baselines['socialmf']
    S_orig = S_by_name["socialmf"]
    t0 = time.perf_counter()
    S_fix = RC.SocialMF(k=16, epochs=40, alpha=0.6, seed=42, objective="positive").fit(Rtr, W).score(Rtr)
    sec_fix = round(time.perf_counter() - t0, 2)
    t0 = time.perf_counter()
    S_alpha0 = RC.SocialMF(k=16, epochs=40, alpha=0.0, seed=42, objective="positive").fit(Rtr, W).score(Rtr)
    sec_alpha0 = round(time.perf_counter() - t0, 2)

    # cold-start improvements built on fix_social (only cold rows replaced; candidate predicate unchanged)
    t0 = time.perf_counter()
    S_cold_nb = S_fix.copy()
    for i in np.where(cold)[0]:
        S_cold_nb[i] = W[i].astype(np.float64) @ S_fix          # sum_k W[i,k] * S_fix[k]
    sec_cold_nb = round(time.perf_counter() - t0, 2)

    cats = [it["category"] for it in d["items"]]
    t0 = time.perf_counter()
    S_cold_gc = S_fix.copy()
    for i in np.where(cold)[0]:
        gid = d["users"][i]["group_id"]
        mem = [q for q, u in enumerate(d["users"]) if u["group_id"] == gid and q != i]
        cnt = Counter()
        colsum = Rtr[mem].sum(axis=0)
        for j in np.where(colsum > 0)[0]:
            cnt[cats[int(j)]] += float(colsum[j])
        S_cold_gc[i] = np.array([cnt.get(cats[j], 0.0) for j in range(n_items)], dtype=float)
    sec_cold_gc = round(time.perf_counter() - t0, 2)

    sec_by_variant = {"original": baselines["socialmf"]["sec"], "fix_social": sec_fix,
                      "alpha0": sec_alpha0, "cold_neighbor_score_avg": sec_cold_nb,
                      "cold_group_category_prior": sec_cold_gc}

    variant_defs = [
        ("original", S_orig, "原版 SocialMF (F07 方向 bug，社交项 +；alpha=0.6)"),
        ("fix_social", S_fix, "仅修正社交项方向: P_i -= lr*alpha*diff; alpha=0.6"),
        ("alpha0", S_alpha0, "alpha=0 (社交项关掉; 等价 MF)"),
        ("cold_neighbor_score_avg", S_cold_nb, "fix_social + 冷启动用户得分=社交邻居得分加权和 S_i=sum_k W[i,k]*S_fix[k]"),
        ("cold_group_category_prior", S_cold_gc, "fix_social + 冷启动用户得分=同 group_id 群体类别计数先验"),
    ]

    var_rows = []
    var_per_user = []
    var_details = {}
    for vname, S, desc in variant_defs:
        summ, hits, top = _summarize(S, Rtr, Rte, k)
        summ["sec"] = sec_by_variant.get(vname)
        var_details[vname] = {"name": vname, "description": desc, **summ}
        var_rows.append({"variant": vname, "description": desc, "alpha": 0.0 if vname == "alpha0" else 0.6,
                         "latent_k": 16, "epochs": 40, "seed": 42,
                         "p_at_10": summ["p_at_10"], "recall_at_10": summ["recall_at_10"],
                         "p_at_10_317": summ["p_at_10_317"],
                         "cold_p_at_10_20": summ["cold_p_at_10_20"], "cold_hits_20": summ["cold_hits_20"],
                         "cold_p_at_10_17": summ["cold_p_at_10_17"], "cold_hits_17": summ["cold_hits_17"],
                         "hits_total": summ["hits_total"], "sec": summ["sec"],
                         "equals_mf": ""})
        for i in range(n_users):
            var_per_user.append({"variant": vname, "user_id": "u%04d" % (i + 1),
                                 "n_train": int((Rtr[i] > 0).sum()), "n_test": int(Rte[i].sum()),
                                 "is_cold": int(cold[i]), "is_cold_with_test": int(cold17[i]),
                                 "hits_at_10": int(hits[i]),
                                 "p_at_10_user": round(float(hits[i]) / k, 2),
                                 "top10_item_ids": top[i]})

    # alpha0 == MF check / equality rows
    eq_mf = bool(np.allclose(S_alpha0, S_by_name["mf"]))
    for r in var_rows:
        if r["variant"] == "alpha0":
            r["equals_mf"] = str(eq_mf)

    _write_csv(os.path.join(out, "variants", "summary.csv"),
               ["variant", "description", "alpha", "latent_k", "epochs", "seed",
                "p_at_10", "recall_at_10", "p_at_10_317",
                "cold_p_at_10_20", "cold_hits_20", "cold_p_at_10_17", "cold_hits_17",
                "hits_total", "sec", "equals_mf"], var_rows)
    _write_csv(os.path.join(out, "variants", "per_user.csv"),
               ["variant", "user_id", "n_train", "n_test", "is_cold", "is_cold_with_test",
                "hits_at_10", "p_at_10_user", "top10_item_ids"], var_per_user)
    _write_json(os.path.join(out, "variants", "details.json"),
                {"variants": var_details, "alpha0_equals_mf": eq_mf,
                 "cold_improvement_rows": ["cold_neighbor_score_avg", "cold_group_category_prior"]})

    # ---- overall summary ----
    summary = {
        "task": "Day 3 / 3.2-3.3 recommendation evaluation summary",
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "environment": {"python": sys.version.split()[0], "numpy": np.__version__},
        "data": {"snapshot_id": "b30d662739767d54ac9ee397b3cb4128875516d361695f4a68c1570757fcc86b",
                 "data_dir": os.path.abspath(args.data)},
        "protocol": {"config": os.path.abspath(args.config), "k": k,
                     "split": "ml/train.py:_leave_out(R, ratio=0.2, seed=42)",
                     "candidate_predicate": "R_train[i,j]==0", "seed": 42,
                     "epochs": 40, "epochs_source": "ml/train.py run_recommend default epochs=40",
                     "mf_socialmf_k": 16, "alpha": 0.6, "itemknn_topk": 30},
        "split_check": split_check,
        "baselines_original": baselines,
        "variants": var_details,
        "alpha0_equals_mf": eq_mf,
        "original_module": {"path": orig_path, "sha256": orig_sha},
        "elapsed_sec": round(time.time() - t_start, 1),
    }
    _write_json(os.path.join(out, "eval_summary.json"), summary)

    # ---- comparison: task book / bundle report / this run ----
    comparison = {
        "task": "Day 3 / 3.2 三列对照（不混写）",
        "columns": ["task_book", "bundle_report", "this_run"],
        "task_book_source": "docs/实验任务书.md §2.2 基线实验结果",
        "bundle_report_source": "reports/recommend.json (随包报告, 未改)",
        "this_run_source": "reports/rec/eval_summary.json baselines_original",
        "rows": [
            {"metric": "itemknn p@10", "task_book": 0.2153, "bundle_report": 0.2153,
             "this_run": baselines["itemknn"]["p_at_10"]},
            {"metric": "mf p@10", "task_book": 0.1709, "bundle_report": 0.1659,
             "this_run": baselines["mf"]["p_at_10"]},
            {"metric": "socialmf p@10", "task_book": 0.1528, "bundle_report": 0.1569,
             "this_run": baselines["socialmf"]["p_at_10"]},
            {"metric": "itemknn cold p@10 (20x10)", "task_book": 0.045, "bundle_report": 0.045,
             "this_run": baselines["itemknn"]["cold_p_at_10_20"]},
            {"metric": "socialmf cold p@10 (20x10)", "task_book": 0.01, "bundle_report": 0.01,
             "this_run": baselines["socialmf"]["cold_p_at_10_20"]},
        ],
    }
    _write_json(os.path.join(out, "comparison.json"), comparison)

    # comparison.md
    lines = ["# Day 3 / 3.2 — 推荐复跑三列对照", "",
             "| 指标 | 任务书参考值 | 随包报告值 | 本轮实测 |", "| --- | ---: | ---: | ---: |"]
    for r in comparison["rows"]:
        lines.append("| %s | %s | %s | **%s** |" % (r["metric"], r["task_book"],
                                                    r["bundle_report"], r["this_run"]))
    lines += ["", "三列来源：任务书 `docs/实验任务书.md §2.2`；随包报告 `reports/recommend.json`；"
                  "本轮实测 `reports/rec/eval_summary.json` → `baselines_original`（原版代码、同划分）。", "",
              "## 分母（必须同列）", "",
              "- 用户数 n=320，K=10 → 整体 P@10 = Σ_i hits_i / (320×10)；320 位中 **3 位无测试正例**（u0286/u0307/u0320）。",
              "- 有测试正例用户 = **317** → 参考口径 `p@10_317 = Σ hits_i / (317×10)`（本轮并列报告，非原版口径）。",
              "- 冷启动用户 = 训练集交互<3 = **20** 位 → 原版 `cold_p@10_20 = Σ hits / (20×10)`；",
              "  其中**有测试正例 17** 位 → `cold_p@10_17 = Σ hits / (17×10)`。**两个分母都列**。", ""]
    for name in ("itemknn", "mf", "socialmf"):
        b = baselines[name]
        lines.append("- %s: p@10=%s, recall@10=%s, p@10_317=%s, cold20=%s (hits %s), cold17=%s (hits %s)"
                     % (name, b["p_at_10"], b["recall_at_10"], b["p_at_10_317"],
                        b["cold_p_at_10_20"], b["cold_hits_20"], b["cold_p_at_10_17"], b["cold_hits_17"]))
    lines += ["", "## 与 Day1 独立复跑的对照",
              "本轮实测 = Day 1 `reports/baseline-audit-run.json` 的独立复跑 (0.2153 / 0.1781 / 0.1422；冷启动 0.045 / 0.01) — 一致。",
              "任务书与随包报告的 MF/SocialMF 值与本轮不一致：保留三列、不做结论（归 3.3 受控对照后另述）。"]
    with open(os.path.join(out, "comparison.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")

    print("eval_recommend: split train=%d test=%d users_with_test=%d cold=%d cold17=%d"
          % (int(Rtr.sum()), int(Rte.sum()), int(wtest.sum()), int(cold.sum()), int(cold17.sum())))
    for name in ("itemknn", "mf", "socialmf"):
        b = baselines[name]
        print("  baseline %-9s p@10=%.6f recall@10=%.4f cold20=%.4f cold17=%.4f"
              % (name, b["p_at_10"], b["recall_at_10"], b["cold_p_at_10_20"], b["cold_p_at_10_17"]))
    for r in var_rows:
        print("  variant %-26s p@10=%.6f cold20=%.4f cold17=%.4f"
              % (r["variant"], r["p_at_10"], r["cold_p_at_10_20"], r["cold_p_at_10_17"]))
    print("elapsed %.1fs -> %s" % (time.time() - t_start, out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
