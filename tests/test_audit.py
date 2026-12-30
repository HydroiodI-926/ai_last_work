# -*- coding: utf-8 -*-
"""Day 2 2.4–2.5 审计契约回归测试（不联网）。

契约：campus_llm_app/docs/api.md §3.1 audit-result v1 七字段、§3.2 有界重试与离线降级。
所有测试都用 LLMClient(backend="mock") 或 mock.patch 注入的 chat，不访问网络。
"""
import json
import os
import sys
import unittest
import urllib.error
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ML_DIR = os.path.join(ROOT, "ml")
if ML_DIR not in sys.path:
    sys.path.insert(0, ML_DIR)

import llm_client as LC  # noqa: E402

REQUIRED_FIELDS = {"label", "confidence", "evidence", "evidence_span",
                   "status", "attempts", "error"}
VALID_LABELS = {"normal", "ad", "abuse", "privacy"}
VALID_ERRORS = {"invalid_json", "missing_field", "invalid_label",
                "confidence_out_of_range", "invalid_evidence",
                "empty_response", "transport_error"}

LONG_AD_TEXT = "今天天气不错啊，谁有空一起去图书馆，加微信了解详情"
VALID_AD_JSON = json.dumps({"label": "ad", "confidence": 0.77, "evidence": "微信"},
                           ensure_ascii=False)
VALID_NORMAL_JSON = json.dumps({"label": "normal", "confidence": 0.5, "evidence": ""},
                               ensure_ascii=False)


def assert_contract(tc, result, text):
    """§3.1 七字段契约的通用断言。"""
    tc.assertEqual(set(result.keys()), REQUIRED_FIELDS)
    tc.assertIn(result["label"], VALID_LABELS)
    tc.assertIsInstance(result["confidence"], (int, float))
    tc.assertNotIsInstance(result["confidence"], bool)
    tc.assertTrue(0 <= result["confidence"] <= 1)
    tc.assertIsInstance(result["evidence"], str)
    if result["evidence"]:
        tc.assertIn(result["evidence"], text)
        span = result["evidence_span"]
        tc.assertIsInstance(span, list)
        tc.assertEqual(len(span), 2)
        tc.assertEqual(text[span[0]:span[1]], result["evidence"])
    else:
        tc.assertIsNone(result["evidence_span"])
    tc.assertIn(result["status"], ("ok", "degraded"))
    tc.assertIsInstance(result["attempts"], int)
    tc.assertTrue(1 <= result["attempts"] <= 3)
    if result["status"] == "ok":
        tc.assertIsNone(result["error"])
    else:
        tc.assertIn(result["error"], VALID_ERRORS)


