"""Day 6 / C01-C04 HTTP 级实测（真实 uvicorn + urllib，LLM_BACKEND=mock，不联网）。

在独立的仓库副本根目录运行，使用临时数据库和一次性账号。
    python reports/day-06/http_smoke.py
输出：stdout JSON，并归档 reports/day-06/c01-c04-http.final.json，进程退出码 0/1。
"""
import json
import os
import secrets
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
B = ROOT  # 单一仓库复现，不再依赖 ai_last_work-A/B 目录
PY = sys.executable
if not os.path.exists(PY):
    PY = sys.executable
PORT = 8021
BASE = "http://127.0.0.1:%d" % PORT
OUT = os.path.join(HERE, "c01-c04-http.final.json")


def _emit(payload):
    with open(OUT, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=2)
    print(json.dumps(payload, ensure_ascii=False, indent=2))


def _free(port):
    s = socket.socket()
    try:
        s.bind(("127.0.0.1", port))
        return True
    except OSError:
        return False
    finally:
        s.close()


def _get(path, token=None):
    req = urllib.request.Request(BASE + path)
    if token:
        req.add_header("Authorization", "Bearer " + token)
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.status, json.loads(r.read().decode("utf-8"))


def _raw(path):
    with urllib.request.urlopen(BASE + path, timeout=30) as r:
        return r.status, dict(r.headers), r.read().decode("utf-8")


def _post(path, payload, token=None):
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(BASE + path, data=data,
                                 headers={"Content-Type": "application/json"})
    if token:
        req.add_header("Authorization", "Bearer " + token)
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.status, json.loads(r.read().decode("utf-8"))


