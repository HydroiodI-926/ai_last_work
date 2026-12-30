#!/usr/bin/env python3
"""生成聚类、审核分组/错例与推荐解释的可追溯补充证据。"""
import csv
import hashlib
import json
import platform
import subprocess
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "ml"))
import cluster  # noqa: E402
import data as D  # noqa: E402
import llm_client as LC  # noqa: E402
import recommend_service as RS  # noqa: E402

RESULTS = ROOT / "results"
LABELS = ("normal", "ad", "abuse", "privacy")


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def sha256_lf(path):
    return hashlib.sha256(Path(path).read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def metadata():
    return {"git_commit": subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip(),
            "python": sys.version.split()[0], "numpy": np.__version__, "os": platform.platform()}


def run_cluster(data):
    users, items = data["users"], data["items"]
    R = D.build_matrix(data["inter"], len(users), len(items))
    X = R / (np.linalg.norm(R, axis=1, keepdims=True) + 1e-9)
    grids = []
    iteration_rows = []
    for seed in (42, 43, 44):
        for k, silhouette, inertia in cluster.choose_k(X, ks=(2, 3, 4, 5, 6, 8), seed=seed):
            grids.append({"seed": seed, "k": k, "silhouette": round(silhouette, 6),
                          "inertia": round(inertia, 6)})
        history = []
        cluster.kmeans(X, 2, seed=seed, history=history)
        for row in history:
            iteration_rows.append({"seed": seed, "k": 2, **row})
    labels, centroids, inertia = cluster.kmeans(X, 2, seed=42)
    group_counts = defaultdict(Counter)
    category_counts = defaultdict(Counter)
    interaction_by_id = {(r["user_id"], r["item_id"]): r for r in data["inter"]}
    for index, user in enumerate(users):
        group_counts[str(user["group_id"])][str(int(labels[index]))] += 1
    for row in data["inter"]:
        user_index = int(row["user_id"][1:]) - 1
        item_index = int(row["item_id"][1:]) - 1
        group = users[user_index]["group_id"]
        category_counts[str(group)][items[item_index]["category"]] += 1
    category_mass = []
    for cluster_id, centroid in enumerate(centroids):
        counts = Counter()
        for item_index, value in enumerate(centroid):
            counts[items[item_index]["category"]] += float(value)
        total = sum(counts.values())
        category_mass.append({"cluster": cluster_id,
                              "category_centroid_mass_share": {k: round(v / total, 6) for k, v in sorted(counts.items())}})
    output = {
        "schema": "supplementary-kmeans/v1", **metadata(),
        "normalization": "X = R / (row_l2_norm + 1e-9)，与既有聚类实验一致",
        "task_reference_silhouette": {"value": 0.2712, "kind": "任务书参考值，不是本次实测"},
        "k_search": grids,
        "selected_model": {"seed": 42, "k": 2, "silhouette": round(cluster.silhouette(X, labels), 6),
                           "inertia": round(float(inertia), 6),
                           "converged_iterations": len([r for r in iteration_rows if r["seed"] == 42])},
        "generation_group_by_cluster": {g: dict(sorted(c.items())) for g, c in sorted(group_counts.items())},
        "generation_category_profile": {
            g: {category: round(count / sum(c.values()), 6) for category, count in sorted(c.items())}
            for g, c in sorted(category_counts.items())},
        "centroid_category_mass": category_mass,
        "mechanism_note": "生成器组 0/1 偏课程资料、社团活动、讲座信息；组 2/3 偏二手交易与失物招领。这里只报告交互类别分布和簇组成的实际对应，不把簇编号外推为未知群体。",
        "assignments": [{"user_id": u["user_id"], "generation_group": u["group_id"],
                         "cluster": int(labels[i]), "row_l2_norm": round(float(np.linalg.norm(R[i])), 6)}
                        for i, u in enumerate(users)],
        "data_sha256": {"users.csv": sha256(ROOT / "data" / "users.csv"),
                        "items.csv": sha256(ROOT / "data" / "items.csv"),
                        "interactions.csv": sha256(ROOT / "data" / "interactions.csv")},
    }
    (RESULTS / "models.json").write_text(json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8")
    with (RESULTS / "kmeans_iterations.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=["seed", "k", "iter", "inertia"])
        writer.writeheader()
        writer.writerows(iteration_rows)
    print("cluster", output["selected_model"], output["generation_group_by_cluster"])


def _classification_metrics(rows, prefix):
    n = len(rows)
    correct = sum(bool(r[prefix + "correct"]) for r in rows)
    gold = [r["gold_label"] for r in rows]
    pred = [r[prefix + "label"] for r in rows]
    f1s = []
    for label in LABELS:
        tp = sum(g == label and p == label for g, p in zip(gold, pred))
        fp = sum(g != label and p == label for g, p in zip(gold, pred))
        fn = sum(g == label and p != label for g, p in zip(gold, pred))
        f1s.append(2 * tp / (2 * tp + fp + fn) if tp else 0.0)
    nonnormal = [r for r in rows if r[prefix + "label"] != "normal"]
    substring = sum(r[prefix + "evidence_class"] == "valid_substring" for r in rows)
    strict = sum(bool(r[prefix + "trigger_related_strict"]) for r in nonnormal)
    return {"n": n, "correct": correct, "accuracy": round(correct / n, 6),
            "macro_f1": round(float(np.mean(f1s)), 6),
            "evidence_is_substring": {"numerator": substring, "denominator": n, "rate": round(substring / n, 6)},
            "predicted_nonnormal": len(nonnormal),
            "trigger_related_strict": {"numerator": strict, "denominator": len(nonnormal),
                                       "rate": round(strict / len(nonnormal), 6) if nonnormal else None}}


def run_moderation():
    source = ROOT / "reports" / "llm" / "day-03" / "per_sample.json"
    rows = json.loads(source.read_text(encoding="utf-8"))
    for row in rows:
        row["generation_group"] = row["label_source"]
    grouped = {}
    for group in ("all", "groupA", "groupB"):
        subset = rows if group == "all" else [r for r in rows if r["generation_group"] == group]
        grouped[group] = {"original": _classification_metrics(subset, "orig_"),
                          "day2": _classification_metrics(subset, "day2_")}
    errors = []
    for row in rows:
        issues = []
        if not row["orig_correct"]:
            issues.append("original_label_error")
        if not row["day2_correct"]:
            issues.append("day2_label_error")
        if row["day2_evidence_class"] not in ("valid_substring", "empty_pred_normal"):
            issues.append("day2_" + row["day2_evidence_class"])
        if row["day2_label"] != "normal" and not row["day2_trigger_related_strict"]:
            issues.append("day2_trigger_not_covered")
        if issues:
            errors.append({"text_id": row["text_id"], "generation_group": row["generation_group"],
                           "text": row["text"], "gold_label": row["gold_label"],
                           "original_pred_label": row["orig_label"],
                           "day2_pred_label": row["day2_label"], "issues": ";".join(issues),
                           "day2_evidence": row["day2_evidence"], "day2_evidence_span": row["day2_evidence_span"],
                           "day2_evidence_class": row["day2_evidence_class"],
                           "day2_strict_hit": int(bool(row["day2_trigger_related_strict"]))})
    with (RESULTS / "audit_errors.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(errors[0]))
        writer.writeheader()
        writer.writerows(errors)
    output = {"schema": "supplementary-moderation/v1", **metadata(),
              "source": str(source.relative_to(ROOT)), "source_sha256": sha256(source),
              "group_rule": "直接按 texts.csv/per_sample.json 的 label_source=groupA/groupB 分组；生成器为 groupB 替换原文句式并保留原标签。",
              "grouped_metrics": grouped, "error_rows": len(errors),
              "t0788": next(r for r in errors if r["text_id"] == "t0788"),
              "note": "标签分类与证据可回溯是不同指标；此处复算 Day 3 归档。当前课程规则与首轮规则见 scripts/check_course_audit.py。"}
    (RESULTS / "moderation.json").write_text(json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8")
    print("moderation", {g: grouped[g]["day2"]["accuracy"] for g in grouped}, "errors", len(errors))


def run_reasons(data):
    users, items = data["users"], data["items"]
    R = D.build_matrix(data["inter"], len(users), len(items))
    service = RS.RecommendService(items, R, topk=30)
    response = service.recommend("u0025", 10)
    interactions = [r for r in data["inter"] if r["user_id"] == "u0025"]
    base_66 = service.recommend("u0066", 25)[-1]
    base_320 = service.recommend("u0320", 2)
    for n in range(11):
        service.add_item("今晚八点篮球场约球第%d场，欢迎一起来" % (n + 1))
    dynamic = service.recommend("u0025", 10)
    source = ROOT / "ml" / "recommend_service.py"
    inputs = ("users.csv", "items.csv", "interactions.csv")
    output = {"schema": "supplementary-reason-evidence/v2", **metadata(),
              "request": {"user_id": "u0025", "k": 10, "content_version": 0},
              "actual_interactions": interactions, "response": response,
              "new_item_request": {"normal_posts": 11, "user_id": "u0025", "k": 10},
              "new_item_response_first": dynamic[0],
              "zero_contribution_example_u0066": base_66,
              "no_history_example_u0320": base_320,
              "llm_backend": "规则 reason；本文件不调用在线大模型",
              "recommend_service_sha256": sha256(source),
              "recommend_service_sha256_lf": sha256_lf(source),
              "data_sha256": {name: sha256(ROOT / "data" / name) for name in inputs},
              "data_sha256_lf": {name: sha256_lf(ROOT / "data" / name) for name in inputs}}
    (RESULTS / "reasons.json").write_text(json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8")
    print("reasons", dynamic[0]["item_id"], dynamic[0]["reason_basis"][0]["type"])


def main():
    RESULTS.mkdir(exist_ok=True)
    data = D.load_all(str(ROOT / "data"))
    run_cluster(data)
    run_moderation()
    run_reasons(data)


if __name__ == "__main__":
    main()
