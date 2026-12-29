#!/usr/bin/env python3
"""统一仓库最终静态验收：检查补充实验、图、页面证据与版本一致性。"""
import argparse
import csv
import hashlib
import json
import os
import platform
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
        completed = subprocess.run(command, cwd=str(ROOT), env=env, capture_output=True, text=True,
                                   encoding="utf-8", errors="replace")
        log_path = run_dir / ("%s-%02d.log" % (stage, index))
        log_path.write_text(completed.stdout + completed.stderr, encoding="utf-8")
        records.append({"script": relative, "command": command, "exit_code": completed.returncode,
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
    summary = {"repo": str(repo), "git_commit": commit, "python": sys.version,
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
    check("reason_matches_current_code", reasons["recommend_service_sha256"] == sha256(ROOT / "ml" / "recommend_service.py"))

    perf = read_json("results/performance.json")
    slices = read_csv("results/perf_slices.csv")
    raw_records = list((RESULTS / "perf_raw").glob("day4-opt-*/*.jsonl"))
    check("performance_18_raw_runs", len(raw_records) == 18, str(len(raw_records)))
    check("performance_4320_records", sum(len(path.read_text(encoding="utf-8").splitlines()) for path in raw_records) == 4320)
    check("performance_18_slice_rows", len(slices) == 18, str(len(slices)))
    check("performance_semantics_identical", perf["same_semantic"]["all_identical"] is True)
    check("performance_source_matches_current",
          all(perf["source_sha256"][name] == sha256(ROOT / name) for name in perf["source_sha256"]))
    check("performance_old_round5_preserved", (ROOT / "reports" / "perf" / "p95.json").is_file())
    c04 = read_json("reports/day-06/c01-c04-evidence.final.json")
    http = read_json("reports/day-06/c01-c04-http.final.json")
    check("c04_mock_disclosure", c04["c04_stats"]["llm_is_mock"] is True and "Qwen" not in c04["c04_stats"]["llm_model"])
    check("c04_900_spans", c04["c04_evidence_span"]["texts"] == 900 and not c04["c04_evidence_span"]["invalid_or_mismatch"])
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
