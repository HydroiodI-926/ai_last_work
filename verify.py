#!/usr/bin/env python3
"""统一仓库最终静态验收：检查补充实验、图、页面证据与版本一致性。"""
import argparse
import csv
import hashlib
import json
import math
import os
import platform
import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent
RESULTS = ROOT / "results"
FIGURES = ROOT / "figures"
REQUIRED = [
    "results/lr_splits.csv", "results/lr_grid.csv", "results/lr_curves.csv", "results/classification_summary.json",
    "results/models.json", "results/kmeans_iterations.csv", "results/rec_runs.csv", "results/rec_summary.json",
    "results/rec_cold_users.csv", "results/rec_splits.json", "results/moderation.json", "results/audit_errors.csv",
    "results/reasons.json", "results/perf_slices.csv", "results/performance.json",
    "figures/01_lr.png", "figures/02_kmeans.png", "figures/03_cold.png", "figures/manifest.json",
    "screens/04-blocked.png", "screens/05-logs.png", "screens/06_c04_mock.png", "screens/07_longtext_highlight.png", "screens/08_newitem_reason.png",
    "reports/day-06/c01-c04-evidence.final.json", "reports/day-06/c01-c04-http.final.json",
]
checks = []


def check(name, condition, detail=""):
    checks.append({"name": name, "ok": bool(condition), "detail": detail})


def read_json(relative):
    def reject(value):
        raise ValueError("non-finite JSON constant: " + value)
    return json.loads((ROOT / relative).read_text(encoding="utf-8"), parse_constant=reject)


def read_csv(relative):
    with (ROOT / relative).open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def text_matches(path, raw_hash, lf_hash=None):
    """旧证据只认原字节。新版同时核对规范摘要和原始摘要，只允许换行差异。"""
    data = Path(path).read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    if lf_hash is None:
        return raw_hash == digest
    lf = data.replace(b"\r\n", b"\n")
    return (hashlib.sha256(lf).hexdigest() == lf_hash and
            raw_hash in (digest, lf_hash, hashlib.sha256(lf.replace(b"\n", b"\r\n")).hexdigest()))


def reason_sources_match(record):
    path = ROOT / "ml" / "recommend_service.py"
    if record["schema"] == "supplementary-reason-evidence/v1":
        return text_matches(path, record["recommend_service_sha256"])
    names = {"users.csv", "items.csv", "interactions.csv"}
    raw, lf = record["data_sha256"], record["data_sha256_lf"]
    return (record["schema"] == "supplementary-reason-evidence/v2" and raw.keys() == lf.keys() == names
            and record["recommend_service_sha256_lf"] is not None
            and text_matches(path, record["recommend_service_sha256"], record["recommend_service_sha256_lf"])
            and all(lf[k] is not None and text_matches(ROOT / "data" / k, raw[k], lf[k]) for k in names))


PERF_SOURCES = {"app/main.py", "app/auth.py", "app/store.py", "ml/data.py", "ml/recommend.py",
                "ml/recommend_service.py", "ml/llm_client.py", "scripts/bench_recommend.py",
                "scripts/experiment_performance.py", "data/users.csv", "data/items.csv", "data/interactions.csv", "data/context.csv"}
VARIANTS = ("day4-opt-off", "day4-opt-on")
LEVELS = (1, 4, 8)
TIMINGS = ("client_total_ms", "server_total_ms", "stage_cache_ms", "stage_score_ms",
           "stage_rank_ms", "stage_reason_ms", "stage_serialize_ms", "stage_other_ms")


def performance_sources_match(perf):
    raw, protocol = perf["source_sha256"], perf["protocol"]
    requests = ROOT / "reports/perf/requests.json"
    if perf["schema"] == "final-performance-run/v1":
        old = {"app/main.py", "app/static/index.html", "ml/recommend_service.py", "ml/llm_client.py"}
        optional = {"ml/audit_generalization.py", "ml/audit_lr.json"}
        return (old <= raw.keys() <= old | optional
                and all(text_matches(ROOT / k, v) for k, v in raw.items())
                and text_matches(requests, protocol["requests_sha256"]))
    lf = perf["source_sha256_lf"]
    return (perf["schema"] == "final-performance-run/v2" and raw.keys() == lf.keys() == PERF_SOURCES
            and all(lf[k] is not None and text_matches(ROOT / k, raw[k], lf[k]) for k in PERF_SOURCES)
            and protocol["requests_sha256_lf"] is not None
            and text_matches(requests, protocol["requests_sha256"], protocol["requests_sha256_lf"]))


