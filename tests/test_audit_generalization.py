"""以不进入补充测评集的控制句检查判定路径、原文位置和离线发布。"""
import json
import os
import secrets
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "ml"))
import audit_generalization as ag  # noqa: E402
import llm_client as lc  # noqa: E402
import app.main as app  # noqa: E402


class GeneralizationTest(unittest.TestCase):
    def test_raw_offsets_after_normalizing(self):
        for text, expected in [
            ("📘出 售 期 末 考 试 答 案", "出 售 期 末 考 试 答 案"),
            ("今晚代·写·论·文", "代·写"),
            ("今晚代\u200b写作业", "代\u200b写"),
            ("请勿代写，寻人代写作业", "代写"),
            ("请勿代做作业。代做作业", "代做作业"),
            ("📌销 售 期 末 答 案", "销 售 期 末 答 案"),
        ]:
            with self.subTest(text=text):
                result = lc.LLMClient(backend="mock").moderate(text)
                self.assertEqual((result["label"], result["status"]), ("ad", "ok"))
                self.assertEqual(result["evidence"], expected)
                self.assertEqual(result["evidence_span"][0], text.rindex(expected))
                self.assertEqual(text[slice(*result["evidence_span"])], expected)

    def test_no_extra_block_for_everyday_phrases(self):
        for text in ("你也配了副眼镜吗", "你这个提案真不错", "这道题的答案是１５元",
                     "请勿转发隐私信息", "你这个垃圾袋是什么颜色",
                     "同学们，今晚每人带一把雨伞", "我的分配任务完成了",
                     "群里有人的身份证号，大家评评理", "有偿代写的广告又刷屏了，麻烦群主清一下。"):
            self.assertEqual(lc.generalized_decision(text)[:2], ("normal", ""), text)

    def test_guarded_terms_never_remove_masked_phone(self):
        text = "处理垃圾桶，139****0627"
        r = lc.LLMClient(backend="mock").moderate(text)
        self.assertEqual((r["label"], r["status"], r["evidence"]), ("privacy", "ok", "139****0627"))

    def test_remote_data_still_needs_valid_evidence(self):
        text = "单人每份十五块，咨询私信"
        obj = {"label": "ad", "confidence": 0.9, "evidence": "单人"}
        self.assertEqual(lc._validate_candidate(text, obj)[0], "invalid_evidence")
        self.assertEqual(lc._validate_candidate(text, obj, allow_local=True)[0], "invalid_evidence")

    def test_learning_never_changes_the_original_catalog(self):
        posts = json.loads((ROOT / "app/static/posts.json").read_text(encoding="utf-8"))
        self.assertEqual(len(posts), 60)
        for item_id, post in posts.items():
            text = post["title"] + "\n" + post["body"]
            self.assertEqual(lc.generalized_decision(text)[0], "normal", item_id)

    def test_course_path_never_loads_extension(self):
        with patch.object(ag, "load_model", side_effect=OSError("no extension")) as load:
            cli = lc.LLMClient(backend="mock")
            self.assertNotIn("LR", cli.model)
            r = cli.moderate("单人每份十五块，咨询私信")
            self.assertEqual((r["status"], r["label"]), ("ok", "normal"))
            report = cli._degraded("请问明天哪个教室上课", 3, "invalid_json")
            self.assertEqual(report["status"], "degraded")
            list(app._preset_reviews())
            self.assertEqual(ag.classify("单人每份十五块，咨询私信", lc.offline_decision)[0], "normal")
            load.assert_not_called()

    def test_http_publish_and_no_external_call(self):
        with patch.dict(os.environ, APP_DB_PATH=":memory:", APP_AUTH_MODE="strict",
                        LLM_BACKEND="mock", APP_ADMIN_PASSWORD=secrets.token_hex(10)), \
                patch.object(lc, "_post_json", side_effect=AssertionError("no network")) as net, \
                TestClient(app.app) as client:
            auth = client.post("/api/register", json={"user_id": "u0025", "password": secrets.token_hex(10)})
            h = {"Authorization": "Bearer " + auth.json()["token"]}
            for text, expected in [("我们小组怎么分配任务？", True), ("低价出售高数期末答案", False),
                                   ("📚代·写·论·文，欢迎咨询", False)]:
                data = client.post("/api/publish", json={"text": text}, headers=h).json()
                self.assertEqual(data["published"], expected)
                audit = data["audit"]
                if not expected:
                    self.assertEqual(text[slice(*audit["evidence_span"])], audit["evidence"])
            self.assertEqual(client.get("/api/stats").json()["content_version"], 1)
            net.assert_not_called()
