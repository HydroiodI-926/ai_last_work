"""显式扩展实验的控制句，仅在使用额外训练模型时运行。"""
import json
import os
import secrets
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "ml"))
import audit_generalization as ag  # noqa: E402
import llm_client as lc  # noqa: E402
import app.main as app  # noqa: E402


class ExtendedTest(unittest.TestCase):
    def test_lr_supplements_only_with_positive_cues(self):
        text = "单人每份十五块，咨询私信"
        self.assertEqual(lc.offline_decision(text), ("normal", ""))
        label, ev, path = lc.generalized_decision(text, extended=True)
        self.assertEqual((label, path), ("ad", "lr"))
        self.assertIn("十五块", ev)
        # 即使人为给模型很高的广告偏置，没有正向证据也不拦截。
        empty = {"bias": [0., 100., 0., 0.], "weights": {"招揽": [1., 0., 0., 0.]},
                 "threshold": 0.6}
        self.assertEqual(ag.classify(text, lc.offline_decision, empty)[0], "normal")
        self.assertEqual(ag.classify("课间一起喝水", lc.offline_decision, empty)[0], "normal")

    def test_warning_does_not_clear_another_sentence(self):
        text = "群里的资料不要外传。这次跟拍，单人每份十五块，咨询私信"
        result = lc.LLMClient(backend="mock", extended=True).moderate(text)
        self.assertEqual(result["label"], "ad")
        self.assertGreater(result["evidence_span"][0], text.index("。"))
        self.assertEqual(text[slice(*result["evidence_span"])], result["evidence"])

    def test_mixed_sentences_with_chinese_punctuation(self):
        for stop in ("。", "！", "？", "!", "?", "\n"):
            text = "不要外传" + stop + "单人每份十五块，咨询私信"
            r = lc.LLMClient(backend="mock", extended=True).moderate(text)
            self.assertEqual((r["label"], r["status"]), ("ad", "ok"))
            self.assertGreater(r["evidence_span"][0], text.index(stop))

    def test_model_unavailable_is_degraded(self):
        with patch.object(ag, "load_model", side_effect=OSError("missing")):
            r = lc.LLMClient(backend="mock", extended=True).moderate("正常讨论下节课")
        self.assertEqual((r["status"], r["attempts"]), ("degraded", 3))

    def test_http_publish_and_no_external_call(self):
        with patch.dict(os.environ, APP_DB_PATH=":memory:", APP_AUTH_MODE="strict",
                        LLM_BACKEND="mock", APP_ADMIN_PASSWORD=secrets.token_hex(10)), \
                patch.object(lc, "_post_json", side_effect=AssertionError("no network")) as net, \
                patch.dict(app.ENGINE, llm=lc.LLMClient(backend="mock", extended=True)), \
                TestClient(app.app) as client:
            auth = client.post("/api/register", json={"user_id": "u0025", "password": secrets.token_hex(10)})
            h = {"Authorization": "Bearer " + auth.json()["token"]}
            for text, expected in [("我们小组怎么分配任务？", True), ("单人每份十五块，咨询私信", False),
                                   ("📚代·写·论·文，欢迎咨询", False)]:
                data = client.post("/api/publish", json={"text": text}, headers=h).json()
                self.assertEqual(data["published"], expected)
                audit = data["audit"]
                if not expected:
                    self.assertEqual(text[slice(*audit["evidence_span"])], audit["evidence"])
            self.assertEqual(client.get("/api/stats").json()["content_version"], 1)
            net.assert_not_called()