def require(condition, detail):
    if not condition:
        raise ValueError(detail)


def read_measurements(perf, files):
    protocol = perf["protocol"]
    expected = {"n": 240, "warmup": 20, "variants": list(VARIANTS), "levels": list(LEVELS),
                "repeats": 3, "k": 10, "method": "GET", "path": "/api/recommend",
                "fresh_process_per_run": True}
    require(all(protocol[k] == v for k, v in expected.items()), "压测协议与固定请求集不一致")
    plan = read_json("reports/perf/requests.json")
    by_id = {q["request_id"]: q for q in plan["requests"]}
    require(len(by_id) == len(plan["requests"]) == protocol["n"]
            and len(plan["warmup_requests"]) == protocol["warmup"], "请求清单数量或编号异常")
    runs = {(run["variant"], run["concurrency"], run["repeat"]): run for run in perf["runs"]}
    require(len(runs) == len(perf["runs"]) == len(files), "运行元数据缺失或重复")
    measurements = {}
    for key, path in files.items():
        variant, level, repeat = key
        run = runs[key]
        require(run["raw_file"].replace("\\", "/") == path.relative_to(ROOT).as_posix()
                and run["records"] == len(by_id) and run["errors"] == 0, f"运行元数据异常 {key}")
        rows = {}
        for line in path.read_text(encoding="utf-8").splitlines():
            row = json.loads(line)
            rid = row["request_id"]
            detail = f"{path.name} {variant} {rid}"
            require(rid not in rows and rid in by_id and all(row[k] == v for k, v in by_id[rid].items()),
                    "请求重复或与清单不一致 " + detail)
            # 每次启动独立子进程并传 --repeat 1，外层轮号保存在文件名和 runs 中。
            require(row["variant"] == variant and row["concurrency"] == level and row["repeat"] == 1
                    and row["run_id"] == f"{variant}-c{level}-r1"
                    and row["http_status"] == 200 and not row["error"]
                    and re.fullmatch("[0-9a-f]{64}", row["response_sha256"]), "请求无效 " + detail)
            require(all(type(row[k]) in (float, int) and math.isfinite(row[k]) and row[k] >= 0
                        for k in TIMINGS), "耗时无效 " + detail)
            rows[rid] = row
        require(rows.keys() == by_id.keys(), f"请求清单不完整 {key}")
        measurements[key] = rows
    return measurements


def p95(rows, field):
    values = sorted(r[field] for r in rows)
    pos = (len(values) - 1) * 0.95
    lo = int(pos)
    return round(values[lo] + (values[math.ceil(pos)] - values[lo]) * (pos - lo), 3)


def verify_percentiles(perf, slices, measurements):
    index = {(r["variant"], int(r["concurrency"]), r["cache_state"]): r for r in slices}
    require(len(index) == len(slices) == 18, "切片重复或缺失")
    for level in LEVELS:
        comparison = perf["comparisons"][f"c{level}"]
        for variant in VARIANTS:
            pooled = [row for i in range(1, 4) for row in measurements[variant, level, i].values()]
            for state in ("all", "cold", "hot"):
                rows = [r for r in pooled if state == "all" or (r["block"] == 0) == (state == "cold")]
                agg = perf["aggregates"][f"{variant}|c{level}"][state]
                saved = index[variant, level, state]
                fields = {"n": len(rows), "n_success": len(rows), "n_error": 0,
                          "cache_hits": sum(r["cache_hit"] is True for r in rows)}
                fields.update({k + "_p95": p95(rows, k) for k in TIMINGS})
                for field, value in fields.items():
                    require(agg[field] == float(saved[field]) == value,
                            f"{variant} c{level} {state} {field} 与逐请求记录不符")
                if state == "all":
                    for side in ("client", "server"):
                        name = side + "_p95_" + variant.split("-")[-1]
                        require(comparison[name] == fields[side + "_total_ms_p95"], f"c{level} {name} 不符")
        for side in ("client", "server"):
            off, on = (comparison[side + "_p95_" + flag] for flag in ("off", "on"))
            require(off > 0 and round((on / off - 1) * 100, 3) == comparison[side + "_p95_change_percent"],
                    f"c{level} {side} 变化率不符")


def verify_pairs(perf, measurements):
    checked = 0
    for (variant, level, repeat), rows in measurements.items():
        if variant == VARIANTS[0]:
            other = measurements[VARIANTS[1], level, repeat]
            for rid, row in rows.items():
                require(row["response_sha256"] == other[rid]["response_sha256"],
                        f"c{level} r{repeat} {rid} 响应不一致")
                checked += 1
    summary = perf["same_semantic"]
    require(checked == summary["checked_requests"] == 2160 and summary["all_identical"] is True
            and summary["mismatches"] == [], "配对统计与原始响应不符")


