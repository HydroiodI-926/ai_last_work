"""校园社群大模型推荐与审核平台后端。

启动: python app/main.py  ->  http://127.0.0.1:8000
页面: 登录 / 发布 / 推荐流 / 审核反馈

Day 4 4.3: 接入 RecommendService（F09/F10），理由可核验、审核证据/降级状态、
发布通过后的动态候选 + content_version + 缓存失效，以及服务端阶段计时响应头。
"""
import json
import os
import sys
import threading
import time

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, Response
from fastapi.staticfiles import StaticFiles

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "ml"))
sys.path.insert(0, os.path.dirname(__file__))

import data as D  # noqa: E402
import llm_client  # noqa: E402
import recommend_service as RS  # noqa: E402

BASE = os.path.join(os.path.dirname(__file__), "..")
DATA = D.load_all(os.path.join(BASE, "data"))
N_U, N_I = len(DATA["users"]), len(DATA["items"])
R = D.build_matrix(DATA["inter"], N_U, N_I)

app = FastAPI(title="Campus Rec & Moderation")
app.mount("/static", StaticFiles(directory=os.path.join(BASE, "app", "static")), name="static")
ENGINE = {"rec": None, "llm": llm_client.LLMClient(), "cache": {}, "audit": [],
          "service": None, "content_version": 0, "dynamic_items": []}
_SERVER_LOG_LOCK = threading.Lock()


def _env_on(name):
    """REC_CACHE_ENABLED / REC_BATCH_ENABLED: 默认开，'0' 关。"""
    return os.environ.get(name, "1").strip().lower() not in ("0", "false", "no", "off", "")


def _sync_service_mirrors(svc):
    ENGINE["rec"] = svc.rec
    ENGINE["content_version"] = svc.content_version
    ENGINE["dynamic_items"] = svc.dynamic_items
    ENGINE["cache"] = svc.cache


def _service():
    if ENGINE.get("service") is None:
        _warm()
    return ENGINE["service"]


def _write_server_log(entry):
    """PERF_SERVER_LOG 设置时按 X-Request-Id 追加一行 JSONL（bench_recommend 用）。"""
    path = os.environ.get("PERF_SERVER_LOG")
    if not path:
        return
    try:
        d = os.path.dirname(os.path.abspath(path))
        if d:
            os.makedirs(d, exist_ok=True)
        with _SERVER_LOG_LOCK:
            with open(path, "a", encoding="utf-8") as f:
                f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    except Exception:
        pass


def _ms(v):
    try:
        return "%.3f" % float(v)
    except Exception:
        return "0.000"


@app.on_event("startup")
def _warm():
    if ENGINE.get("service") is not None:
        return
    t0 = time.time()
    svc = RS.RecommendService(
        DATA["items"], R, topk=30,
        llm_explain=ENGINE["llm"].explain,
        cache_enabled=_env_on("REC_CACHE_ENABLED"),
        batch_enabled=_env_on("REC_BATCH_ENABLED"),
    )
    ENGINE["service"] = svc
    _sync_service_mirrors(svc)
    ENGINE["warm_sec"] = round(time.time() - t0, 2)


@app.get("/", response_class=HTMLResponse)
def index():
    with open(os.path.join(BASE, "app", "static", "index.html"), encoding="utf-8") as f:
        return f.read()


@app.post("/api/login")
def login(body: dict):
    uid = body.get("user_id", "")
    if uid not in {u["user_id"] for u in DATA["users"]}:
        raise HTTPException(404, "user not found")
    return {"user_id": uid, "name": f"用户{uid[1:]}"}


@app.post("/api/publish")
def publish(body: dict):
    """发布内容: 先过审核, 通过后才进入推荐池（仅 status==ok 且 label==normal）。"""
    text = (body.get("text") or "").strip()
    if len(text) < 4:
        raise HTTPException(400, "text too short")
    res = ENGINE["llm"].moderate(text)
    ENGINE["audit"].append({"text": text, **res})
    published = (res.get("status") == "ok" and res.get("label") == "normal")
    if published:
        svc = _service()
        svc.add_item(text)
        _sync_service_mirrors(svc)
    return {"audit": res, "published": published}


