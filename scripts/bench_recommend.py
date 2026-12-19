#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Day 4 / 4.4 推荐性能基准客户端（标准库 urllib，无第三方 HTTP 依赖）。

按 reports/perf/protocol.md §7 的 CLI：
  python scripts/bench_recommend.py --requests reports/perf/requests.json \
      --base-url http://127.0.0.1:8000 --concurrency 1 --warmup 20 --n 240 \
      --repeat 3 --variant day4-opt-off --out reports/perf/raw/day4-opt-off

写 <out>/c<level>_r<rep>.jsonl（每行一请求的逐请求原始时延）与 <out>/summary.json。
每档/每 repeat 应先重启一个新的 app 进程（cache/content_version=0）；本脚本不负责起停进程。
"""
import argparse
import concurrent.futures
import datetime
import hashlib
import json
import math
import os
import platform
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid

EXPECTED_REQUESTS_SHA256 = "3c2a16dd68dd3b93a3705c063a840a7faff6f1cc20ae04c4eb1a9c35103acc2d"


def _sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def _percentile(xs, q):
    """线性插值分位数（与 numpy.percentile(x,q,method='linear') 同）。xs 非空有序或乱序都行。"""
    if not xs:
        return None
    a = sorted(float(x) for x in xs)
    if len(a) == 1:
        return a[0]
    pos = (len(a) - 1) * q
    lo = int(math.floor(pos))
    hi = int(math.ceil(pos))
    if lo == hi:
        return a[lo]
    return a[lo] + (a[hi] - a[lo]) * (pos - lo)


def _stats(xs):
    xs = [float(x) for x in xs if x is not None]
    if not xs:
        return {"n": 0, "min": None, "mean": None, "p50": None, "p90": None,
                "p95": None, "p99": None, "max": None}
    return {
        "n": len(xs),
        "min": round(min(xs), 3),
        "mean": round(sum(xs) / len(xs), 3),
        "p50": round(_percentile(xs, 0.50), 3),
        "p90": round(_percentile(xs, 0.90), 3),
        "p95": round(_percentile(xs, 0.95), 3),
        "p99": round(_percentile(xs, 0.99), 3),
        "max": round(max(xs), 3),
    }


def _hf(headers, name):
    """从 HTTPMessage/ dict 读 float header；缺失或非法返回 None。"""
    try:
        v = headers.get(name)
    except Exception:
        v = None
    if v is None or str(v).strip() == "":
        return None
    try:
        return float(v)
    except (ValueError, TypeError):
        return None


def _hi(headers, name):
    v = _hf(headers, name)
    return int(round(v)) if v is not None else None


def _hb(headers, name):
    """X-Cache-Hit: 1/true/yes -> True, 0/false/no -> False, 缺失 -> None."""
    try:
        v = headers.get(name)
    except Exception:
        v = None
    if v is None or str(v).strip() == "":
        return None
    s = str(v).strip().lower()
    if s in ("1", "true", "yes", "y"):
        return True
    if s in ("0", "false", "no", "n"):
        return False
    return None


def _content_version_from_body(body_bytes):
    try:
        obj = json.loads(body_bytes.decode("utf-8"))
        if isinstance(obj, list) and obj and isinstance(obj[0], dict):
            return obj[0].get("content_version")
        if isinstance(obj, dict):
            return obj.get("content_version")
    except Exception:
        pass
    return None


def _do_one(base_url, req, level, rep, variant, seq, timeout_s):
    """发送一个请求，返回逐请求记录 dict（不抛异常）。"""
    url = base_url.rstrip("/") + "/api/recommend?" + urllib.parse.urlencode(
        {"user_id": req["user_id"], "k": req["k"]})
    start_ns = time.perf_counter_ns()
    rec = {
        "run_id": "%s-c%d-r%d" % (variant, level, rep),
        "variant": variant, "concurrency": level, "repeat": rep,
        "request_id": req.get("request_id"), "seq": seq,
        "block": req.get("block"), "block_name": req.get("block_name"),
        "user_id": req["user_id"], "k": req["k"],
        "start_ns": start_ns, "end_ns": None, "client_total_ms": None,
        "http_status": None, "content_version": None, "cache_hit": None,
        "response_sha256": None,
        "server_total_ms": None,
        "stage_cache_ms": None, "stage_score_ms": None, "stage_rank_ms": None,
        "stage_reason_ms": None, "stage_serialize_ms": None,
        "stage_other_ms": None, "explain_calls": None, "error": None,
    }
    try:
        r = urllib.request.Request(url, method="GET",
                                   headers={"X-Request-Id": str(req.get("request_id", "")),
                                            "Accept": "application/json"})
        with urllib.request.urlopen(r, timeout=timeout_s) as resp:
            body = resp.read()
            end_ns = time.perf_counter_ns()
            rec["end_ns"] = end_ns
            rec["client_total_ms"] = round((end_ns - start_ns) / 1_000_000.0, 3)
            rec["http_status"] = getattr(resp, "status", None) or resp.getcode()
            rec["response_sha256"] = hashlib.sha256(body).hexdigest()
            h = resp.headers
            rec["content_version"] = _hi(h, "X-Content-Version")
            if rec["content_version"] is None:
                rec["content_version"] = _content_version_from_body(body)
            rec["cache_hit"] = _hb(h, "X-Cache-Hit")
            rec["server_total_ms"] = _hf(h, "X-Server-Total-Ms")
            rec["stage_cache_ms"] = _hf(h, "X-Stage-Cache-Ms")
            rec["stage_score_ms"] = _hf(h, "X-Stage-Score-Ms")
            rec["stage_rank_ms"] = _hf(h, "X-Stage-Rank-Ms")
            rec["stage_reason_ms"] = _hf(h, "X-Stage-Reason-Ms")
            rec["stage_serialize_ms"] = _hf(h, "X-Stage-Serialize-Ms")
            rec["explain_calls"] = _hi(h, "X-Explain-Calls")
            if rec["server_total_ms"] is not None:
                parts = [rec["stage_cache_ms"], rec["stage_score_ms"], rec["stage_rank_ms"],
                         rec["stage_reason_ms"], rec["stage_serialize_ms"]]
                if all(x is not None for x in parts):
                    rec["stage_other_ms"] = round(
                        rec["server_total_ms"] - sum(parts), 3)
    except Exception as exc:  # noqa: BLE001
        rec["end_ns"] = time.perf_counter_ns()
        rec["client_total_ms"] = round((rec["end_ns"] - start_ns) / 1_000_000.0, 3)
        rec["error"] = "%s: %s" % (type(exc).__name__, exc)
    return rec


def _read_server_log(path):
    """读 app 侧 PERF_SERVER_LOG JSONL，按 request_id 索引（可能有多条，取最后一条）。"""
    if not path or not os.path.exists(path):
        return {}
    out = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                o = json.loads(line)
            except ValueError:
                continue
            rid = o.get("request_id")
            if rid is not None:
                out[str(rid)] = o
    return out


def _apply_server_log(rec, sl):
    if not sl:
        return
    for k in ("server_total_ms", "stage_cache_ms", "stage_score_ms", "stage_rank_ms",
              "stage_reason_ms", "stage_serialize_ms", "cache_hit", "explain_calls",
              "content_version"):
        if rec.get(k) is None and sl.get(k) is not None:
            rec[k] = sl.get(k)
    if rec.get("server_total_ms") is not None and rec.get("stage_other_ms") is None:
        parts = [rec.get("stage_cache_ms"), rec.get("stage_score_ms"), rec.get("stage_rank_ms"),
                 rec.get("stage_reason_ms"), rec.get("stage_serialize_ms")]
        if all(x is not None for x in parts):
            rec["stage_other_ms"] = round(rec["server_total_ms"] - sum(parts), 3)


def _agg(records):
    """按 level 聚合（records 已只是该 level）。"""
    ok = [r for r in records if r.get("http_status") == 200 and not r.get("error")]
    err = [r for r in records if r.get("error")]
    nonok = [r for r in records if r.get("http_status") != 200 and not r.get("error")]
    body = {
        "n": len(records), "n_success": len(ok), "n_error": len(err),
        "n_non_200": len(nonok),
        "client_total_ms": _stats([r.get("client_total_ms") for r in ok]),
        "server_total_ms": _stats([r.get("server_total_ms") for r in ok]),
        "client_total_ms_cold": _stats([r.get("client_total_ms") for r in ok if r.get("block") == 0]),
        "client_total_ms_hot": _stats([r.get("client_total_ms") for r in ok if r.get("block") != 0]),
        "stage_p95": {k: _stats([r.get(k) for r in ok])["p95"]
                      for k in ("stage_cache_ms", "stage_score_ms", "stage_rank_ms",
                                "stage_reason_ms", "stage_serialize_ms", "stage_other_ms")},
        "cache_hit_count": sum(1 for r in ok if r.get("cache_hit") is True),
        "cache_hit_count_all": sum(1 for r in records if r.get("cache_hit") is True),
        "explain_calls_sum": sum(int(r.get("explain_calls") or 0) for r in ok),
        "content_version_set": sorted(set(str(r.get("content_version")) for r in ok)),
    }
    return body


def _parse_levels(s):
    return [int(x.strip()) for x in str(s).split(",") if x.strip()]


def main(argv=None):
    ap = argparse.ArgumentParser(description="Day4 recommend P95 benchmark client")
    ap.add_argument("--requests", required=True, help="reports/perf/requests.json")
    ap.add_argument("--base-url", default="http://127.0.0.1:8000")
    ap.add_argument("--concurrency", default="1,4,8", help="comma list, e.g. 1,4,8 or single 1")
    ap.add_argument("--warmup", type=int, default=20, help="discard warmup request count per level/repeat")
    ap.add_argument("--n", type=int, default=None, help="effective requests per level (default all in file)")
    ap.add_argument("--repeat", type=int, default=3)
    ap.add_argument("--variant", default="day4-opt-off",
                    choices=["day4-opt-off", "day4-opt-on", "teacher-original-reference"])
    ap.add_argument("--out", required=True)
    ap.add_argument("--server-log", default=None)
    ap.add_argument("--timeout-ms", type=int, default=30000)
    ap.add_argument("--allow-sha-mismatch", action="store_true")
    a = ap.parse_args(argv)

    req_path = os.path.abspath(a.requests)
    with open(req_path, encoding="utf-8") as f:
        data = json.load(f)
    reqs = data.get("requests", [])
    warm = data.get("warmup_requests", [])
    if a.n is None:
        a.n = len(reqs)
    # ---- 校验请求集 count + sha ------------------------------------------------
    sha = _sha256_file(req_path)
    problems = []
    if len(reqs) != data.get("request_count", data.get("request_count", -1)):
        problems.append("len(requests)=%d != request_count=%s" % (len(reqs), data.get("request_count")))
    if len(warm) != data.get("warmup_requests_per_level", len(warm)):
        problems.append("len(warmup_requests)=%d != warmup_requests_per_level=%s" % (len(warm), data.get("warmup_requests_per_level")))
    if a.n != len(reqs):
        problems.append("--n=%d != len(requests)=%d" % (a.n, len(reqs)))
    if a.warmup != len(warm):
        problems.append("--warmup=%d != len(warmup_requests)=%d" % (a.warmup, len(warm)))
    if sha != EXPECTED_REQUESTS_SHA256 and not a.allow_sha_mismatch:
        problems.append("requests sha256=%s != expected %s (use --allow-sha-mismatch to override)"
                        % (sha, EXPECTED_REQUESTS_SHA256))
    if problems:
        for p in problems:
            print("REQUESTS_VALIDATION_FAILED:", p, file=sys.stderr)
        return 2

    levels = _parse_levels(a.concurrency)
    os.makedirs(a.out, exist_ok=True)
    started = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
    command = " ".join([sys.executable] + (argv if argv is not None else sys.argv))
    all_by_level = []
    for level in levels:
        level_records = []
        repeat_summaries = []
        for rep in range(1, a.repeat + 1):
            # warmup (discard; do not write to jsonl)
            for w in warm[:a.warmup]:
                _do_one(a.base_url, w, level, rep, a.variant,
                        seq=-(w.get("request_id") or 0) if isinstance(w.get("request_id"), int) else -1,
                        timeout_s=a.timeout_ms / 1000.0)
            # measurement: ThreadPoolExecutor(N), 按 seq 提交（完成顺序乱，按 seq 回填）
            records = [None] * len(reqs)
            with concurrent.futures.ThreadPoolExecutor(max_workers=level) as ex:
                futs = {ex.submit(_do_one, a.base_url, r, level, rep, a.variant, r.get("seq", i + 1), a.timeout_ms / 1000.0): i
                        for i, r in enumerate(reqs)}
                for fut in concurrent.futures.as_completed(futs):
                    i = futs[fut]
                    records[i] = fut.result()
            # optional server log supplement
            sl = _read_server_log(a.server_log) if a.server_log else {}
            for r in records:
                if sl:
                    _apply_server_log(r, sl.get(str(r.get("request_id"))))
            path = os.path.join(a.out, "c%d_r%d.jsonl" % (level, rep))
            with open(path, "w", encoding="utf-8") as f:
                for r in records:
                    f.write(json.dumps(r, ensure_ascii=False) + "\n")
            level_records.extend(records)
            repeat_summaries.append({
                "repeat": rep, "file": path, "n": len(records),
                "n_error": sum(1 for x in records if x.get("error")),
                "client_total_ms": _stats([x.get("client_total_ms") for x in records
                                            if x.get("http_status") == 200]),
            })

        agg = _agg(level_records)
        agg["concurrency"] = level
        agg["repeats"] = repeat_summaries
        all_by_level.append(agg)

    summary = {
        "schema": "day-04-bench-summary/v1",
        "variant": a.variant,
        "started_at": started,
        "finished_at": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
        "command": command,
        "cwd": os.getcwd(),
        "environment": {
            "python": sys.executable, "python_version": sys.version.split()[0],
            "sys_platform": platform.platform(), "numpy": _numpy_version(),
        },
        "requests_file": req_path, "requests_sha256": sha,
        "requests_sha256_expected": EXPECTED_REQUESTS_SHA256,
        "requests_sha256_match": sha == EXPECTED_REQUESTS_SHA256,
        "request_count": len(reqs), "warmup_count": len(warm),
        "n": a.n, "warmup": a.warmup, "repeat": a.repeat,
        "concurrency_levels": levels,
        "levels": all_by_level,
        "total_n": sum(x["n"] for x in all_by_level),
        "total_errors": sum(x["n_error"] for x in all_by_level),
    }
    with open(os.path.join(a.out, "summary.json"), "w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2)
    print("wrote", a.out, "levels", levels, "total_n", summary["total_n"])
    return 0


def _numpy_version():
    try:
        import numpy
        return numpy.__version__
    except Exception:
        return None


if __name__ == "__main__":
    sys.exit(main())
