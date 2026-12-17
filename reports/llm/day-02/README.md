# Day 2 · 2.4–2.5 审核契约与重试/降级（APP）

日期：2026-12-17 · 角色：Application Engineer · 状态：**执行完成，待独立验证**

基准契约：`docs/api.md` §3.1（audit-result v1 的 7 个必需字段）与 §3.2（有界重试与离线降级）。
本轮只改 `ml/llm_client.py` 与新增测试/日志；**未改** `app/main.py`（路由接入留 Day 4）、`docs/api.md`、`data/*.csv`。

## 改动摘要（F08）

| 问题（基线） | 修复 |
| --- | --- |
| `extract_evidence` 对非 normal 一律 `return text[:12]`，触发词在第 12 字之后被截掉 | 改为从原文定位证据：优先 `EVIDENCE_PAT` 中**含该标签触发词**的匹配；否则该标签触发词本身；否则 `EVIDENCE_PAT` 首个匹配；最后退回整段原文。返回的一定是原文连续子串 |
| `moderate` 只返回 `label/confidence/evidence` | 返回 §3.1 七字段：`label, confidence, evidence, evidence_span, status, attempts, error` |
| 解析失败 `{"label":"normal","confidence":0.0,"evidence":""}` 静默返回、不重试 | 每次失败按枚举归类 -> 最多 3 次 `chat` -> 耗尽用 mock 规则降级并 `status="degraded"`、`error` 为最后一次错误码 |
| 非法标签、越界置信度原样通过 | 校验：label 枚举、confidence 0..1 数值、evidence 原文连续子串、span == `text[start:end]`、非 normal 证据非空且覆盖触发依据；非法即重试 |
| `chat()` 捕获 `URLError` 直接回 `_mock`，不计次 | `chat()` 改为抛 `LLMTransportError`，`moderate` 计入 attempts 并重试（`transport_error`） |

补充规则：`evidence_span` 为 0 基半开区间 `[start, end)`，`text[start:end] == evidence`；空证据必须 `null`。
`status="ok"` 时 `error: null`；`status="degraded"` 时 `error` ∈ {`invalid_json`,`missing_field`,`invalid_label`,`confidence_out_of_range`,`invalid_evidence`,`empty_response`,`transport_error`}；`attempts` ∈ 1..3。

## 测试覆盖（`tests/test_audit.py`，13 个 unittest，无网络）

| 必测点 | 测试名 |
| --- | --- |
| 非法 JSON | `test_invalid_json_retries_three_times_then_degrades`（3 次、degraded、invalid_json） |
| 非法标签 | `test_invalid_label_retries_then_degrades` |
| 置信度越界 | `test_confidence_out_of_range_retries_then_degrades` |
| 空响应 | `test_empty_response_retries_then_degrades` |
| 连接失败 | `test_transport_error_retries_then_degrades`（注入 `URLError`） |
| 无效证据 | `test_invalid_evidence_not_substring_retries_then_degrades`；`test_evidence_span_mismatch_is_invalid_evidence` |
| 触发词在第 12 字之后 | `test_trigger_after_twelfth_char_evidence_covers_trigger`：`text.index("微信") == 19`, evidence="微信", evidence_span=[19,21] |
| 缺字段 | `test_missing_field_retries_then_degrades` |
| 重试后成功 | `test_retry_then_success_attempts_two`（attempts=2） |
| 有界 attempts | 上述四项断言 `n == 3` 与 `attempts == 3` |
| 200 条约定的 7 字段 | `test_all_200_fixed_sample_returns_seven_field_contract`：200/200 status=ok, attempts=1, 7 字段齐全 |

**改前（对基线）** 跑同一套测试：`Ran 13 tests in 0.010s` → `FAILED (failures=12, errors=1)`，说明测试先捕捉到了 F08。
**改后**：`python -m unittest discover -s tests -p "test_audit.py" -v` → exit 0，`Ran 13 tests in 0.007s` → `OK`（原文见 `unittest.log`）。

## 200 条固定样本快照（D2 前 200，快速核验，不是 Day 3 的正式评测）

- status=ok 200/200，attempts 全为 1；七字段 200/200。
- 非 normal 96 条：evidence 非空 96/96，`evidence in text` 96/96，`_covers_trigger` 96/96；正常 normal 都空证据。
- 基线 `text[:12]` 抽取在同 96 条中只有 64 条覆盖该标签触发词。
- 分类输出未改（与基线一致，Accuracy 0.825）。

## 文件

- `ml/llm_client.py`（改）
- `tests/test_audit.py`、`tests/__init__.py`（新增）
- `reports/llm/day-02/samples.json`：11 条输入→实际返回样例（含全部异常路径）
- `reports/llm/day-02/generate_samples.py`：`samples.json` 的生成脚本
- `reports/llm/day-02/unittest.log`：`unittest -v` 原始输出
- `reports/llm/day-02/run-metadata.json`、`f08-evidence-check.json`
