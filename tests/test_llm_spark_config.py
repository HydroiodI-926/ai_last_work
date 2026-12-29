# -*- coding: utf-8 -*-
"""Spark 后端配置回归测试；全部 mock 网络调用，不访问外部服务。"""
import os
import sys
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ML_DIR = os.path.join(ROOT, "ml")
if ML_DIR not in sys.path:
    sys.path.insert(0, ML_DIR)

import llm_client as LC  # noqa: E402


class SparkConfigTest(unittest.TestCase):
    def test_spark_profile_and_default_timeout(self):
        with mock.patch.dict(os.environ, {
            "LLM_BACKEND": "spark",
            "LLM_API_KEY": "test-only",
            "LLM_THINKING": "0",
        }, clear=False):
            os.environ.pop("LLM_BASE_URL", None)
            os.environ.pop("LLM_MODEL", None)
            os.environ.pop("LLM_TIMEOUT", None)
            client = LC.LLMClient()
        self.assertEqual(client.backend, "spark")
        self.assertEqual(client.base_url, "https://maas-api.cn-huabei-1.xf-yun.com/v2")
        self.assertEqual(client.model, "spark-x2.6-4b")
        self.assertEqual(client.timeout, 120.0)
        self.assertFalse(client.is_mock)

    def test_disable_thinking_adds_payload_and_uses_timeout(self):
        client = LC.LLMClient(backend="spark", api_key="test-only")
        client.thinking = "0"
        response = {"choices": [{"message": {"content": "{}"}}]}
        with mock.patch.object(LC, "_post_json", return_value=response) as post:
            raw = client.chat([{"role": "user", "content": "今天天气不错"}])
        self.assertEqual(raw, "{}")
        url, payload, api_key = post.call_args.args
        self.assertTrue(url.endswith("/v2/chat/completions"))
        self.assertIs(payload["enable_thinking"], False)
        self.assertEqual(payload["model"], "spark-x2.6-4b")
        self.assertEqual(api_key, "test-only")
        self.assertEqual(post.call_args.kwargs["timeout"], 120.0)

    def test_thinking_unset_does_not_add_payload_field(self):
        client = LC.LLMClient(backend="spark", api_key="test-only")
        client.thinking = ""
        response = {"choices": [{"message": {"content": "ok"}}]}
        with mock.patch.object(LC, "_post_json", return_value=response) as post:
            client.chat([{"role": "user", "content": "test"}])
        self.assertNotIn("enable_thinking", post.call_args.args[1])

    def test_timeout_environment_override_and_invalid_fallback(self):
        with mock.patch.dict(os.environ, {"LLM_TIMEOUT": "45"}, clear=False):
            self.assertEqual(LC.LLMClient(backend="spark", api_key="test-only").timeout, 45.0)
        with mock.patch.dict(os.environ, {"LLM_TIMEOUT": "not-a-number"}, clear=False):
            self.assertEqual(LC.LLMClient(backend="spark", api_key="test-only").timeout, 120.0)


if __name__ == "__main__":
    unittest.main()
