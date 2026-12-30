"""校园社群应用。单进程启动 python app/main.py，浏览 http://127.0.0.1:8000。"""
import csv
import json
import os
import sys
import threading
import time
from contextlib import asynccontextmanager
from typing import Literal, Optional

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(BASE, "ml"))
sys.path.insert(0, BASE)

import data as D  # noqa: E402
import llm_client  # noqa: E402
import recommend_service as RS  # noqa: E402
from app.auth import (Sessions, admin_password, current_user, require_admin, require_student,
                      recommendation_user)  # noqa: E402
from app.store import Store  # noqa: E402
from app.photos import decode_photo  # noqa: E402

DATA = D.load_all(os.path.join(BASE, "data"))
N_U, N_I = len(DATA["users"]), len(DATA["items"])
R = D.build_matrix(DATA["inter"], N_U, N_I)
ENGINE = {"rec": None, "llm": llm_client.LLMClient(), "cache": {}, "store": None,
          "service": None, "content_version": 0, "dynamic_items": [], "metadata": {}}
_SERVER_LOG_LOCK = threading.Lock()
_STATE_LOCK = threading.RLock()


ReviewSource = Literal["all", "preset", "submission"]


def _preset_reviews():
    """按推荐流同一份展示文案复核，不把相对时间当作真实投稿时间。"""
    try:
        with open(os.path.join(BASE, "app", "static", "posts.json"), encoding="utf-8") as f:
            posts = json.load(f)
    except (OSError, ValueError):
        posts = {}  # 与推荐流保持一致，缺少扩展文案时使用 CSV 标题。

    # 无论新投稿配置什么后端，预置复核都不向外部模型发送内容。
    reviewer = llm_client.LLMClient(backend="mock")
    for item in DATA["items"]:
        key = item["item_id"]
        post = posts.get(key, {})
        title, body = post.get("title") or item["title"], post.get("body") or ""
        text = title + ("\n" + body if body else "")
        result = reviewer.moderate(text)
        yield {
            "id": -int(key[1:]), "item_id": key, "author_id": item["owner_id"],
            "category": item["category"], "title": title, "body": body, "text": text,
            "span": json.dumps(result["evidence_span"]), **result,
        }


@asynccontextmanager
async def lifespan(app):
    mode = os.getenv("APP_AUTH_MODE", "strict")
    if mode not in ("strict", "compat"):
        raise RuntimeError("APP_AUTH_MODE 应为 strict 或 compat")
    app.state.benchmark = mode == "compat"
    if app.state.benchmark and ENGINE["llm"].backend != "mock":
        raise RuntimeError("兼容压测仅支持 mock 后端")
    path = (":memory:" if app.state.benchmark else
            os.getenv("APP_DB_PATH") or os.path.join(BASE, "runtime", "app_state.db"))
    store = Store(path)
    try:
        if not app.state.benchmark:
            store.load_presets(_preset_reviews())
        app.state.sessions = Sessions(store, DATA["users"], admin_password(path))
        ENGINE.update(service=None, store=store)
        _warm()
        yield
    finally:
        app.state.sessions = None
        ENGINE.update(service=None, store=None, metadata={}, dynamic_items=[], cache={})
        store.close()


app = FastAPI(title="Campus Rec & Moderation", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=os.path.join(BASE, "app", "static")), name="static")


@app.middleware("http")
async def private_api(request: Request, call_next):
    # 5 MB 图片经 Base64 编码后约 6.7 MB，先拦住明显超限的 JSON 请求。
    if request.url.path == "/api/publish" and int(request.headers.get("content-length", "0")) > 7 * 1024 * 1024:
        return JSONResponse({"detail": "投稿过大，图片最大 5 MB。"}, status_code=413)
    response = await call_next(request)
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    elif request.url.path == "/" or request.url.path.startswith("/static/"):
        response.headers["Cache-Control"] = "no-cache"
    return response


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


def _remember_post(svc, row):
    item = svc.add_item(row["title"] or row["text"])
    # 删除后矩阵列号会压缩，面向用户的帖子编号仍来自原始审核记录。
    item["item_id"] = row["item_id"]
    ENGINE["metadata"][item["item_id"]] = {
        "owner_id": row["author_id"], "created_at": row["created_at"],
        "body": row["body"], "image_id": row["image_id"],
    }


def _warm():
    with _STATE_LOCK:
        if ENGINE.get("service") is not None:
            return
        t0 = time.time()
        store = ENGINE["store"]
        removed = store.removed_ids() if store is not None else set()
        # 同步剔除帖子和它的互动列，已删除内容也不能出现在其他帖的推荐依据里。
        active = [i for i, row in enumerate(DATA["items"]) if row["item_id"] not in removed]
        svc = RS.RecommendService(
            [DATA["items"][i] for i in active], R[:, active] if removed else R, topk=30,
            llm_explain=ENGINE["llm"].explain,
            cache_enabled=_env_on("REC_CACHE_ENABLED"),
            batch_enabled=_env_on("REC_BATCH_ENABLED"),
        )
        ENGINE["metadata"] = {}
        history = store.published() if store is not None else []
        for number, row in enumerate(history, start=N_I + 1):
            if row["item_id"] != "i%04d" % number:
                raise RuntimeError("动态内容编号与存档不匹配，请检查原始数据版本。")
            if row["item_id"] not in removed:
                _remember_post(svc, row)
        ENGINE["next_item"] = N_I + len(history) + 1
        svc.content_version = len(history) + len(removed)
        ENGINE["service"] = svc
        _sync_service_mirrors(svc)
        ENGINE["warm_sec"] = round(time.time() - t0, 2)