def _timing_from_dict(timing):
    """服务 timing 字典 -> 统一 ms 字段。"""
    timing = timing or {}
    return {
        "stage_cache_ms": float(timing.get("cache_ms") or 0.0),
        "stage_score_ms": float(timing.get("score_ms") or 0.0),
        "stage_rank_ms": float(timing.get("rank_ms") or 0.0),
        "stage_reason_ms": float(timing.get("reason_ms") or 0.0),
        "explain_calls": int(timing.get("explain_calls") or 0),
    }


@app.get("/api/recommend")
def recommend(user_id: str, k: int = 10, request: Request = None):
    """给指定用户返回 Top-K 推荐（reason_basis 可核验，content_version 随内容版本）。"""
    t0 = time.perf_counter_ns()
    if user_id not in {u["user_id"] for u in DATA["users"]}:
        raise HTTPException(404, "user not found")
    # N06-8：k 为负由核心抛 ValueError；路由层转 400，避免 500。
    if k < 0:
        raise HTTPException(400, "k must be >= 0")
    svc = _service()
    timing = {}
    cache_enabled = _env_on("REC_CACHE_ENABLED")
    pre_key = f"{svc.content_version}:{user_id}:{k}"
    pre_cached = bool(cache_enabled and pre_key in getattr(svc, "cache", {}))
    try:
        out = svc.recommend(user_id, k, timing=timing)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    tm = _timing_from_dict(timing)
    cache_hit = bool(timing.get("cache_hit")) if "cache_hit" in timing else pre_cached
    if (not cache_hit and cache_enabled and tm["explain_calls"] == 0
            and tm["stage_score_ms"] == 0.0 and tm["stage_reason_ms"] == 0.0 and len(out) > 0):
        cache_hit = True
    t1 = time.perf_counter_ns()
    body_bytes = json.dumps(out, ensure_ascii=False).encode("utf-8")
    t2 = time.perf_counter_ns()
    stage_serialize_ms = (t2 - t1) / 1_000_000.0
    server_total_ms = (t2 - t0) / 1_000_000.0
    stage_other_ms = (server_total_ms - tm["stage_cache_ms"] - tm["stage_score_ms"]
                      - tm["stage_rank_ms"] - tm["stage_reason_ms"] - stage_serialize_ms)
    rid = request.headers.get("x-request-id") if request is not None else None
    headers = {
        "X-Server-Total-Ms": _ms(server_total_ms),
        "X-Stage-Cache-Ms": _ms(tm["stage_cache_ms"]),
        "X-Stage-Score-Ms": _ms(tm["stage_score_ms"]),
        "X-Stage-Rank-Ms": _ms(tm["stage_rank_ms"]),
        "X-Stage-Reason-Ms": _ms(tm["stage_reason_ms"]),
        "X-Stage-Serialize-Ms": _ms(stage_serialize_ms),
        "X-Cache-Hit": "1" if cache_hit else "0",
        "X-Explain-Calls": str(tm["explain_calls"]),
        "X-Content-Version": str(svc.content_version),
    }
    _write_server_log({
        "request_id": rid, "server_total_ms": round(server_total_ms, 3),
        "stage_cache_ms": round(tm["stage_cache_ms"], 3),
        "stage_score_ms": round(tm["stage_score_ms"], 3),
        "stage_rank_ms": round(tm["stage_rank_ms"], 3),
        "stage_reason_ms": round(tm["stage_reason_ms"], 3),
        "stage_serialize_ms": round(stage_serialize_ms, 3),
        "stage_other_ms": round(stage_other_ms, 3),
        "cache_hit": cache_hit, "explain_calls": tm["explain_calls"],
        "content_version": svc.content_version,
    })
    return Response(content=body_bytes, media_type="application/json", headers=headers)


_KNOWN_USERS = {u["user_id"] for u in DATA["users"]}


