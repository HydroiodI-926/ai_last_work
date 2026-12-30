#!/usr/bin/env python3
"""最终代码性能复测：真实 uvicorn，两变体×3 并发×3 次，保留 4320 条原始记录。"""
import csv
import hashlib
import json
import os
import platform
import shutil
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results"
RAW = RESULTS / "perf_raw"
PORT = 8022
BASE = "http://127.0.0.1:%d" % PORT
sys.path.insert(0, str(ROOT / "scripts"))
import bench_recommend as BR  # noqa: E402


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def sha256_lf(path):
    return hashlib.sha256(Path(path).read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def port_free():
    sock = socket.socket()
    try:
        sock.bind(("127.0.0.1", PORT))
        return True
    except OSError:
        return False
    finally:
        sock.close()


def wait_ready(proc):
    for _ in range(120):
        if proc.poll() is not None:
            return False
        try:
            with urllib.request.urlopen(BASE + "/api/stats", timeout=2) as response:
                if response.status == 200:
                    return True
        except Exception:
            time.sleep(0.25)
    return False


def percentile(rows, field, q=0.95):
    return BR._stats([r.get(field) for r in rows if r.get("http_status") == 200])["p95"] if q == 0.95 else None


def aggregate(records, variant, level, cache_state):
    if cache_state == "cold":
        subset = [r for r in records if r.get("block") == 0]
    elif cache_state == "hot":
        subset = [r for r in records if r.get("block") != 0]
    else:
        subset = list(records)
    ok = [r for r in subset if r.get("http_status") == 200 and not r.get("error")]
    row = {"variant": variant, "concurrency": level, "cache_state": cache_state,
           "n": len(subset), "n_success": len(ok), "n_error": len(subset) - len(ok)}
    for field in ("client_total_ms", "server_total_ms"):
        stats = BR._stats([r.get(field) for r in ok])
        for name, value in stats.items():
            row[field + "_" + name] = value
    for field in ("stage_cache_ms", "stage_score_ms", "stage_rank_ms", "stage_reason_ms",
                  "stage_serialize_ms", "stage_other_ms"):
        row[field + "_p95"] = BR._stats([r.get(field) for r in ok])["p95"]
    row["cache_hits"] = sum(r.get("cache_hit") is True for r in ok)
    row["content_versions"] = ";".join(sorted({str(r.get("content_version")) for r in ok}))
    return row


def main():
    if not port_free():
        raise RuntimeError("port %d is already in use" % PORT)
    RAW.mkdir(parents=True, exist_ok=True)
    requests = ROOT / "reports" / "perf" / "requests.json"
    # compat 压测不复核预置帖、不加载审核权重、不访问静态页面。
    source_files = ["app/main.py", "app/auth.py", "app/store.py", "ml/data.py",
                    "ml/recommend.py", "ml/recommend_service.py", "ml/llm_client.py",
                    "scripts/bench_recommend.py", "scripts/experiment_performance.py",
                    "data/users.csv", "data/items.csv", "data/interactions.csv", "data/context.csv"]
    metadata = {
        "schema": "final-performance-run/v2",
        "git_commit": subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip(),
        "working_tree_note": "结果由当前工作树实际进程产生；除 commit 外必须同时核对 source_sha256。",
        "source_sha256": {name: sha256(ROOT / name) for name in source_files},
        "source_sha256_lf": {name: sha256_lf(ROOT / name) for name in source_files},
        "environment": {"python": sys.version.split()[0], "numpy": np.__version__, "os": platform.platform()},
        "protocol": {"method": "GET", "path": "/api/recommend", "k": 10, "n": 240, "warmup": 20,
                     "levels": [1, 4, 8], "repeats": 3, "variants": ["day4-opt-off", "day4-opt-on"],
                     "requests_sha256": sha256(requests), "requests_sha256_lf": sha256_lf(requests),
                     "fresh_process_per_run": True},
        "runs": [],
    }
    all_records = {}
    for variant, cache_enabled, batch_enabled in (("day4-opt-off", "0", "0"), ("day4-opt-on", "1", "1")):
        for level in (1, 4, 8):
            all_records[(variant, level)] = []
            for repeat in range(1, 4):
                env = dict(os.environ)
                # 压测子进程只读原始推荐，隔离演示库、登录状态和请求日志。
                env.update({"APP_AUTH_MODE": "compat", "PERF_SERVER_LOG": "",
                            "LLM_BACKEND": "mock", "REC_CACHE_ENABLED": cache_enabled,
                            "REC_BATCH_ENABLED": batch_enabled, "PYTHONIOENCODING": "utf-8"})
                code = "import uvicorn,app.main as M;uvicorn.run(M.app,host='127.0.0.1',port=%d,log_level='error')" % PORT
                started = time.strftime("%Y-%m-%dT%H:%M:%S%z")
                proc = subprocess.Popen([sys.executable, "-B", "-c", code], cwd=str(ROOT), env=env,
                                        stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
                out_dir = RAW / variant
                out_dir.mkdir(parents=True, exist_ok=True)
                work_dir = RAW / "_work" / ("%s_c%d_r%d" % (variant, level, repeat))
                work_dir.mkdir(parents=True, exist_ok=True)
                command = [sys.executable, "-B", str(ROOT / "scripts" / "bench_recommend.py"),
                           "--requests", str(requests), "--base-url", BASE, "--concurrency", str(level),
                           "--warmup", "20", "--n", "240", "--repeat", "1", "--variant", variant,
                           "--out", str(work_dir), "--timeout-ms", "30000"]
                try:
                    if not wait_ready(proc):
                        output = proc.stdout.read(2000) if proc.poll() is not None and proc.stdout else b""
                        raise RuntimeError("app failed to start: " + output.decode("utf-8", "replace"))
                    completed = subprocess.run(command, cwd=str(ROOT), env=env, capture_output=True, text=True, timeout=180)
                    if completed.returncode:
                        raise RuntimeError("benchmark failed: " + completed.stdout + completed.stderr)
                    generated_file = work_dir / ("c%d_r1.jsonl" % level)  # 子进程每次 --repeat 1
                    raw_file = out_dir / ("c%d_r%d.jsonl" % (level, repeat))
                    shutil.copyfile(generated_file, raw_file)
                    records = [json.loads(line) for line in raw_file.read_text(encoding="utf-8").splitlines() if line]
                    if (len(records) != metadata["protocol"]["n"]
                            or len({r["request_id"] for r in records}) != len(records)
                            or any(r.get("http_status") != 200 or r.get("error")
                                   or not r.get("response_sha256") for r in records)):
                        raise RuntimeError("invalid raw records in " + str(raw_file))
                    all_records[(variant, level)].extend(records)
                    run_summary = json.loads((work_dir / "summary.json").read_text(encoding="utf-8"))
                    summary_target = RAW / "run_summaries" / ("%s_c%d_r%d.json" % (variant, level, repeat))
                    summary_target.parent.mkdir(exist_ok=True)
                    summary_target.write_text(json.dumps(run_summary, ensure_ascii=False, indent=2), encoding="utf-8")
                    metadata["runs"].append({"variant": variant, "concurrency": level, "repeat": repeat,
                                             "app_pid": proc.pid, "started_at": started,
                                             "finished_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
                                             "raw_file": str(raw_file.relative_to(ROOT)), "records": len(records),
                                             "errors": 0, "command": ["python", *[v.replace(str(ROOT) + os.sep, "") for v in command[1:]]],
                                             "content_versions": sorted({r.get("content_version") for r in records})})
                    # _work 保留为本次新增中间证据，避免 Windows 下即时清理引起目录竞争。
                    print("finished", variant, "c", level, "r", repeat, flush=True)
                finally:
                    proc.terminate()
                    try:
                        proc.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        proc.kill()
                        proc.wait(timeout=5)
    (RAW / "run_metadata.json").write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8")

    slice_rows = []
    aggregates = {}
    for variant in ("day4-opt-off", "day4-opt-on"):
        for level in (1, 4, 8):
            records = all_records[(variant, level)]
            aggregates["%s|c%d" % (variant, level)] = {
                state: aggregate(records, variant, level, state) for state in ("all", "cold", "hot")}
            for state in ("all", "cold", "hot"):
                slice_rows.append(aggregates["%s|c%d" % (variant, level)][state])
    with (RESULTS / "perf_slices.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(slice_rows[0]))
        writer.writeheader()
        writer.writerows(slice_rows)
    semantic_mismatches, checked = [], 0
    for level in (1, 4, 8):
        for repeat in range(1, 4):
            paths = {variant: RAW / variant / ("c%d_r%d.jsonl" % (level, repeat))
                     for variant in ("day4-opt-off", "day4-opt-on")}
            bodies = {}
            for variant, path in paths.items():
                bodies[variant] = {r["request_id"]: r["response_sha256"] for r in
                                   (json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line)}
            if bodies["day4-opt-off"].keys() != bodies["day4-opt-on"].keys():
                raise RuntimeError("优化前后请求编号不一致")
            for request_id in sorted(bodies["day4-opt-off"]):
                checked += 1
                if bodies["day4-opt-off"][request_id] != bodies["day4-opt-on"].get(request_id):
                    semantic_mismatches.append({"concurrency": level, "repeat": repeat, "request_id": request_id})
    comparisons = {}
    for level in (1, 4, 8):
        off = aggregates["day4-opt-off|c%d" % level]["all"]
        on = aggregates["day4-opt-on|c%d" % level]["all"]
        comparisons["c%d" % level] = {
            "client_p95_off": off["client_total_ms_p95"], "client_p95_on": on["client_total_ms_p95"],
            "client_p95_change_percent": round((on["client_total_ms_p95"] / off["client_total_ms_p95"] - 1) * 100, 3),
            "server_p95_off": off["server_total_ms_p95"], "server_p95_on": on["server_total_ms_p95"],
            "server_p95_change_percent": round((on["server_total_ms_p95"] / off["server_total_ms_p95"] - 1) * 100, 3),
        }
    output = {**metadata, "aggregates": aggregates, "comparisons": comparisons,
              "same_semantic": {"checked_requests": checked, "mismatches": semantic_mismatches,
                                "all_identical": not semantic_mismatches},
              "interpretation": ["收益必须按 c1/c4/c8 分别报告，不把某一并发档外推到全部负载。",
                                 "各阶段 P95 来自不同请求，不能相加得到端到端 P95。",
                                 "冷/热缓存行分开报告；冷请求与热请求混合比例见 perf_slices.csv。",
                                 "旧 reports/perf/round5 保留为历史结果，本文件才是当前工作树复测。"]}
    (RESULTS / "performance.json").write_text(json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"comparisons": comparisons, "same_semantic": output["same_semantic"]}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