@app.get("/", response_class=HTMLResponse)
def index():
    with open(os.path.join(BASE, "app", "static", "index.html"), encoding="utf-8") as f:
        return f.read()


@app.post("/api/register")
def register(body: dict, request: Request):
    return request.app.state.sessions.login(body, register=True)


@app.post("/api/login")
def login(body: dict, request: Request):
    return request.app.state.sessions.login(body)


@app.get("/api/me")
def me(user=Depends(current_user)):
    return user


@app.post("/api/logout")
def logout(request: Request):
    request.app.state.sessions.resolve(request, revoke=True)
    return {"logged_out": True}


@app.post("/api/publish")
def publish_http(body: dict, user=Depends(require_student)):
    return publish(body, user["user_id"])


@app.delete("/api/posts/{item_id}")
def delete_post(item_id: str, request: Request, user=Depends(current_user)):
    if request.app.state.benchmark:
        raise HTTPException(403, "压测实例不允许删帖。")
    with _STATE_LOCK:
        svc = _service()
        item = next((r for r in svc.items if r["item_id"] == item_id), None)
        if item is None:
            raise HTTPException(404, "帖子已删除或不存在。")
        owner = ENGINE["metadata"].get(item_id, item)["owner_id"]
        if user["role"] != "admin" and user["user_id"] != owner:
            raise HTTPException(403, "只能删除自己的帖子。")
        ENGINE["store"].remove_post(item_id, user["user_id"])
        ENGINE["service"] = None
        _warm()
        return {"item_id": item_id, "deleted": True, "content_version": ENGINE["content_version"]}


@app.get("/api/attachments/{record_id}")
def attachment(record_id: int, thumbnail: bool = False, user=Depends(current_user)):
    photo = ENGINE["store"].photo(record_id, user, thumbnail)
    if photo is None:
        raise HTTPException(404, "找不到这张图片。")
    return Response(photo, media_type="image/jpeg", headers={"X-Content-Type-Options": "nosniff"})


@app.get("/api/community")
def community(user=Depends(require_student)):
    """检索仅使用已公开内容。目录与收藏不参与排序或模型训练。"""
    with _STATE_LOCK:
        items = [{k: row[k] for k in ("item_id", "title", "category", "owner_id")}
                 for row in reversed(_service().items)]
        return {"items": _with_authors(items),
                "bookmarks": ENGINE["store"].bookmarks(user["user_id"])}


@app.post("/api/bookmarks")
def bookmark(body: dict, user=Depends(require_student)):
    item_id, saved = body.get("item_id"), body.get("saved")
    if not isinstance(item_id, str) or not isinstance(saved, bool):
        raise HTTPException(400, "请提供帖子编号和收藏状态。")
    with _STATE_LOCK:
        if not any(item["item_id"] == item_id for item in _service().items):
            raise HTTPException(404, "找不到这条帖子。")
        ENGINE["store"].set_bookmark(user["user_id"], item_id, saved)
        return {"bookmarks": ENGINE["store"].bookmarks(user["user_id"])}


def publish(body, author_id):
    title = body.get("title", "")
    content = body.get("text")
    if (not isinstance(title, str) or len(title.strip()) > 60
            or any(ch in title for ch in ("\n", "\r", "\0"))):
        raise HTTPException(400, "标题须为单行，最多 60 个字符。")
    if not isinstance(content, str) or not 4 <= len(content.strip()) <= 1000 or "\0" in content:
        raise HTTPException(400, "请填写 4 至 1000 个字符的正文。")
    title = title.strip() or None
    # 审核与证据高亮都使用这份原文，标题不能绕开审核。
    text = (title + "\n" if title else "") + content.strip()
    photo = decode_photo(body.get("image"))
    # 等待网络审核时不占用推荐状态锁。只有 ok + normal 才能进入推荐池。
    res = ENGINE["llm"].moderate(text)
    published = res["status"] == "ok" and res["label"] == "normal"
    with _STATE_LOCK:
        svc = _service()
        item_id = "i%04d" % ENGINE["next_item"] if published else None
        record = ENGINE["store"].record(author_id, text, res, item_id, title=title, photo=photo)
        if published:
            # 先持久化。内存更新异常时从已提交的记录重建，避免下一次分配重复编号。
            try:
                _remember_post(svc, {**record, "text": text})
                ENGINE["next_item"] += 1
                _sync_service_mirrors(svc)
            except Exception:
                ENGINE["service"] = None
                _warm()
    return {"audit": res, "published": published, **record}