def _validate_batch_requests(reqs):
    """N06-9：逐项校验 batch 请求，任何不合法都转 400（而非 KeyError/ValueError 500）。

    规则（与 docs/api.md §3.5 的字段一致）：
      - 每个元素必须是 dict；
      - `request_id` 必须是 str 且非空（缺省或 null 一律 400，不再静默返回 null）；
      - `user_id` 必须是 str 且为已知用户（未知用户 400，与单条路由的 404 区分：batch 里
        一条坏数据会让整批失败，故用 400 表示「请求体不合法」）；
      - `k` 若给出必须是 int（非 bool）且 >= 0；缺省允许（核心默认 DEFAULT_K）。
    """
    for idx, q in enumerate(reqs):
        if not isinstance(q, dict):
            raise HTTPException(400, "requests[%d] must be an object" % idx)
        rid = q.get("request_id")
        if not isinstance(rid, str) or not rid.strip():
            raise HTTPException(400, "requests[%d].request_id must be a non-empty string" % idx)
        uid = q.get("user_id")
        if not isinstance(uid, str) or not uid.strip():
            raise HTTPException(400, "requests[%d].user_id must be a non-empty string" % idx)
        if uid not in _KNOWN_USERS:
            raise HTTPException(400, "requests[%d].user_id not found: %r" % (idx, uid))
        if "k" in q and q["k"] is not None:
            k = q["k"]
            if isinstance(k, bool) or not isinstance(k, int):
                raise HTTPException(400, "requests[%d].k must be an integer" % idx)
            if k < 0:
                raise HTTPException(400, "requests[%d].k must be >= 0" % idx)


@app.post("/api/recommend/batch")
def recommend_batch(body: dict, request: Request = None):
    """Day4 additive: {"requests":[{request_id,user_id,k},...]} -> {content_version,results}."""
    t0 = time.perf_counter_ns()
    reqs = body.get("requests")
    if not isinstance(reqs, list):
        raise HTTPException(400, "requests must be a list")
    _validate_batch_requests(reqs)
    svc = _service()
    try:
        out = svc.recommend_batch(reqs)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    t1 = time.perf_counter_ns()
    body_bytes = json.dumps(out, ensure_ascii=False).encode("utf-8")
    t2 = time.perf_counter_ns()
    headers = {
        "X-Server-Total-Ms": _ms((t2 - t0) / 1_000_000.0),
        "X-Stage-Serialize-Ms": _ms((t2 - t1) / 1_000_000.0),
        "X-Content-Version": str(out.get("content_version", svc.content_version)),
    }
    rid = request.headers.get("x-request-id") if request is not None else None
    _write_server_log({"request_id": rid, "server_total_ms": round((t2 - t0) / 1_000_000.0, 3),
                       "stage_serialize_ms": round((t2 - t1) / 1_000_000.0, 3),
                       "content_version": out.get("content_version")})
    return Response(content=body_bytes, media_type="application/json", headers=headers)


@app.get("/api/audit")
def audit(limit: int = 20):
    return ENGINE["audit"][-limit:]


@app.get("/api/stats")
def stats():
    svc = ENGINE.get("service")
    return {"users": N_U, "items": len(svc.items) if svc is not None else N_I,
            "interactions": len(DATA["inter"]),
            "llm_backend": ENGINE["llm"].backend, "llm_model": ENGINE["llm"].model,
<<<<<<< HEAD
            # C04：页面据此把 mock 标成「离线规则后端」，不冒充在线大模型。
            "llm_is_mock": bool(getattr(ENGINE["llm"], "is_mock",
                                        ENGINE["llm"].backend == "mock")),
=======
            "llm_is_mock": ENGINE["llm"].is_mock,
>>>>>>> 7538889 (完善实验)
            "warm_sec": ENGINE.get("warm_sec"), "cache_size": len(ENGINE["cache"]),
            "content_version": (svc.content_version if svc is not None
                                else ENGINE.get("content_version", 0))}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8000)