def checked(name, function, *args):
    """将损坏或缺失的单项证据记入失败回执，并继续独立检查。"""
    try:
        result = function(*args)
        require(result is not False, "摘要不匹配")
    except (OSError, ValueError, TypeError, LookupError, ArithmeticError, AttributeError) as error:
        check(name, False, str(error))
        return None
    check(name, True)
    return result


def verify_vocabularies(splits):
    texts = {r["text_id"]: r["text"] for r in read_csv("data/texts.csv")}
    pool = read_json("reports/hparam/lr/split.json")["train_pool_idx"]
    ids = list(texts)
    pool_ids = {ids[i] for i in pool}
    for split in splits:
        fit, val = (set(split[k].split(";")) for k in ("fit_text_ids", "val_text_ids"))
        require(fit.isdisjoint(val) and fit | val == pool_ids, "分组越界或重复")
        tokens = {token for i in fit for token in texts[i]}
        require(int(split["fit_vocabulary_size"]) == len(tokens), "词表列数与本折拟合集不符")


def verify_corrections():
    record = read_json("reports/report_checks/corrections.json")
    require(set(record["sources_lf"]) == {"scripts/legacy_neighbors.py", "scripts/gen_data.py", "ml/data.py", "ml/recommend.py",
            "scripts/check_corrections.py", "scripts/experiment_classification.py",
            "scripts/experiment_recommendation.py", "ml/supervised.py", "ml/train.py",
            "reports/rec/original/recommend_original.py"}, "缺少修正实验源码")
    for path, digest in record["sources_lf"].items():
        require(hashlib.sha256((ROOT / path).read_bytes().replace(b"\r\n", b"\n")).hexdigest()
                == digest, path + " 已变化，请复测")
    # 由原记录的小时偏移独立推算新版时刻。检查展示证据是否仍引用旧时间。
    from datetime import timedelta
    start = datetime(2026, 3, 1)
    times = {}
    for event in read_csv("data/interactions.csv"):
        dt = datetime.fromisoformat(event["ts"]) - start
        times[event["user_id"], event["item_id"]] = start + timedelta(minutes=dt // timedelta(hours=1))
    stats = record["course"]
    require(len(times) == stats["interactions"] == 5290
            and sum(t.hour >= 18 for t in times.values()) == stats["evening"]
            and sum(t.weekday() >= 5 for t in times.values()) == stats["weekend"]
            and str(min(times.values())) == stats["start"] and str(max(times.values())) == stats["end"],
            "情境统计与原始抽样不一致")
    example = read_json("results/reasons.json")
    actual = {(e["user_id"], e["item_id"]): datetime.fromisoformat(e["ts"])
              for e in example["actual_interactions"]}
    require(actual == {k: v for k, v in times.items() if k[0] == example["request"]["user_id"]},
            "推荐解释引用的互动时间或内容不一致")


def verify_performance(perf, slices):
    root = RESULTS / "perf_raw"
    files = {(v, c, r): root / v / f"c{c}_r{r}.jsonl"
             for v in VARIANTS for c in LEVELS for r in range(1, 4)}
    actual = set(root.glob("day4-opt-*/*.jsonl"))
    check("performance_18_raw_runs", actual == set(files.values()), str(len(actual)))
    rows = checked("performance_4320_records", read_measurements, perf, files)
    if rows is None:
        check("performance_18_slice_rows", False, "原始记录不可复算")
        check("performance_semantics_identical", False, "原始记录不可配对")
    else:
        checked("performance_18_slice_rows", verify_percentiles, perf, slices, rows)
        checked("performance_semantics_identical", verify_pairs, perf, rows)
    checked("performance_source_matches_current", performance_sources_match, perf)


STAGE_OUTPUTS = {
    "models": ["results/lr_splits.csv", "results/lr_grid.csv", "results/lr_curves.csv",
               "results/classification_summary.json", "results/models.json", "results/kmeans_iterations.csv",
               "results/moderation.json", "results/audit_errors.csv", "results/reasons.json"],
    "recommend": ["results/rec_runs.csv", "results/rec_summary.json", "results/rec_cold_users.csv", "results/rec_splits.json"],
    "evidence": ["reports/day-06/c01-c04-evidence.final.json", "reports/day-06/c01-c04-http.final.json"],
}
STAGE_COMMANDS = {
    "models": ["scripts/experiment_classification.py", "scripts/experiment_evidence.py"],
    "recommend": ["scripts/experiment_recommendation.py"],
    "evidence": ["reports/day-06/verify_c01_c04.py", "reports/day-06/http_smoke.py"],
}
VOLATILE_JSON_KEYS = {"generated_at", "recorded_at", "started_at", "finished_at"}


def semantic_sha256(relative):
    path = ROOT / relative
    if path.suffix.lower() != ".json":
        return sha256(path)
    def clean(value):
        if isinstance(value, dict):
            return {k: clean(v) for k, v in value.items() if k not in VOLATILE_JSON_KEYS}
        if isinstance(value, list):
            return [clean(v) for v in value]
        return value
    payload = json.dumps(clean(read_json(relative)), ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def run_commands(stage, scripts, run_dir):
    records = []
    exit_code = 0
    for index, relative in enumerate(scripts, 1):
        command = [sys.executable, "-B", str(ROOT / relative)]
        env = os.environ.copy()
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        env["LLM_BACKEND"] = "mock"
        completed = subprocess.run(command, cwd=str(ROOT), env=env, capture_output=True, text=True,
                                   encoding="utf-8", errors="replace")
        log_path = run_dir / ("%s-%02d.log" % (stage, index))
        log_path.write_text(completed.stdout + completed.stderr, encoding="utf-8")
        records.append({"script": relative, "command": ["python", "-B", relative], "exit_code": completed.returncode,
                        "log": str(log_path.relative_to(ROOT))})
        if completed.returncode and not exit_code:
            exit_code = completed.returncode
    return exit_code, records


def run_stage(stage, run_dir):
    scripts = STAGE_COMMANDS.get(stage, [])
    before = {}
    if stage == "replay":
        scripts = STAGE_COMMANDS["models"] + STAGE_COMMANDS["recommend"] + STAGE_COMMANDS["evidence"]
        for relative in sum(STAGE_OUTPUTS.values(), []):
            before[relative] = semantic_sha256(relative)
    exit_code, commands = run_commands(stage, scripts, run_dir)
    different = []
    if stage == "replay":
        different = [relative for relative, old_hash in before.items() if semantic_sha256(relative) != old_hash]
        if different and not exit_code:
            exit_code = 1
    result = {"exit_code": exit_code, "commands": commands, "different_outputs": different}
    (run_dir / (stage + ".json")).write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return result


def orchestrate(repo, only=None):
    commit = subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip()
    stamp = datetime.now().astimezone().strftime("%Y%m%d_%H%M%S")
    run_dir = ROOT / "runs" / (stamp + "_" + commit[:8])
    run_dir.mkdir(parents=True, exist_ok=False)
    stages = ("models", "recommend", "evidence", "replay") if only is None else (only,)
    results = {}
    for stage in stages:
        print("RUN", stage, flush=True)
        results[stage] = run_stage(stage, run_dir)
        print(stage, "exit_code=", results[stage]["exit_code"], flush=True)
    summary = {"repo": ".", "git_commit": commit, "python": sys.version,
               "platform": platform.platform(), "stages": results,
               "different_outputs": results.get("replay", {}).get("different_outputs", []),
               "status": "PASS" if all(r["exit_code"] == 0 for r in results.values()) else "FAIL"}
    (run_dir / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"status": summary["status"], "summary": str((run_dir / "summary.json").relative_to(ROOT)),
                      "different_outputs": summary["different_outputs"]}, ensure_ascii=False, indent=2))
    return 0 if summary["status"] == "PASS" else 1


