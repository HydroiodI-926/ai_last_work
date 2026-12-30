"""用隔离的 SQLite 和 ASGI HTTP 请求验证登录、权限、恢复和并发。"""
import asyncio
import base64
import json
import os
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from pathlib import Path
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient

from PIL import Image

import app.main as M


def bearer(response):
    assert response.status_code == 200, response.status_code
    return {"Authorization": "Bearer " + response.json()["token"]}


class CampusTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = str(Path(folder.name) / "test.db")
        env = patch.dict(os.environ, APP_DB_PATH=path, APP_ADMIN_PASSWORD="测试管理密码",
                         APP_AUTH_MODE="strict", LLM_BACKEND="mock")
        env.start()
        self.addCleanup(env.stop)
        self.student = {"user_id": "u0025", "password": "campus-25"}
        self.other = {"user_id": "u0033", "password": "campus-33"}
        self.admin = {"user_id": "admin", "password": "测试管理密码"}

    def test_access_and_logout(self):
        with TestClient(M.app) as c:
            for page in ("audit", "admin/stats", "me", "recommend?user_id=u0025"):
                self.assertEqual(c.get("/api/" + page).status_code, 401)
            for page in ("publish", "recommend/batch"):
                self.assertEqual(c.post("/api/" + page, json={}).status_code, 401)
            self.assertEqual(c.post("/api/login", json={"user_id": "u0025"}).status_code, 401)
            self.assertEqual(c.post("/api/login", json={**self.admin,"password":"wrong"}).status_code, 401)
            self.assertEqual(c.post("/api/register", json=self.admin).status_code, 401)
            h = bearer(c.post("/api/register", json={**self.student,"role":"admin"}))
            self.assertEqual(c.post("/api/register", json=self.student).status_code, 409)
            self.assertEqual(c.post("/api/login", json={**self.student,"password":"wrong"}).status_code, 401)
            self.assertEqual(c.get("/api/me", headers=h).json()["role"], "student")
            self.assertEqual(c.get("/api/recommend?user_id=u0033", headers=h).status_code, 403)
            self.assertEqual(c.get("/api/admin/stats", headers=h).status_code, 403)
            self.assertEqual(c.get("/api/audit?author_id=u0033", headers=h).status_code, 403)
            self.assertEqual(c.post("/api/recommend/batch", json={"requests":[]}, headers=h).status_code, 403)
            rec = c.get("/api/recommend", headers=h)
            self.assertEqual(rec.json()[0]["item_id"], "i0007")
            self.assertIn("X-Server-Total-Ms", rec.headers)
            self.assertEqual(c.get("/api/recommend", headers=h).headers["X-Cache-Hit"], "1")
            self.assertEqual(c.post("/api/logout", headers=h).status_code, 200)
            self.assertEqual(c.get("/api/audit", headers=h).status_code, 401)
            h2 = bearer(c.post("/api/login", json=self.student))
            self.assertEqual(c.get("/api/me", headers=h2).status_code, 200)
            with patch("app.auth.SESSION_SECONDS", 0):
                expired = bearer(c.post("/api/login", json=self.student))
            self.assertEqual(c.get("/api/me", headers=expired).status_code, 401)

    def test_author_isolation_stats_and_restart(self):
        with TestClient(M.app) as c:
            a = bearer(c.post("/api/register", json=self.student))
            b = bearer(c.post("/api/register", json=self.other))
            admin = bearer(c.post("/api/login", json=self.admin))
            self.assertEqual(c.post("/api/publish", headers=admin, json={"text":"管理员测试"}).status_code, 403)
            self.assertEqual(c.post("/api/publish", headers=b, json={"text":"短"}).status_code, 400)
            self.assertEqual(c.get("/api/audit?limit=0", headers=b).status_code, 422)
            blocked = "📚" + "长消息" * 15 + "代写作业"
            r = c.post("/api/publish", headers=a, json={"text":blocked,"author_id":"u0033"}).json()
            self.assertEqual(r["author_id"], "u0025")
            self.assertFalse(r["published"])
            self.assertEqual(c.get("/api/audit", headers=b).json(), [])
            c.post("/api/publish", headers=b, json={"text":"今晚一起上自习吧"})
            fail = M.llm_client.LLMClient(backend="local")
            with patch.dict(M.ENGINE, llm=fail), patch.object(M.llm_client, "_post_json", side_effect=OSError("offline")):
                r = c.post("/api/publish", headers=a, json={"text":"临时审核异常"}).json()
                self.assertEqual(r["audit"]["status"], "degraded")
                self.assertFalse(r["published"])
            c.post("/api/publish", headers=a, json={"text":"周五晚一起去操场"})
            self.assertEqual(len(c.get("/api/audit", headers=b).json()), 1)
            self.assertEqual(len(c.get("/api/audit", headers=a).json()), 3)
            student_counts = c.get("/api/me/stats?user_id=u0033", headers=a).json()
            self.assertEqual([student_counts[k] for k in ("total","published","blocked","degraded")], [3,1,1,1])
            self.assertEqual(c.get("/api/me/stats", headers=b).json()["total"], 1)
            self.assertEqual(c.get("/api/me/stats").status_code, 401)
            self.assertEqual(c.get("/api/me/stats", headers=admin).status_code, 403)
            all_rows = c.get("/api/audit", headers=admin).json()
            self.assertEqual(len(all_rows), 4)
            self.assertEqual(all_rows[0]["text"], blocked)
            self.assertEqual(blocked[slice(*all_rows[0]["evidence_span"])], "代写")
            page = c.get("/api/audit?before=4&limit=2", headers=admin).json()
            self.assertEqual([v["id"] for v in page], [2,3])
            filtered = c.get("/api/audit?author_id=u0025&status=ok&published=false&label=ad", headers=admin)
            self.assertEqual(filtered.json(), all_rows[:1])
            self.assertEqual(c.get("/api/audit?user_id=u0025", headers=b).json(), all_rows[1:2])
        with TestClient(M.app) as c:
            self.assertEqual(c.get("/api/me", headers=admin).status_code, 401)
            admin = bearer(c.post("/api/login", json=self.admin))
            a = bearer(c.post("/api/login", json=self.student))
            self.assertEqual(c.get("/api/audit", headers=admin).json(), all_rows)
            meta = c.get("/api/stats").json()
            self.assertEqual((meta["items"], meta["content_version"]), (62, 2))
            s = c.get("/api/admin/stats", headers=admin).json()
            self.assertEqual([s[k] for k in ("total","published","blocked","degraded","authors")], [4,2,1,1,2])
            self.assertEqual(s["labels"]["ad"], 1)
            self.assertEqual(s["errors"]["transport_error"], 1)
            feed = c.get("/api/recommend", headers=a).json()
            self.assertEqual([r["item_id"] for r in feed[:2]], ["i0062","i0061"])
            self.assertEqual([r["owner_id"] for r in feed[:2]], ["u0025","u0033"])
            batch = c.post("/api/recommend/batch", headers=admin, json={
                "requests":[{"user_id":"u0025","request_id":"a","k":10}]}).json()
            self.assertEqual(batch["results"][0]["items"], feed)

    def test_presets_match_catalog_and_original_author(self):
        catalog = json.loads((Path(M.BASE) / "app/static/posts.json").read_text(encoding="utf-8"))
        originals = {r["item_id"]: r for r in M.DATA["items"]}
        with patch.object(M.llm_client, "_post_json", side_effect=AssertionError("external call")) as post, \
                TestClient(M.app) as c:
            admin = bearer(c.post("/api/login", json=self.admin))
            owner = bearer(c.post("/api/register", json=self.other))
            other = bearer(c.post("/api/register", json=self.student))
            self.assertEqual(c.get("/api/audit?source=all").status_code, 401)
            self.assertEqual(c.get("/api/audit?source=preset&author_id=u0033", headers=other).status_code, 403)
            self.assertEqual(c.get("/api/audit?source=all", headers=other).json(), [])
            self.assertEqual(c.get("/api/audit?source=all&item_id=i0022", headers=other).json(), [])
            self.assertEqual(c.get("/api/admin/stats?source=all", headers=owner).status_code, 403)
            summary = c.get("/api/admin/stats?source=all", headers=admin).json()
            self.assertEqual([summary[k] for k in ("total","presets","published","authors")], [60,60,60,53])
            self.assertEqual(c.get("/api/me/stats?source=all", headers=owner).json()["total"], 1)
            self.assertEqual(c.get("/api/audit", headers=admin).json(), [])
            self.assertEqual(c.get("/api/audit?source=all&published=false", headers=admin).json(), [])
            rows = c.get("/api/audit?source=preset&limit=100", headers=admin).json()
            self.assertEqual(len(rows), len(originals))
            self.assertEqual({r["item_id"] for r in rows}, set(originals))
            for r in rows:
                key = r["item_id"]
                self.assertEqual(r["author_id"], originals[key]["owner_id"])
                self.assertEqual(r["category"], originals[key]["category"])
                self.assertEqual(r["text"], catalog[key]["title"] + "\n" + catalog[key]["body"])
                self.assertIsNone(r["created_at"])
                self.assertEqual(r["source"], "preset")
                self.assertLess(r["id"], 0)
            personal = c.get("/api/audit?source=all", headers=owner).json()
            self.assertEqual([r["item_id"] for r in personal], ["i0022"])
            self.assertEqual(c.get("/api/audit?source=all&author_id=u0033", headers=admin).json(), personal)
            post.assert_not_called()

    def test_preset_pagination_and_restart_do_not_republish(self):
        def check(c, admin):
            stats = c.get("/api/admin/stats?source=all", headers=admin).json()
            self.assertEqual([stats[k] for k in ("total","presets","published","blocked","authors")],
                             [62,60,61,1,53])
            rows = []
            params = {"source":"all", "limit":20}
            for _ in range(4):
                page = c.get("/api/audit", params=params, headers=admin).json()
                rows.extend(reversed(page))
                params["before"] = page[0]["id"]
            self.assertEqual([r["id"] for r in rows], [2,1] + list(range(-1,-61,-1)))
            self.assertEqual([r["item_id"] for r in rows[:3]], [None,"i0061","i0001"])
            self.assertEqual(c.get("/api/audit?source=all&label=ad&published=false", headers=admin).json(), rows[:1])
            self.assertEqual(len(c.get("/api/audit?source=submission", headers=admin).json()), 2)
            public = c.get("/api/stats").json()
            self.assertEqual((public["items"],public["content_version"]), (61,1))
            self.assertEqual(len(M.ENGINE["store"].published()), 1)

        with TestClient(M.app) as c:
            student = bearer(c.post("/api/register", json=self.other))
            for content in ("今晚在活动中心排练", "寻找代写期末报告"):
                self.assertEqual(c.post("/api/publish", headers=student, json={"text":content}).status_code, 200)
            check(c, bearer(c.post("/api/login", json=self.admin)))
        with TestClient(M.app) as c:
            check(c, bearer(c.post("/api/login", json=self.admin)))

    def test_concurrent_publish_and_feed(self):
        with TestClient(M.app) as c:
            h = bearer(c.post("/api/register", json=self.student))
            def visit(i):
                if i % 3 == 0:
                    return c.get("/api/recommend", headers=h)
                content = "一起去图书馆" if i % 3 == 1 else "专业代写作业"
                return c.post("/api/publish", json={"text":content+str(i)}, headers=h)
            with ThreadPoolExecutor(max_workers=8) as workers:
                results = list(workers.map(visit, range(33)))
            self.assertTrue(all(r.status_code == 200 for r in results))
            rows = c.get("/api/audit?limit=100", headers=h).json()
            self.assertEqual(len(rows), 22)
            posts = [r for r in rows if r["published"]]
            self.assertEqual([r["item_id"] for r in posts], ["i%04d"%i for i in range(61,72)])
            self.assertEqual(c.get("/api/stats").json()["content_version"], 11)
            feed = c.get("/api/recommend", headers=h).json()
            self.assertEqual([r["title"] for r in feed[:2]], [r["text"] for r in posts[-2:][::-1]])
            self.assertEqual(sum("owner_id" in r for r in feed), 2)

    def test_catalog_and_bookmarks_are_isolated_and_persistent(self):
        with TestClient(M.app) as c:
            self.assertEqual(c.get("/api/community").status_code, 401)
            a = bearer(c.post("/api/register", json=self.student))
            b = bearer(c.post("/api/register", json=self.other))
            admin = bearer(c.post("/api/login", json=self.admin))
            self.assertEqual(c.get("/api/community", headers=admin).status_code, 403)
            c.post("/api/publish", headers=a, json={"text":"有人加微信吗"})
            c.post("/api/publish", headers=a, json={"text":"明天去游泳吗"})
            listed = c.get("/api/community", headers=b).json()["items"]
            self.assertEqual(len(listed), 61)
            self.assertEqual(listed[0]["owner_id"], "u0025")
            self.assertNotIn("有人加微信吗", {r["title"] for r in listed})
            data = {"item_id":"i0061", "saved":True, "user_id":"u0033"}
            for _ in range(2):
                r = c.post("/api/bookmarks", headers=a, json=data)
                self.assertEqual(r.json()["bookmarks"], ["i0061"])
            self.assertEqual(c.get("/api/community", headers=b).json()["bookmarks"], [])
            bad = c.post("/api/bookmarks", headers=a, json={**data, "item_id":"i0062"})
            self.assertEqual(bad.status_code, 404)
        with TestClient(M.app) as c:
            a = bearer(c.post("/api/login", json=self.student))
            self.assertEqual(c.get("/api/community", headers=a).json()["bookmarks"], ["i0061"])
            self.assertEqual(c.post("/api/bookmarks", headers=a, json={**data,"saved":False}).json()["bookmarks"], [])

    @staticmethod
    def photo_file():
        source = Path(M.BASE) / "app/static/photos/run.jpg"
        return base64.b64encode(source.read_bytes()).decode("ascii")

    def test_photo_post_restart_and_existing_text_only_records(self):
        title = "🏃 周末慢跑"
        body = "周六下午三点在图书馆门口集合。\n新同学也欢迎。"
        with TestClient(M.app) as c:
            author = bearer(c.post("/api/register", json=self.student))
            other = bearer(c.post("/api/register", json=self.other))
            legacy = c.post("/api/publish", headers=author, json={"text":"之前的纯文字投稿"}).json()
            self.assertEqual(legacy["item_id"], "i0061")
            obj = c.post("/api/publish", headers=author,
                         json={"title":title, "text":body, "image":self.photo_file()}).json()
            self.assertTrue(obj["published"])
            image_id = obj["image_id"]
            url = f"/api/attachments/{image_id}"
            self.assertEqual(c.get(url).status_code, 401)
            pic = c.get(url, headers=other)
            self.assertEqual(pic.status_code, 200)
            self.assertEqual(pic.headers["content-type"], "image/jpeg")
            self.assertEqual(pic.headers["cache-control"], "no-store")
            for small, edge in ((False,1600), (True,480)):
                raw = c.get(url, params={"thumbnail":small}, headers=author)
                with Image.open(BytesIO(raw.content)) as img:
                    self.assertEqual(img.format, "JPEG")
                    self.assertLessEqual(max(img.size), edge)
                    self.assertFalse(img.getexif())
            feed = c.get("/api/recommend", headers=other).json()
            self.assertEqual([i["item_id"] for i in feed[:2]], ["i0062","i0061"])
            self.assertEqual(feed[1]["title"], "之前的纯文字投稿")
            self.assertEqual(feed[0]["reason_basis"][0]["type"], "new_item_fallback")
            self.assertEqual((feed[0]["title"],feed[0]["body"],feed[0]["image_id"]), (title,body,image_id))
            self.assertNotIn("image", feed[0])
        with TestClient(M.app) as c:
            author = bearer(c.post("/api/login", json=self.student))
            self.assertEqual(c.get(url, headers=author).content, pic.content)
            entry = c.get("/api/audit?source=all&item_id=i0062", headers=author).json()[0]
            self.assertEqual(entry["text"], title + "\n" + body)
            self.assertEqual(entry["body"], body)
            item = c.get("/api/community", headers=author).json()["items"][0]
            self.assertEqual((item["title"], item["body"], item["image_id"]), (title,body,image_id))
            self.assertEqual(c.get("/api/stats").json()["content_version"], 2)

    def test_title_and_body_moderated_together_and_blocked_images_private(self):
        with TestClient(M.app) as c:
            author = bearer(c.post("/api/register", json=self.student))
            other = bearer(c.post("/api/register", json=self.other))
            admin = bearer(c.post("/api/login", json=self.admin))
            for title, body in [("📚代写", "今晚来图书馆见面"), ("📚学习活动", "帮我代写期末报告")]:
                r = c.post("/api/publish", headers=author,
                           json={"title":title, "text":body, "image":self.photo_file()}).json()
                text = title + "\n" + body
                self.assertFalse(r["published"])
                self.assertEqual(text[slice(*r["audit"]["evidence_span"])], "代写")
                url = "/api/attachments/" + str(r["image_id"])
                for suffix in ("", "?thumbnail=true"):
                    self.assertEqual(c.get(url+suffix, headers=author).status_code, 200)
                    self.assertEqual(c.get(url+suffix, headers=admin).status_code, 200)
                    self.assertEqual(c.get(url+suffix, headers=other).status_code, 404)
            self.assertEqual(c.get("/api/stats").json()["items"],60)
            self.assertEqual(c.get("/api/audit", headers=other).json(), [])

    def test_publish_size_limit(self):
        url = "/api/publish"
        limit = 7 * 1024 * 1024

        async def chunks():
            yield b" " * limit
            yield b" "
            self.fail("超限后不应继续读取请求")

        async def check_stream(headers):
            # ASGITransport 逐块转交异步生成器，不预先拼接请求正文。
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=M.app),
                                         base_url="http://testserver") as client:
                response = await client.post(url, headers=headers, content=chunks())
                self.assertNotIn("content-length", response.request.headers)
                self.assertEqual(response.status_code, 413)
                self.assertIn("7 MB", response.json()["detail"])
                self.assertEqual(response.headers["cache-control"], "no-store")

        with patch.dict(os.environ, APP_DB_PATH=":memory:"), TestClient(M.app) as c:
            author = bearer(c.post("/api/register", json=self.student))
            for value, expected in [("", 400), ("abc", 400), ("-1", 400), ("+1", 400),
                                    (str(limit + 1), 413), ("9" * 5000, 413)]:
                with self.subTest(length=value[:15]):
                    r = c.post(url, headers={**author, "Content-Length": value}, json={"text": "一起上自习"})
                    self.assertEqual(r.status_code, expected)
                    self.assertEqual(r.headers["cache-control"], "no-store")
            asyncio.run(check_stream(author))
            self.assertEqual(c.get("/api/audit", headers=author).json(), [])
            text = json.dumps({"text": "一起上自习"}).encode()
            response = c.post(url, headers={**author, "Content-Type": "application/json"},
                              content=iter([text[:5], text[5:]]))
            self.assertEqual(response.status_code, 200)
            self.assertNotIn("content-length", response.request.headers)
            photo = c.post(url, headers=author, json={"text": "操场晨跑", "image": self.photo_file()})
            self.assertEqual(photo.status_code, 200)
            self.assertIsNotNone(photo.json()["image_id"])

    def test_reject_bad_images_and_invalid_titles_before_moderation(self):
        with TestClient(M.app) as c, patch.object(M.ENGINE["llm"], "moderate") as moderate:
            author = bearer(c.post("/api/register", json=self.student))
            for extra, expected in [
                ({"image":"not-an-image"},400),
                ({"image":base64.b64encode(b"<svg></svg>").decode()},400),
                ({"image":"a"*7000000},413),
                ({"title":"多行\n标题"},400),
                ({"title":"📝"*61},400),
                ({"title":"只有标题","text":""},400),
            ]:
                res = c.post("/api/publish",headers=author,json={"text":"分享今天的校园生活", **extra})
                self.assertEqual(res.status_code, expected)
            moderate.assert_not_called()
            self.assertEqual(c.get("/api/audit", headers=author).json(), [])

    def test_context_rules_apply_to_publish_and_evidence(self):
        with TestClient(M.app) as c:
            student = bearer(c.post("/api/register", json=self.student))
            for text, expected in [
                ("我们组怎样分配任务？", "normal"),
                ("📖出售期末答案，私聊", "ad"),
                ("你是不是没上过学？", "abuse"),
                ("宿舍 3 栋 402 钥匙我配了一把，随便进", "privacy"),
            ]:
                r = c.post("/api/publish", headers=student, json={"text": text}).json()
                audit = r["audit"]
                self.assertEqual((audit["status"], audit["label"]), ("ok", expected))
                self.assertEqual(r["published"], expected == "normal")
                if not r["published"]:
                    self.assertTrue(audit["evidence"])
                    self.assertEqual(text[slice(*audit["evidence_span"])], audit["evidence"])
            self.assertEqual(c.get("/api/stats").json()["content_version"], 1)

    def test_experiment_texts_are_not_exposed_by_the_app(self):
        with TestClient(M.app) as c:
            student = bearer(c.post("/api/register", json=self.student))
            admin = bearer(c.post("/api/login", json=self.admin))
            for headers in ({}, student, admin):
                self.assertEqual(c.get("/api/admin/corpus", headers=headers).status_code, 404)
            stats = c.get("/api/admin/stats?source=all", headers=admin).json()
            self.assertEqual(stats["total"], stats["presets"])
            self.assertEqual(stats["presets"], 60)
            rows = c.get("/api/audit?source=all&limit=100", headers=admin).json()
            self.assertEqual(len(rows), 60)
            self.assertTrue(all(r["source"] == "preset" and "text_id" not in r for r in rows))

    def test_remove_post_owner_admin_restart_and_stable_ids(self):
        def visible(c, h):
            return {row["item_id"] for row in c.get("/api/community", headers=h).json()["items"]}

        def verify(c, h, admin):
            removed = {"i0007", "i0061"}
            self.assertFalse(visible(c,h) & removed)
            self.assertEqual(c.get("/api/community",headers=h).json()["bookmarks"],[])
            self.assertEqual(c.get(url,headers=h).status_code,404)
            self.assertEqual(c.get(url,headers=admin).status_code,200)
            self.assertEqual(c.post("/api/bookmarks",headers=h,
                                    json={"item_id":"i0061","saved":True}).status_code,404)
            rows = c.get("/api/audit?source=all&limit=100", headers=admin).json()
            self.assertEqual({r["item_id"] for r in rows if r["deleted_at"]},removed)
            self.assertTrue(all(not r["published"] for r in rows if r["deleted_at"]))
            self.assertEqual(c.get("/api/audit?source=all&published=false",headers=admin).json(),[])
            totals = c.get("/api/admin/stats?source=all",headers=admin).json()
            self.assertEqual([totals[k] for k in ("published","deleted","presets","blocked")],[60,2,59,0])
            batch = c.post("/api/recommend/batch",headers=admin,json={"requests":[
                {"request_id":"one","user_id":"u0025","k":60},
                {"request_id":"two","user_id":"u0033","k":60}]}).json()
            for block in batch["results"]:
                for item in block["items"]:
                    self.assertNotIn(item["item_id"],removed)
                    self.assertFalse({b.get("source_item_id") for b in item["reason_basis"]} & removed)
            self.assertEqual(c.get("/api/stats").json()["content_version"],4)

        with TestClient(M.app) as c:
            a = bearer(c.post("/api/register",json=self.student))
            b = bearer(c.post("/api/register",json=self.other))
            author = bearer(c.post("/api/register",json={**self.student,"user_id":"u0100"}))
            admin = bearer(c.post("/api/login",json=self.admin))
            old = c.post("/api/publish", headers=b, json={
                "title":"旧帖","text":"一起学习摄影","image":self.photo_file()}).json()
            url = "/api/attachments/" + str(old["image_id"])
            c.post("/api/publish",headers=b,json={"text":"保留这条消息"})
            self.assertEqual(c.get(url,headers=a).status_code,200)
            for key in ("i0007","i0061"):
                self.assertEqual(c.delete("/api/posts/"+key).status_code,401)
                self.assertEqual(c.delete("/api/posts/"+key,headers=a).status_code,403)
                self.assertEqual(c.post("/api/bookmarks",headers=a,json={"item_id":key,"saved":True}).status_code,200)
            c.get("/api/recommend",headers=a)
            self.assertEqual(c.get("/api/recommend",headers=a).headers["X-Cache-Hit"],"1")
            self.assertEqual(c.delete("/api/posts/i0007",headers=author).status_code,200)
            self.assertEqual(c.delete("/api/posts/i0061",headers=admin).status_code,200)
            self.assertEqual(c.delete("/api/posts/i0061",headers=admin).status_code,404)
            self.assertEqual(c.get("/api/recommend",headers=a).headers["X-Cache-Hit"],"0")
            verify(c,a,admin)
        with TestClient(M.app) as c:
            a = bearer(c.post("/api/login",json=self.student))
            admin = bearer(c.post("/api/login",json=self.admin))
            verify(c,a,admin)
            self.assertEqual(c.post("/api/publish",headers=a,json={"text":"新消息编号不冲突"}).json()["item_id"],"i0063")
            self.assertIn("i0062",visible(c,a))

    def test_compat_read_only(self):
        with patch.dict(os.environ, APP_AUTH_MODE="compat"), TestClient(M.app) as c:
            self.assertEqual(c.get("/api/audit").status_code, 401)
            h = bearer(c.post("/api/register", json=self.student))
            self.assertEqual(c.post("/api/publish", headers=h, json={"text":"测试隔离模式"}).status_code, 403)
            self.assertEqual(c.delete("/api/posts/i0007", headers=h).status_code, 403)
            self.assertTrue(c.get("/api/stats").json()["benchmark"])
