"""本机 HTTP 批量与单条请求对照。仅使用一次性内存库和当前进程的随机端口。
python -B reports/report_checks/serving.py 将一次新实验输出到标准输出。
python -B reports/report_checks/serving.py --check 仅重算归档，毫秒数依赖机器。
"""
import argparse
import http.client
import json
import os
from pathlib import Path
import secrets
import socket
import sys
import threading
import time

import numpy as np

BASE = Path(__file__).resolve().parents[2]
USERS = ("u0025", "u0033", "u0320")
SAMPLES = 120
WARM = 10
BLOCKED = "出售本学期期末考试答案，需要的同学私聊。"
APPROVED = "周六下午三点在图书馆门口集合，一起讨论期末报告。"


def summarize(measurements):
    if len(measurements) != SAMPLES:
        raise ValueError("测量组数变化")
    for i, row in enumerate(measurements):
        if len(row) != 4 or row[0] != i or row[1] != i % 2 or min(row[2:]) <= 0:
            raise ValueError("计时记录缺失或交替次序有误")
    result = {"pairs": SAMPLES}
    for j, name in enumerate(("three_get", "one_post"), 2):
        v = [row[j] / 1e6 for row in measurements]
        result[name] = {f"p{k}_ms": round(float(np.percentile(v, k, method="linear")), 3)
                        for k in (50, 95)}
    return result


def measure(conn):
    def request(path, body=None, token=None):
        headers = {"Content-Type": "application/json"}
        if token:
            headers["Authorization"] = "Bearer " + token
        conn.request("GET" if body is None else "POST", "/api/" + path,
                     None if body is None else json.dumps(body).encode(), headers)
        resp = conn.getresponse()
        raw = resp.read()
        if resp.status != 200:
            raise RuntimeError(f"{path} HTTP {resp.status}")
        return json.loads(raw)

    initial = request("stats")
    if not initial["llm_is_mock"] or initial["content_version"] != 0 or initial["items"] != 60:
        raise RuntimeError("演示起点不符")
    admin = request("login", {"user_id": "admin", "password": os.environ["APP_ADMIN_PASSWORD"]})["token"]
    payload = {"requests": [{"user_id": uid, "request_id": uid, "k": 10} for uid in USERS]}

    def singles():
        return [request("recommend?user_id=" + u + "&k=10", token=admin) for u in USERS]

    def batch():
        response = request("recommend/batch", payload, admin)
        rows = response["results"]
        if [x["request_id"] for x in rows] != list(USERS) or [x["user_id"] for x in rows] != list(USERS):
            raise ValueError("批量查询顺序不一致")
        return [x["items"] for x in rows]

    # 计时包括本机请求、接收和 JSON 解码，不含结果间的比较。
    measurements = []
    for i in range(-WARM, SAMPLES):
        times, output = [0, 0], [None, None]
        for j in (i % 2, 1 - i % 2):
            fn = (singles, batch)[j]
            start = time.perf_counter_ns()
            output[j] = fn()
            times[j] = time.perf_counter_ns() - start
        if output[0] != output[1]:
            raise ValueError("每组返回的帖子、顺序或依据不一致")
        if i >= 0:
            measurements.append([i, i % 2, *times])

    # 计时结束后验证网页使用的同一组接口，投稿不污染计时样本。
    uid = USERS[0]
    password = secrets.token_urlsafe(18)
    request("register", {"user_id": uid, "password": password})
    who = request("login", {"user_id": uid, "password": password})["token"]
    first = request("recommend?k=10", token=who)[0]
    blocked = request("publish", {"text": BLOCKED}, who)
    mid = request("stats")
    ok = request("publish", {"text": APPROVED}, who)
    latest = request("recommend?k=10", token=who)[0]
    end = request("stats")
    history = request("audit?limit=5", token=who)
    a = blocked["audit"]
    start, stop = a["evidence_span"]
    if not (a["evidence"] and a["evidence"] == BLOCKED[start:stop] and not blocked["published"]
            and ok["published"] and latest["item_id"] == ok["item_id"]
            and {row["text"] for row in history} == {BLOCKED, APPROVED}
            and first["reason_basis"][0]["type"] == "itemknn_similarity"
            and latest["reason_basis"][0]["type"] == "new_item_fallback"
            and [initial["items"], mid["items"], end["items"]] == [60, 60, 61]):
        raise ValueError("审核、发布、推荐及记录查询未对齐")
    return {"users": USERS, "k": 10, "python": sys.version.split()[0], "numpy": np.__version__,
            "method": "HTTP/1.1 localhost, one persistent connection, sequential, alternating order",
            "warmup_pairs": WARM, "cache": True, "matrix_reuse": True, "responses_equal": True,
            "test_session": {"backend": initial["llm_backend"], "before": first["item_id"],
                "reason_type": first["reason_basis"][0]["type"], "blocked": BLOCKED, "label": a["label"],
                "evidence": a["evidence"], "span": [start, stop], "accepted": APPROVED,
                "published_id": ok["item_id"], "latest": latest["item_id"],
                "reason_after": latest["reason_basis"][0]["type"], "audit_rows": len(history),
                "item_counts": [initial["items"], mid["items"], end["items"]]},
            "summary": summarize(measurements),
            "columns": ["index", "post_first", "three_get_ns", "one_post_ns"], "measurements": measurements}


def run():
    import uvicorn
    sys.path.insert(0, str(BASE))
    os.environ.update(APP_ADMIN_PASSWORD=secrets.token_urlsafe(32), APP_DB_PATH=":memory:",
                      APP_AUTH_MODE="strict", PERF_SERVER_LOG="", LLM_BACKEND="mock",
                      REC_CACHE_ENABLED="1", REC_BATCH_ENABLED="1")
    from app.main import app

    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        cfg = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error", access_log=False)
        server = uvicorn.Server(cfg)
        worker = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        worker.start()
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        try:
            deadline = time.monotonic() + 20
            while not server.started:
                if time.monotonic() > deadline or not worker.is_alive():
                    raise RuntimeError("本机服务未能启动")
                time.sleep(0.03)
            return measure(conn)
        finally:
            conn.close()
            server.should_exit = True
            worker.join(10)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    if args.check:
        record = json.loads(Path(__file__).with_suffix(".json").read_text("utf8"))
        if (summarize(record["measurements"]) != record["summary"] or not record["responses_equal"]
                or record["users"] != list(USERS) or record["warmup_pairs"] != WARM):
            raise SystemExit("计时档案与摘要不符")
        print("OK", record["summary"])
    else:
        print(json.dumps(run(), ensure_ascii=False, indent=2))
