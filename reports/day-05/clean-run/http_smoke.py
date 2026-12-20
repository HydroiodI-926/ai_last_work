#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Day 5 / 5.1 — 四区 HTTP 冒烟（urllib，标准库；真实 uvicorn 进程）。

用法（任意 cwd；脚本自己起停 app）:
    python http_smoke.py --repo <候选副本根> --port 8010 --out <结果 json>

流程：起 app（LLM_BACKEND=mock, PYTHONDONTWRITEBYTECODE=1）→ 等 /api/stats →
登录 → 发布（正常 + 拦截）→ 推荐流 → 审核记录 → /api/stats → 停 app。
只写 --out 指定的 JSON；不写候选副本里的任何文件。
"""
import argparse
import json
import os
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request


def _port_open(port, host="127.0.0.1", timeout=0.3):
    try:
        s = socket.create_connection((host, port), timeout=timeout)
        s.close()
        return True
    except OSError:
        return False


def _wait_ready(base, timeout=90.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(base + "/api/stats", timeout=1.0) as r:
                if r.status == 200:
                    return True
        except Exception:
            time.sleep(0.25)
    return False


def _wait_port_free(port, timeout=30.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if not _port_open(port):
            return True
        time.sleep(0.2)
    return False


def _req(method, url, body=None, timeout=30):
    data = None
    headers = {"Accept": "application/json"}
    if body is not None:
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read()
            status = r.status
            hdrs = dict(r.headers)
    except urllib.error.HTTPError as e:
        raw = e.read()
        status = e.code
        hdrs = dict(e.headers)
    ms = round((time.perf_counter() - t0) * 1000.0, 3)
    try:
        parsed = json.loads(raw.decode("utf-8"))
    except Exception:
        parsed = raw.decode("utf-8", "replace")[:500]
    return {"method": method, "url": url, "status": status,
            "elapsed_ms": ms, "headers": {k: v for k, v in hdrs.items()
                                          if k.lower().startswith("x-")},
            "body": parsed}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", required=True, help="候选副本根目录（含 app/main.py）")
    ap.add_argument("--port", type=int, default=8010)
    ap.add_argument("--out", required=True)
    ap.add_argument("--user", default="u0025")
    ap.add_argument("--k", type=int, default=10)
    a = ap.parse_args(argv)

    py = sys.executable
    base = "http://127.0.0.1:%d" % a.port
    if _port_open(a.port):
        print("PORT_BUSY %d" % a.port, file=sys.stderr)
        return 2

    env = os.environ.copy()
    env.update({"LLM_BACKEND": "mock", "PYTHONDONTWRITEBYTECODE": "1",
                "OPENBLAS_NUM_THREADS": "1", "OMP_NUM_THREADS": "1"})
    env.pop("PERF_SERVER_LOG", None)
    log_path = os.path.abspath(a.out) + ".app.log"
    lf = open(log_path, "w", encoding="utf-8")
    # app/main.py 末尾把端口硬编码成 8000；这里用 -c 包装：载入 app/main.py 取 app 对象，
    # 再用 uvicorn 起在指定端口，避免改候选副本任何文件。
    launcher = (
        "import importlib.util, sys, uvicorn\n"
        "spec = importlib.util.spec_from_file_location('cleanapp', 'app/main.py')\n"
        "m = importlib.util.module_from_spec(spec)\n"
        "spec.loader.exec_module(m)\n"
        "uvicorn.run(m.app, host='127.0.0.1', port=%d, log_level='info')\n" % a.port
    )
    proc = subprocess.Popen([py, "-c", launcher], cwd=os.path.abspath(a.repo),
                            env=env, stdout=lf, stderr=subprocess.STDOUT)
    result = {"schema": "day-05-clean-http-smoke/v1",
              "repo": os.path.abspath(a.repo), "port": a.port,
              "python": py, "llm_backend": "mock",
              "started_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
              "app_log": log_path, "steps": [], "checks": {}}
    try:
        if not _wait_ready(base):
            result["fatal"] = "app not ready in 90s"
            return 3
        # 1) login
        result["steps"].append(_req("POST", base + "/api/login", {"user_id": a.user}))
        result["steps"].append(_req("POST", base + "/api/login", {"user_id": "u9999"}))
        # 2) stats before publish
        result["steps"].append(_req("GET", base + "/api/stats"))
        # 3) recommend before publish
        q = urllib.parse.urlencode({"user_id": a.user, "k": a.k})
        result["steps"].append(_req("GET", base + "/api/recommend?" + q))
        # 4) publish — normal (should pass moderation)
        normal_text = "今晚图书馆三楼自习，有人一起吗"
        result["steps"].append(_req("POST", base + "/api/publish", {"text": normal_text}))
        # 5) publish — blocked (ad)
        ad_text = "校园代写作业加微信，一篇五十元"
        result["steps"].append(_req("POST", base + "/api/publish", {"text": ad_text}))
        # 6) publish — too short (400)
        result["steps"].append(_req("POST", base + "/api/publish", {"text": "abc"}))
        # 7) recommend after publish
        result["steps"].append(_req("GET", base + "/api/recommend?" + q))
        # 8) audit records
        result["steps"].append(_req("GET", base + "/api/audit?limit=20"))
        # 9) stats after publish
        result["steps"].append(_req("GET", base + "/api/stats"))
        # 10) batch endpoint (may be 404 on baseline app)
        result["steps"].append(_req("POST", base + "/api/recommend/batch",
                                    {"requests": [{"request_id": "b001", "user_id": a.user, "k": a.k}]}))
    finally:
        try:
            lf.close()
        except Exception:
            pass
        try:
            proc.terminate()
            proc.wait(timeout=10)
        except Exception:
            try:
                proc.kill()
            except Exception:
                pass
        _wait_port_free(a.port, 30)

    result["finished_at"] = time.strftime("%Y-%m-%dT%H:%M:%S")
    st = result["steps"]
    by = {s["url"].split(base)[-1].split("?")[0] + "|" + s["method"]: s for s in st}

    def _get(path, method="GET"):
        return by.get(path + "|" + method)

    login_ok = _get("/api/login", "POST")
    rec_before = st[3]["body"]
    pub_normal = st[4]["body"]
    pub_blocked = st[5]["body"]
    pub_short = st[6]
    rec_after = st[7]["body"]
    audit = st[8]["body"]
    stats_after = st[9]["body"]
    batch = st[10]

    result["checks"] = {
        "login_ok_200": st[0]["status"] == 200,
        "login_unknown_404": st[1]["status"] == 404,
        "publish_normal_200": st[4]["status"] == 200,
        "publish_normal_published_true": isinstance(pub_normal, dict) and pub_normal.get("published") is True,
        "publish_blocked_200": st[5]["status"] == 200,
        "publish_blocked_published_false": isinstance(pub_blocked, dict) and pub_blocked.get("published") is False,
        "publish_too_short_400": pub_short["status"] == 400,
        "recommend_200": st[3]["status"] == 200 and st[7]["status"] == 200,
        "recommend_count": len(rec_before) if isinstance(rec_before, list) else None,
        "recommend_items_have_reason_basis": (all("reason_basis" in x for x in rec_before)
                                              if isinstance(rec_before, list) and rec_before else False),
        "recommend_items_have_content_version": (all("content_version" in x for x in rec_before)
                                                 if isinstance(rec_before, list) and rec_before else False),
        "audit_200": st[8]["status"] == 200,
        "audit_records": len(audit) if isinstance(audit, list) else None,
        "stats_content_version": stats_after.get("content_version") if isinstance(stats_after, dict) else None,
        "batch_status": batch["status"],
        "recommend_after_equals_before": rec_before == rec_after,
    }
    # N04 reason text checks (only meaningful if reason_basis present)
    reasons = [x.get("reason", "") for x in rec_before] if isinstance(rec_before, list) else []
    result["checks"]["reasons_total"] = len(reasons)
    result["checks"]["reason_no_duplicated_punct"] = all(("。，" not in r and "。所以" not in r) for r in reasons)
    result["checks"]["reason_single_period"] = all(r.count("。") == 1 for r in reasons) if reasons else None
    result["checks"]["reason_has_target_title"] = (
        all(x.get("title", "\0") in x.get("reason", "") for x in rec_before)
        if isinstance(rec_before, list) and rec_before else None)
    result["checks"]["reason_has_no_generic_category_phrase"] = all(
        "与你关注方向相近" not in r for r in reasons)

    with open(os.path.abspath(a.out), "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    print(json.dumps({"out": os.path.abspath(a.out),
                      "statuses": [(s["method"], s["url"].split(base)[-1], s["status"]) for s in st],
                      "checks": result["checks"]}, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