def main():
    for relative in REQUIRED:
        check("exists:" + relative, (ROOT / relative).is_file())
    if not all(item["ok"] for item in checks):
        finish()
        return
    for relative in [r for r in REQUIRED if r.endswith(".json")]:
        try:
            read_json(relative)
            check("finite_json:" + relative, True)
        except Exception as exc:
            check("finite_json:" + relative, False, str(exc))
    for relative in [r for r in REQUIRED if r.endswith(".png")]:
        check("png_signature:" + relative, (ROOT / relative).read_bytes()[:8] == b"\x89PNG\r\n\x1a\n")

    splits = read_csv("results/lr_splits.csv")
    grid = read_csv("results/lr_grid.csv")
    classification = read_json("results/classification_summary.json")
    checked("classification_fit_only_vocabulary", verify_vocabularies, splits)
    checked("course_corrections_and_reason_times", verify_corrections)
    check("classification_9_splits", len(splits) == 9, str(len(splits)))
    check("classification_270_fits", len(grid) == 270, str(len(grid)))
    check("classification_group_overlap_zero",
          all(int(r["exact_group_overlap"]) == 0 for r in splits)
          and all(int(r["template_group_overlap"]) == 0 for r in splits if r["protocol"] == "sentence_template"))
    check("classification_sealed_test_unused", classification["data"]["sealed_test_used_for_fit_or_selection"] is False)
    check("classification_225_duplicate_originals", classification["data"]["sealed_test_exact_text_also_in_pool"] == 225)
    check("classification_divergence_explicit",
          all(r["optimization_status"] == "ok" or (not r["val_macro_f1"] and not r["val_loss"]) for r in grid))

    runs = read_csv("results/rec_runs.csv")
    cold = read_csv("results/rec_cold_users.csv")
    rec = read_json("results/rec_summary.json")
    check("recommendation_80_runs", len(runs) == 80, str(len(runs)))
    check("recommendation_split_seeds", sorted({int(r["split_seed"]) for r in runs}) == list(range(42, 52)))
    check("recommendation_init_fixed", {int(r["init_seed"]) for r in runs} == {42})
    check("recommendation_ten_per_combo",
          all(sum(1 for r in runs if r["model"] == model and r["tie_rule"] == tie) == 10
              for model in ("popularity", "itemknn", "mf", "socialmf_fixed")
              for tie in ("numpy_argsort_desc", "item_id_asc")))
    expected_cold_rows = sum(s["cold_users"] for s in rec["split_checks"]) * 4 * 2
    check("recommendation_cold_rows_complete", len(cold) == expected_cold_rows, str(len(cold)))
    check("recommendation_original_and_new_separate", bool(rec["archived_single_seed_reference"]) and len(rec["summary"]) == 8)

    models = read_json("results/models.json")
    check("kmeans_320_assignments", len(models["assignments"]) == 320)
    check("kmeans_reference_separated", models["task_reference_silhouette"]["kind"].startswith("任务书参考值"))
    moderation = read_json("results/moderation.json")
    check("moderation_group_total_200",
          moderation["grouped_metrics"]["groupA"]["day2"]["n"] + moderation["grouped_metrics"]["groupB"]["day2"]["n"] == 200)
    t0788 = moderation["t0788"]
    check("moderation_t0788_dual_property",
          t0788["gold_label"] != t0788["day2_pred_label"] and t0788["day2_evidence"] in t0788["text"])
    reasons = read_json("results/reasons.json")
    check("reason_u0025_complete", len(reasons["response"]) == 10 and all(x["reason_basis"] for x in reasons["response"]))
    check("reason_new_item_fallback", reasons["new_item_response_first"]["reason_basis"][0]["type"] == "new_item_fallback")
    checked("reason_matches_current_code", reason_sources_match, reasons)

    perf = read_json("results/performance.json")
    slices = read_csv("results/perf_slices.csv")
    verify_performance(perf, slices)
    check("performance_old_round5_preserved", (ROOT / "reports" / "perf" / "p95.json").is_file())
    c04 = read_json("reports/day-06/c01-c04-evidence.final.json")
    http = read_json("reports/day-06/c01-c04-http.final.json")
    check("c04_mock_disclosure", c04["c04_stats"]["llm_is_mock"] is True and "Qwen" not in c04["c04_stats"]["llm_model"])
    spans = c04["c04_evidence_span"]
    check("c04_900_spans", spans["texts"] == 900 and 0 < spans["with_evidence"] == spans["with_span"] <= 900
          and not spans["invalid_or_mismatch"])
    check("day06_http_ok", http["status"] == "ok" and http["c04_audit_api"]["last_text_not_truncated"])
    finish()


def finish():
    ok = all(item["ok"] for item in checks)
    output = {"status": "PASS" if ok else "FAIL", "checks": checks,
              "passed": sum(item["ok"] for item in checks), "total": len(checks)}
    RESULTS.mkdir(exist_ok=True)
    (RESULTS / "final_verification.json").write_text(json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"status": output["status"], "passed": output["passed"], "total": output["total"],
                      "failed": [item for item in checks if not item["ok"]]}, ensure_ascii=False, indent=2))
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="默认静态验收；传 --repo 时执行四阶段复跑")
    parser.add_argument("--repo", type=Path, help="被复核仓库")
    parser.add_argument("--only", choices=("models", "recommend", "evidence", "replay"))
    args = parser.parse_args()
    if args.repo is not None:
        ROOT = args.repo.resolve()
        RESULTS = ROOT / "results"
        FIGURES = ROOT / "figures"
        sys.exit(orchestrate(ROOT, args.only))
    if args.only:
        parser.error("--only 必须与 --repo 一起使用")
    main()