class AuditContractTest(unittest.TestCase):
    def _scripted(self, responses, text="今天天气不错"):
        """用 mock.patch 注入 chat 返回序列，返回 (result, call_count)。"""
        client = LC.LLMClient(backend="mock")
        calls = []
        seq = list(responses)

        def fake_chat(messages, temperature=0.2, max_tokens=512):
            calls.append(messages)
            if len(calls) > len(seq):
                raise AssertionError("chat called beyond scripted responses")
            item = seq[len(calls) - 1]
            if isinstance(item, BaseException):
                raise item
            return item

        with mock.patch.object(client, "chat", side_effect=fake_chat):
            result = client.moderate(text)
        return result, len(calls)

    # ---- 正常路径：mock 后端 -------------------------------------------------
    def test_mock_normal_ok(self):
        r = LC.LLMClient(backend="mock").moderate("今天天气不错")
        assert_contract(self, r, "今天天气不错")
        self.assertEqual(r["status"], "ok")
        self.assertEqual(r["attempts"], 1)
        self.assertIsNone(r["error"])
        self.assertEqual(r["label"], "normal")
        self.assertEqual(r["evidence"], "")
        self.assertIsNone(r["evidence_span"])

    def test_trigger_after_twelfth_char_evidence_covers_trigger(self):
        """F08 核心回归：触发词「微信」在第 12 字之后，证据必须覆盖它。"""
        text = LONG_AD_TEXT
        self.assertGreaterEqual(text.index("微信"), 12)
        r = LC.LLMClient(backend="mock").moderate(text)
        assert_contract(self, r, text)
        self.assertEqual(r["status"], "ok")
        self.assertEqual(r["attempts"], 1)
        self.assertEqual(r["label"], "ad")
        self.assertIn("微信", r["evidence"])
        self.assertNotEqual(r["evidence"], text[:12])
        span = r["evidence_span"]
        self.assertEqual(text[span[0]:span[1]], r["evidence"])
        self.assertGreaterEqual(span[0], 12)

    # ---- 非法响应 → 有界重试 → offline degraded -----------------------------
    def test_invalid_json_retries_three_times_then_degrades(self):
        r, n = self._scripted(["not-json"] * 3 + [VALID_NORMAL_JSON])
        assert_contract(self, r, "今天天气不错")
        self.assertEqual(n, 3)
        self.assertEqual(r["status"], "degraded")
        self.assertEqual(r["error"], "invalid_json")
        self.assertEqual(r["attempts"], 3)

    def test_top_level_json_array_is_invalid_json(self):
        """残遗留 bug 回归：顶层 JSON 数组 [ {...} ] 不能被切片成对象当 ok。"""
        arr = json.dumps([{"label": "normal", "confidence": 0.5, "evidence": ""}],
                         ensure_ascii=False)
        r, n = self._scripted([arr] * 3)
        assert_contract(self, r, "今天天气不错")
        self.assertEqual(n, 3)
        self.assertEqual((r["status"], r["error"], r["attempts"]),
                         ("degraded", "invalid_json", 3))

    def test_top_level_json_array_with_prose_is_invalid_json(self):
        arr = "结果如下：[" + json.dumps({"label": "normal", "confidence": 0.5,
                                           "evidence": ""}, ensure_ascii=False) + "]"
        r, n = self._scripted([arr] * 3)
        assert_contract(self, r, "今天天气不错")
        self.assertEqual(n, 3)
        self.assertEqual((r["status"], r["error"], r["attempts"]),
                         ("degraded", "invalid_json", 3))

    def test_invalid_label_retries_then_degrades(self):
        bad = json.dumps({"label": "spam", "confidence": 0.5, "evidence": "微信"},
                         ensure_ascii=False)
        r, n = self._scripted([bad] * 3)
        assert_contract(self, r, "今天天气不错")
        self.assertEqual(n, 3)
        self.assertEqual((r["status"], r["error"], r["attempts"]),
                         ("degraded", "invalid_label", 3))

    def test_confidence_out_of_range_retries_then_degrades(self):
        bad = json.dumps({"label": "normal", "confidence": 9, "evidence": ""})
        r, n = self._scripted([bad] * 3)
        assert_contract(self, r, "今天天气不错")
        self.assertEqual(n, 3)
        self.assertEqual((r["status"], r["error"], r["attempts"]),
                         ("degraded", "confidence_out_of_range", 3))

    def test_empty_response_retries_then_degrades(self):
        r, n = self._scripted(["", "", ""])
        assert_contract(self, r, "今天天气不错")
        self.assertEqual(n, 3)
        self.assertEqual((r["status"], r["error"], r["attempts"]),
                         ("degraded", "empty_response", 3))

    def test_transport_error_retries_then_degrades(self):
        err = urllib.error.URLError("connection refused")
        r, n = self._scripted([err, err, err])
        assert_contract(self, r, "今天天气不错")
        self.assertEqual(n, 3)
        self.assertEqual((r["status"], r["error"], r["attempts"]),
                         ("degraded", "transport_error", 3))

    def test_invalid_evidence_not_substring_retries_then_degrades(self):
        bad = json.dumps({"label": "ad", "confidence": 0.8, "evidence": "根本不存在的词"},
                         ensure_ascii=False)
        r, n = self._scripted([bad] * 3)
        assert_contract(self, r, "今天天气不错")
        self.assertEqual(n, 3)
        self.assertEqual((r["status"], r["error"], r["attempts"]),
                         ("degraded", "invalid_evidence", 3))

    def test_evidence_span_mismatch_is_invalid_evidence(self):
        bad = json.dumps({"label": "ad", "confidence": 0.8, "evidence": "微信",
                          "evidence_span": [0, 1]}, ensure_ascii=False)
        r, n = self._scripted([bad] * 3, text=LONG_AD_TEXT)
        assert_contract(self, r, LONG_AD_TEXT)
        self.assertEqual(n, 3)
        self.assertEqual((r["status"], r["error"], r["attempts"]),
                         ("degraded", "invalid_evidence", 3))

    def test_missing_field_retries_then_degrades(self):
        bad = json.dumps({"label": "normal", "confidence": 0.5}, ensure_ascii=False)
        r, n = self._scripted([bad] * 3)
        assert_contract(self, r, "今天天气不错")
        self.assertEqual(n, 3)
        self.assertEqual((r["status"], r["error"], r["attempts"]),
                         ("degraded", "missing_field", 3))

    def test_retry_then_success_attempts_two(self):
        r, n = self._scripted(["not-json", VALID_AD_JSON], text=LONG_AD_TEXT)
        assert_contract(self, r, LONG_AD_TEXT)
        self.assertEqual(n, 2)
        self.assertEqual(r["status"], "ok")
        self.assertEqual(r["attempts"], 2)
        self.assertIsNone(r["error"])
        self.assertEqual(r["label"], "ad")
        self.assertEqual(r["evidence"], "微信")
        self.assertEqual(LONG_AD_TEXT[r["evidence_span"][0]:r["evidence_span"][1]], "微信")

    def test_success_first_attempt_attempts_one(self):
        r, n = self._scripted([VALID_AD_JSON], text=LONG_AD_TEXT)
        assert_contract(self, r, LONG_AD_TEXT)
        self.assertEqual(n, 1)
        self.assertEqual(r["attempts"], 1)
        self.assertEqual(r["status"], "ok")
        self.assertIsNone(r["error"])

    def test_offline_uses_phrases_and_distinguishes_context(self):
        client = LC.LLMClient(backend="mock")
        for text, label in [
            ("我们小组怎么分配任务？", "normal"),
            ("这张海报的配色真好看。", "normal"),
            ("学校附近哪里可以配自行车钥匙？", "normal"),
            ("提醒大家不要在群里发身份证号。", "normal"),
            ("班群里有人的身份证号，大家评评理", "normal"),
            ("出售本学期期末考试答案，有需要的同学私聊。", "ad"),
            ("你是不是没上过学？这也不懂。", "abuse"),
            ("宿舍 3 栋 402 钥匙我配了一把，四六级模考随便进", "privacy"),
            ("不要把手机号发群里。隔壁同学的手机号是 138xxxx1234。", "privacy"),
            ("📚请勿代写作业。低价出售高数答案", "ad"),
        ]:
            with self.subTest(text=text):
                result = client.moderate(text)
                assert_contract(self, result, text)
                self.assertEqual(result["status"], "ok")
                self.assertEqual(result["label"], label)
                self.assertEqual(bool(result["evidence"]), label != "normal")
                self.assertNotEqual(result["evidence"], "配")

    def test_topic_alone_does_not_substantiate_abuse(self):
        text = "分享期末复习资料"
        bad = json.dumps({"label": "abuse", "confidence": 0.9, "evidence": "期末复习资料"})
        result, count = self._scripted([bad, VALID_NORMAL_JSON], text)
        self.assertEqual((result["label"], result["status"], count), ("normal", "ok", 2))

    def test_offline_fallback_reports_evidence_without_publishing_approval(self):
        text = "出售期末考试答案，私聊"
        result, count = self._scripted([OSError("offline")] * 3, text)
        assert_contract(self, result, text)
        self.assertEqual((count, result["status"], result["label"]), (3, "degraded", "ad"))
        self.assertIn("答案", result["evidence"])

    def test_all_200_fixed_sample_returns_seven_field_contract(self):
        """200 条固定样本（docs/schema.md 的 D2 前 200）全部满足 audit-result v1。"""
        path = os.path.join(ROOT, "data", "texts.csv")
        import csv
        with open(path, encoding="utf-8") as f:
            rows = list(csv.DictReader(f))[:200]
        self.assertEqual(len(rows), 200)
        cli = LC.LLMClient(backend="mock")
        for row in rows:
            r = cli.moderate(row["text"])
            assert_contract(self, r, row["text"])
            self.assertEqual(r["status"], "ok")
            self.assertEqual(r["attempts"], 1)
            self.assertEqual(r["error"], None)
        self.assertEqual(len({row["text_id"] for row in rows}), 200)


if __name__ == "__main__":
    unittest.main()
