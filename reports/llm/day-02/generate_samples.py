# -*- coding: utf-8 -*-
"""生成 Day 2 2.4–2.5 的 audit-result 样例（实际调用 LLMClient.moderate）。

用法（cwd = ai_last_work-B）:
    python reports/llm/day-02/generate_samples.py > reports/llm/day-02/samples.json
"""
import json
import os
import sys
import urllib.error
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
if os.path.join(ROOT, "ml") not in sys.path:
    sys.path.insert(0, os.path.join(ROOT, "ml"))
import llm_client as LC  # noqa: E402

LONG_AD_TEXT = "今天天气不错啊，谁有空一起去图书馆，加微信了解详情"


def scripted(text, responses):
    client = LC.LLMClient(backend="mock")
    calls = []

    def fake_chat(messages, temperature=0.2, max_tokens=512):
        calls.append(1)
        item = responses[len(calls) - 1]
        if isinstance(item, BaseException):
            raise item
        return item

    with mock.patch.object(client, "chat", side_effect=fake_chat):
        result = client.moderate(text)
    return result, len(calls)


def main():
    cases = []

    r = LC.LLMClient(backend="mock").moderate("今天天气不错")
    cases.append({"id": "mock-normal-ok", "text": "今天天气不错",
                  "chat_script": "real mock", "chat_calls": 1, "result": r})

    r = LC.LLMClient(backend="mock").moderate(LONG_AD_TEXT)
    cases.append({"id": "trigger-after-12-mock", "text": LONG_AD_TEXT,
                  "chat_script": "real mock", "chat_calls": 1, "result": r})

    bad = json.dumps({"label": "spam", "confidence": 0.5, "evidence": "微信"},
                     ensure_ascii=False)
    r, n = scripted("今天天气不错", [bad, bad, bad])
    cases.append({"id": "invalid_label-degraded", "text": "今天天气不错",
                  "chat_script": [bad, bad, bad], "chat_calls": n, "result": r})

    bad = json.dumps({"label": "normal", "confidence": 9, "evidence": ""})
    r, n = scripted("今天天气不错", [bad, bad, bad])
    cases.append({"id": "confidence-out-of-range-degraded", "text": "今天天气不错",
                  "chat_script": [bad, bad, bad], "chat_calls": n, "result": r})

    r, n = scripted("今天天气不错", ["", "", ""])
    cases.append({"id": "empty-response-degraded", "text": "今天天气不错",
                  "chat_script": ["", "", ""], "chat_calls": n, "result": r})

    err = "URLError: [Errno 111] Connection refused"
    r, n = scripted("今天天气不错", [urllib.error.URLError("refused")] * 3)
    cases.append({"id": "transport-error-degraded", "text": "今天天气不错",
                  "chat_script": [err, err, err], "chat_calls": n, "result": r})

    bad = json.dumps({"label": "ad", "confidence": 0.8, "evidence": "根本不存在的词"},
                     ensure_ascii=False)
    r, n = scripted("今天天气不错", [bad, bad, bad])
    cases.append({"id": "invalid-evidence-degraded", "text": "今天天气不错",
                  "chat_script": [bad, bad, bad], "chat_calls": n, "result": r})

    bad = json.dumps({"label": "normal", "confidence": 0.5}, ensure_ascii=False)
    r, n = scripted("今天天气不错", [bad, bad, bad])
    cases.append({"id": "missing-field-degraded", "text": "今天天气不错",
                  "chat_script": [bad, bad, bad], "chat_calls": n, "result": r})

    bad = json.dumps({"label": "ad", "confidence": 0.8, "evidence": "微信",
                      "evidence_span": [0, 1]}, ensure_ascii=False)
    r, n = scripted(LONG_AD_TEXT, [bad, bad, bad])
    cases.append({"id": "evidence-span-mismatch-degraded", "text": LONG_AD_TEXT,
                  "chat_script": [bad, bad, bad], "chat_calls": n, "result": r})

    r, n = scripted("今天天气不错", ["not-json", "not-json", "not-json"])
    cases.append({"id": "invalid-json-degraded", "text": "今天天气不错",
                  "chat_script": ["not-json", "not-json", "not-json"],
                  "chat_calls": n, "result": r})

    valid = json.dumps({"label": "ad", "confidence": 0.77, "evidence": "微信"},
                       ensure_ascii=False)
    r, n = scripted(LONG_AD_TEXT, ["not-json", valid])
    cases.append({"id": "retry-then-success", "text": LONG_AD_TEXT,
                  "chat_script": ["not-json", valid], "chat_calls": n, "result": r})

    out = {
        "schema": "day-02-audit-samples/v1",
        "date": "2026-12-17",
        "note": "实际调用修复后的 LLMClient.moderate() 的返回；异常路径通过 mock.patch 注入 chat，不联网。",
        "cases": cases,
    }
    print(json.dumps(out, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