def main():
    out = {"base_url": BASE, "llm_backend": "mock", "port": PORT,
           "git_commit": subprocess.check_output(["git", "-C", B, "rev-parse", "HEAD"], text=True).strip(),
           "python": sys.version.split()[0]}
    if not _free(PORT):
        out["status"] = "blocked"
        out["reason"] = "port %d already in use" % PORT
        _emit(out)
        return 1
    env = dict(os.environ)
    env.update({"APP_DB_PATH": ":memory:", "APP_AUTH_MODE": "strict", "PERF_SERVER_LOG": "",
                "APP_ADMIN_PASSWORD": secrets.token_urlsafe(24),
                "LLM_BACKEND": "mock", "PYTHONIOENCODING": "utf-8",
                "REC_CACHE_ENABLED": "1", "REC_BATCH_ENABLED": "1"})
    code = ("import uvicorn, app.main as M; "
            "uvicorn.run(M.app, host='127.0.0.1', port=%d, log_level='error')" % PORT)
    proc = subprocess.Popen([PY, "-c", code], cwd=B, env=env,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    try:
        ready = False
        for _ in range(120):
            if proc.poll() is not None:
                break
            try:
                _get("/api/stats")
                ready = True
                break
            except Exception:
                time.sleep(0.25)
        out["server_ready"] = ready
        if not ready:
            tail = b""
            try:
                if proc.poll() is not None and proc.stdout:
                    tail = proc.stdout.read(2000) or b""
            except Exception:
                pass
            out["status"] = "failed"
            out["server_output"] = tail.decode("utf-8", "replace")[-1500:]
            _emit(out)
            return 1

        # ---- C04-a: 页面与 stats 不把 mock 冒充成在线模型 ----
        st, hdr, page = _raw("/")
        # HTML 引用入口模块，服务状态和高亮逻辑由 JS 模块提供。
        _, _, ui = _raw("/static/community.js")
        _, _, records = _raw("/static/records.js")
        if "/static/community.js" not in page or "./records.js" not in ui:
            raise RuntimeError("页面未接入审核展示模块")
        out["c04_page"] = {
            "status": st,
            "content_type": hdr.get("Content-Type") or hdr.get("content-type"),
            "has_llm_is_mock": "llm_is_mock" in ui,
            "has_offline_label": "离线规则" in ui,
            "has_audit_full_text": "auditFullText" in records,
            "has_span_warning": "evidence_span 越界" in records,
            "has_old_26_char_slice": "x.text.slice(0,26)" in (page + ui + records),
        }
        _, stats = _get("/api/stats")
        out["c04_stats"] = {k: stats.get(k) for k in
                            ("llm_backend", "llm_model", "llm_is_mock", "items", "content_version")}

        # 用学生会话投稿并读取本人的记录，跨账号抽查推荐时才使用管理员。
        _, user = _post("/api/register", {"user_id": "u0025", "password": secrets.token_urlsafe(24)})
        _, admin = _post("/api/login", {"user_id": "admin", "password": env["APP_ADMIN_PASSWORD"]})
        student_token = user["token"]
        admin_token = admin["token"]

        # ---- C04-b: 长文本证据位置可人工核对 ----
        long_text = "同学你好，这里是校园互助群：我把同学的手机号发你了，有事直接联系他本人。"
        _, pub = _post("/api/publish", {"text": long_text}, student_token)
        aud = pub["audit"]
        sp = aud.get("evidence_span")
        out["c04_long_text"] = {
            "text": long_text,
            "text_len": len(long_text),
            "label": aud.get("label"),
            "status": aud.get("status"),
            "evidence": aud.get("evidence"),
            "evidence_span": sp,
            "slice_matches_evidence": bool(sp) and long_text[sp[0]:sp[1]] == aud.get("evidence"),
            "span_in_range": bool(sp) and 0 <= sp[0] < sp[1] <= len(long_text),
        }
        _, logs = _get("/api/audit?limit=5", student_token)
        out["c04_audit_api"] = {
            "entries": len(logs),
            "last_text_full": logs[-1]["text"] if logs else None,
            "last_text_not_truncated": (logs[-1]["text"] == long_text) if logs else False,
            "last_span": logs[-1].get("evidence_span") if logs else None,
        }

        # C02 需要基础内容池。先取对照，再发布 11 篇，否则新帖会占用两个位置。
        _, r66 = _get("/api/recommend?user_id=u0066&k=25", admin_token)
        last = r66[-1]
        _, r320 = _get("/api/recommend?user_id=u0320&k=2", admin_token)
        out["c02_http"] = {
            "content_version": last["content_version"],
            "u0066_items": len(r66),
            "u0066_last_item": last["item_id"],
            "u0066_last_score": last["score"],
            "u0066_last_reason": last["reason"],
            "u0066_misreports_no_history": "没有历史互动记录" in last["reason"],
            "u0320_reason": r320[0]["reason"],
            "u0320_source_item_id": r320[0]["reason_basis"][0]["source_item_id"],
        }

        # ---- C01: 连续 11 条投稿后最新内容仍进前十 ----
        published = []
        for n in range(1, 12):
            _, r = _post("/api/publish", {"text": "今晚八点篮球场约球第%02d场，欢迎一起来" % n}, student_token)
            published.append(bool(r.get("published")))
        _, rec = _get("/api/recommend?user_id=u0025&k=10", student_token)
        ids = [x["item_id"] for x in rec]
        latest = "i0%03d" % (60 + 11)
        dyn = [i for i in ids if int(i[1:]) > 60]
        out["c01_http"] = {
            "all_published": all(published),
            "published_count": sum(published),
            "top10_ids": ids,
            "top10_scores": [x["score"] for x in rec],
            "latest_item_id": latest,
            "latest_in_top10": latest in ids,
            "dynamic_slots": len(dyn),
            "personalized_slots": len(ids) - len(dyn),
            "content_version": rec[0]["content_version"] if rec else None,
            "first_reason": rec[0]["reason"] if rec else None,
            "first_basis_type": (rec[0]["reason_basis"][0]["type"]
                                 if rec and rec[0]["reason_basis"] else None),
        }
        batch = [{"user_id": uid, "request_id": uid, "k": 10}
                 for uid in ("u0025", "u0033", "u0320")]
        _, reply = _post("/api/recommend/batch", {"requests": batch}, admin_token)
        out["c01_batch"] = []
        for result in reply["results"]:
            uid = result["user_id"]
            _, single = _get("/api/recommend?user_id=%s&k=10" % uid, admin_token)
            items = result["items"]
            out["c01_batch"].append({
                "user_id": uid, "request_id": result["request_id"],
                "same_as_single": items == single,
                "latest_in_top10": latest in [x["item_id"] for x in items],
                "dynamic_slots": sum(int(x["item_id"][1:]) > 60 for x in items),
            })

        # ---- C03: 推荐仍 200 且依据完整（mock 下 explain 恒等） ----
        _, r2 = _get("/api/recommend?user_id=u0025&k=5", student_token)
        out["c03_http"] = {
            "status": 200,
            "items": len(r2),
            "all_have_reason": all(bool(x["reason"].strip()) for x in r2),
            "all_have_basis": all(bool(x["reason_basis"]) for x in r2),
            "single_period": all(x["reason"].count("。") == 1 for x in r2),
        }
        # 故障路径：k<0 -> 400（不是 500）
        try:
            _get("/api/recommend?user_id=u0025&k=-1", student_token)
            out["c03_http"]["negative_k_status"] = 200
        except urllib.error.HTTPError as e:
            out["c03_http"]["negative_k_status"] = e.code
            out["c03_http"]["negative_k_detail"] = e.read().decode("utf-8")[:200]

        checks = {
            "latest_and_one_version": all(published) and ids[0] == latest and len(dyn) == 2
                                      and reply["content_version"] == rec[0]["content_version"] == 11,
            "batch_order_and_values": (
                [r["request_id"] for r in batch] == [r["request_id"] for r in out["c01_batch"]]
                and all(r["request_id"] == r["user_id"] and r["same_as_single"]
                        and r["latest_in_top10"] and r["dynamic_slots"] <= 2 for r in out["c01_batch"])
            ),
            "history_and_zero": (last["content_version"] == 0 and last["score"] == 0
                                 and "没有历史互动记录" not in last["reason"]
                                 and "没有历史互动记录" in r320[0]["reason"]),
            "explanations": bool(r2) and all(out["c03_http"][k] for k in ("all_have_basis", "all_have_reason")),
            "bad_k": out["c03_http"]["negative_k_status"] == 400,
            "evidence": (not pub["published"] and aud["label"] == "privacy" and aud["status"] == "ok"
                         and out["c04_long_text"]["slice_matches_evidence"]
                         and out["c04_long_text"]["span_in_range"]
                         and out["c04_audit_api"]["last_text_not_truncated"]
                         and out["c04_audit_api"]["last_span"] == sp),
            "offline_disclosure": stats["llm_is_mock"] and out["c04_page"]["has_offline_label"],
        }
        out["checks"] = checks
        out["status"] = "ok" if all(checks.values()) else "failed"
        _emit(out)
        return 0 if out["status"] == "ok" else 1
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except Exception:
            proc.kill()


if __name__ == "__main__":
    sys.exit(main())