def _with_authors(items):
    # 只扩展动态投稿，不修改推荐组件内部缓存，也不改变基线 60 条内容的响应。
    metadata = ENGINE["metadata"]
    return [{**item, **metadata[item["item_id"]]} if item["item_id"] in metadata else item
            for item in items]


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
def recommend_http(request: Request, user_id: Optional[str] = None, k: int = 10,
                   user=Depends(recommendation_user)):
    if user["role"] == "student":
        if user_id is not None and user_id != user["user_id"]:
            raise HTTPException(403, "学生只能查看本人的推荐。")
        user_id = user["user_id"]
    if not user_id:
        raise HTTPException(400, "请指定要查看的学生编号。")
    with _STATE_LOCK:
        return recommend(user_id, k, request)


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
        out = _with_authors(svc.recommend(user_id, k, timing=timing))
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
        if "k" in q:
            k = q["k"]
            if isinstance(k, bool) or not isinstance(k, int):
                raise HTTPException(400, "requests[%d].k must be an integer" % idx)
            if k < 0:
                raise HTTPException(400, "requests[%d].k must be >= 0" % idx)


@app.post("/api/recommend/batch")
def batch_http(body: dict, request: Request, user=Depends(recommendation_user)):
    if user["role"] not in ("admin", "benchmark"):
        raise HTTPException(403, "仅管理员可以批量查询推荐。")
    with _STATE_LOCK:
        return recommend_batch(body, request)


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
        for result in out["results"]:
            result["items"] = _with_authors(result["items"])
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
def audit(limit: int = Query(20, ge=1, le=100), before: Optional[int] = None,
          source: ReviewSource = "submission", item_id: Optional[str] = None,
          author_id: Optional[str] = None, label: Optional[str] = None,
          status: Optional[str] = None, published: Optional[bool] = None,
          user=Depends(current_user)):
    if before == 0 or (source == "submission" and before is not None and before < 0):
        raise HTTPException(422, "审核记录游标无效。")
    if user["role"] == "student":
        if author_id is not None and author_id != user["user_id"]:
            raise HTTPException(403, "学生只能查看自己的发布记录。")
        author_id = user["user_id"]
    return ENGINE["store"].history(author=author_id, label=label, status=status,
                                   published=published, before=before, limit=limit,
                                   source=source, item_id=item_id)


def _blind_index(filename):
    # 固定读取一致性报告采用的两份标注，按 text_id 匹配，不依赖行序。
    path = os.path.join(BASE, "reports", "label_agreement", filename)
    try:
        with open(path, encoding="utf-8-sig", newline="") as f:
            return {r["text_id"]: r for r in csv.DictReader(f)}
    except (OSError, KeyError, ValueError):
        return {}


@app.get("/api/admin/corpus")
def audit_corpus(user=Depends(require_admin)):
    """D2 群消息实验。与公开帖子分开，不分配作者、不写入审核记录。"""
    samples = _blind_index("blind_input.csv")
    a, b = (_blind_index(f"blind_template_{key}.csv") for key in ("A", "B"))
    reviewer = llm_client.LLMClient(backend="mock")
    rows = []
    for row in DATA["texts"]:
        key = row["text_id"]
        sampled = samples.get(key, {}).get("text") == row["text"]
        result = reviewer.moderate(row["text"])
        rows.append({
            "text_id": key, "text": row["text"], "label": row["label"],
            "label_source": row["label_source"], "sampled": sampled,
            "annotator_a": a.get(key, {}).get("label") if sampled else None,
            "annotator_b": b.get(key, {}).get("label") if sampled else None,
            "prediction": result["label"], "evidence": result["evidence"],
            "evidence_span": result["evidence_span"], "status": result["status"],
        })
    return rows


@app.get("/api/admin/stats")
def admin_stats(user=Depends(require_admin), source: ReviewSource = "submission"):
    return ENGINE["store"].summary(source)


@app.get("/api/me/stats")
def my_stats(user=Depends(require_student), source: ReviewSource = "submission"):
    return ENGINE["store"].counts(author=user["user_id"], source=source)


@app.get("/api/stats")
def public_stats(request: Request):
    with _STATE_LOCK:
        return {**stats(), "benchmark": request.app.state.benchmark}


def stats():
    svc = ENGINE.get("service")
    return {"users": N_U, "items": len(svc.items) if svc is not None else N_I,
            "interactions": len(DATA["inter"]),
            "llm_backend": ENGINE["llm"].backend, "llm_model": ENGINE["llm"].model,
            # C04：页面据此把 mock 标成「离线规则后端」，不冒充在线大模型。
            "llm_is_mock": bool(getattr(ENGINE["llm"], "is_mock",
                                        ENGINE["llm"].backend == "mock")),
            "warm_sec": ENGINE.get("warm_sec"), "cache_size": len(ENGINE["cache"]),
            "content_version": (svc.content_version if svc is not None
                                else ENGINE.get("content_version", 0))}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8000)
