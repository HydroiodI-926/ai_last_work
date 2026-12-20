# Day 5 代码层级独立验收报告

| 属性 | 内容 |
| --- | --- |
| 验收对象 | Day 5 的**代码层级**交付：`ai_last_work-A`（`feat/ml`）与 `ai_last_work-B`（`feat/app`）的 round5 工作树（含 N05/N06 未提交修复 + round5 重采样 + P95 重算） |
| 范围声明 | **只做代码层**：版本/范围、测试、代码正确性、4.4 数据与代码一致性、5.1 干净副本复跑可信度、问题清单。**交付物（实验报告 PDF / 答辩 PPT / 演示视频）不在本次范围。** |
| 候选 A | `E:\pyproject\ai_last_work\ai_last_work-A` · `feat/ml` @ **`6100f430fb73e040d6f18a1ac62ea2f4cf8729c8`** · **含未提交改动**（`git status --short` 85 行；`-uall` 104 行） |
| 候选 B | `E:\pyproject\ai_last_work\ai_last_work-B` · `feat/app` @ **`97201aaf018037ad47de696bea65ad2856ed61e2`** · **含未提交改动**（`git status --short` 10 行；`-uall` 10 行） |
| 轮次 | **round5**（N05 排序键 + N06 校验/缓存/explain + N04 文案 + float64 精确累加）；round1–4 全部作废 |
| 验收时间 | 2026-12-20 19:56–20:35（Asia/Shanghai）；含 20:25–20:35 的**终验（round2 复验）** |
| 验收人 | Verification Engineer（`verification-engineer`，独立验收，不参与实现） |
| 环境 | `E:\pyproject\ai_last_work\.venv\Scripts\python.exe`：Python 3.9.9 / NumPy 2.0.2 / fastapi 0.115.6 / uvicorn 0.34.0 / `LLM_BACKEND=mock` |
| 独立运行目录 | `C:\Users\10556\AppData\Local\Temp\dsh-d1tNNz\day5r5\{A,B,gen,rep_rec,rep_hparam,rep_llm,bench_*}`（robocopy 排除 `.git`/`__pycache__`/`*.pyc`；A 另排除 `reports/perf/raw`） |
| 证据目录 | `reports/day-05/verify/`（`README.md`、`version-audit.json`、`unittest-A.log`、`unittest-B.log`、`service-probe.json`、`n05-n06-verification.json`、`llm-probe.json`、`http-probe.json`、`round5-recompute.json`、`bench-rerun.json`、`clean-run-replay.json`、`issues.json`、**`reverify-round2.json`**、`logs-excerpt.md`） |

> 本报告是 Verification Engineer 的**独立复跑回执**（待人工审核），不代替人类审核。本轮只做核验，**未修改候选代码**，未执行 `git add/commit/push`。
> 写入范围仅 `reports/day-05/verification-report.md` 与 `reports/day-05/verify/**`。本会话 shell 对 `reports/**` 的写被 DSH 沙箱拒绝，故完整日志先落 `%TEMP%`，`verify/` 由工作区写工具落盘。

## 0. 结论表

| 板块 | 结论 | 一句话依据 |
| --- | --- | --- |
| §1 版本与范围 | **通过**（附 1 条追认建议） | A/B 分支与 HEAD 与 lead 声明一致；Day4 的 11 个提交全在（A 4 + B 7）；`recommend_service.py`/`test_recommend_service.py` A/B **逐字节相同**且 sha 匹配 `f00ee836…`/`b276e434…`；冻结项（`docs/schema.md`/`docs/api.md`/`ml/recommend.py`/6 份 `data/*.csv`）全部未变；11/11 提交信息合规。**写入范围表未随 N05/N06 更新**（内容可对上分工，形式缺口，建议追认） |
| §2 测试 | **通过** | A 独立副本 **Ran 77 tests OK**（38 service + 17 hparam + 13 audit + 9 recommendation）；B 独立副本 **Ran 95 tests OK**（38 + 17 + 15 + 9 + 16 app_integration）；两者 exit 0 |
| §3 代码正确性 | **通过**（N06-6 已在终验中确认彻底修复） | **N05 独立确认修复**：320 用户 3079 项按返回 4 位 score 排序 **0 违规**，且能用旧 float64 键**独立复现修复前的 3 个违规**（u0175/u0192/u0300），修复后三者互换、top10 成员不变；N06-1/2/3/4/5/7/8/9 全部验证通过；**N06-6 终验通过**：`explain()` 在 mock 下直接 `return (reason or "").strip()`、`_mock` 分支改为 `return text.strip()`（**0 处 `re.search`/`rsplit` 提取**），上轮的函数级 + HTTP 级复现命令均**不再截断**，五种模板恒等、320/320 用户首条 reason 与 base 逐字相等 |
| §4 4.4 数据一致性 | **通过** | raw 18×240=4320、http200 4320、error 0、cv 0、manifest **86/86**、same-semantic **240/240（2160/2160）**；**round5 与 round4 的 240 个 `response_sha256` 完全相同（240/240）**、文件级 sha 18/18 全变（仅计时字段）；P95 独立复算 **overall 222 字段 0 mismatch、per_repeat 666 字段 0 mismatch**；`p95.md` 主表为 round5 数字（26.275/32.469/42.721 → 27.017/31.166/39.059），round4 数字只出现在作废说明里；`superseded_attempt.json` round1–4 全 VOID、round5 有效；`p95-round-correction.md` 的 7 条声明逐条核对全部成立 |
| §5 干净副本复跑可信度 | **通过**（E10 已在终验中改为 round5） | 我**自己建干净副本**跑 `gen_data.py --seed 20260101` → 6/6 sha == Day1 == 候选 A；E02/E03/E04/E06 复跑数字与证据索引逐位一致（E04 的 135 个数值字段中 10 处差异全是路径/时间戳/耗时）；`08/09-http-smoke` 的 checks 无意外 false；**E10 已改为 round5**（26.275/32.469/42.721 → 27.017/31.166/39.059），E11 补 round1–4 作废、§3 新增第 7 条「P95 轮次」 |
| §6 问题清单 | 原 9 条中 **6 条已关闭**，新增 2 条低危 | D5-V1/V2/V4/V5/V8 关闭；D5-V3（写入范围追认）建议保留；D5-V6/V7/V9 保留；新增 D5-V10（B 侧旧副本仍是 round4 数字）、D5-V11（app-receipt 旧文件名残留） |

**逐项检查计数（终验后，共 79 条：§1 11 条、§2 4 条、§3 34 条、§4 11 条、§5 7 条、§6 终验 12 条）：通过 79 · 失败 0 · 阻塞 0 · 未验证 0。**
- 上轮 2 个失败项（3-10 N06-6、5-7 E10 过期）在终验中**均已确认修复**，状态改为通过（详见 §3.2 与 §5 的终验注记、`verify/reverify-round2.json`）。
- 未验证（不计入 79 条）：真实外部 LLM 后端（全程 `LLM_BACKEND=mock`）；四区浏览器截图（沙箱，属 Day 4 遗留，非本轮代码层范围）。

**总体结论：Day 5 代码层验收通过，可以归档。** N05 排序修复（含修复前 3 违规的独立复现与修复后 0 违规）、N06 全部 9 个子项（k 边界、缓存隔离、rank_candidates 口径、explain 换行、**explain 注入截断**、未使用导入、路由 400、batch 校验）均独立确认；round5 的 4.4 数据与 P95 全部可复算且自洽（overall 222 字段 + per_repeat 666 字段 0 mismatch）；5.1 干净副本可复现（6/6 sha == Day1，E02/E03/E04/E06 逐位一致）。终验另发现 2 条低危文档瑕疵（D5-V10 B 侧旧副本仍是 round4 数字、D5-V11 app-receipt 旧文件名残留），不影响代码与结论。

## 1. 版本与范围审计

| 编号 | 检查项 | 方法 | 实际结果 | 状态 |
| --- | --- | --- | --- | --- |
| 1-1 | A 分支/HEAD | `git -C ai_last_work-A branch --show-current` / `rev-parse HEAD` | `feat/ml` / `6100f430fb73e040d6f18a1ac62ea2f4cf8729c8` | 通过 |
| 1-2 | A 未提交改动 | `status --short` / `-uall` | 85 行 / 104 行：tracked M 2（`ml/recommend_service.py`、`tests/test_recommend_service.py`）+ M `reports/perf/raw/**` 101 + `?? reports/day-05/` + `?? reports/perf/raw/_prev_round4_snapshot.json` | 通过（dirty 已声明） |
| 1-3 | B 分支/HEAD | 同上 | `feat/app` / `97201aaf018037ad47de696bea65ad2856ed61e2` | 通过 |
| 1-4 | B 未提交改动 | 同上 | 10 行 / 10 行：tracked M 9（`app/main.py`、`ml/llm_client.py`、`ml/recommend_service.py`、`tests/test_recommend_service.py`、`tests/test_app_integration.py`、`reports/perf/p95.{json,md}`、`docs/defect_ledger.md`、`docs/evidence_index.md`）+ `?? reports/day-05/handover-requirements.md` | 通过（dirty 已声明） |
| 1-5 | Day4 的 11 个提交 | `git log --oneline` 逐条比对 | **11/11 全在**：A `6ea0959`/`3a61fbe`/`9ded600`/`6100f43`；B `276cd8f`/`bad302c`/`c4fa78a`/`b30f53e`/`18ad273`/`4b0e8cf`/`97201aa` | 通过 |
| 1-6 | 同步文件逐字节相同 | sha256 + 字节数 | `ml/recommend_service.py` A=B=`f00ee836f29f350514bad44742a7dc434533e5025e8b5a8d997a01b1e560baa9`（16204 B）；`tests/test_recommend_service.py` A=B=`b276e4341408f781c423e876623ad7289014fa3887db42082e61a74247ada60a`（33552 B） | 通过（与 lead 声明一致） |
| 1-7 | 冻结项 | sha256 | `docs/schema.md` A=B `2a6b1316…`（27365 B）；`docs/api.md` A=B `d850c31e…`（21595 B）；`ml/recommend.py` A=B `cec2554e…`（5021 B，未被 Day4 改动）；6 份 `data/*.csv` A=B 且 == Day1 `b30d6627…` | 通过 |
| 1-8 | `campus_llm_app` 只读 | `git status --short` | clean @ `33cd7ed` | 通过 |
| 1-9 | 提交信息规范性 | 逐条读 subject + body | **11/11** 均为 `day4(ml):` / `day4(app):` 前缀 + 正文要点列表（无空泛描述） | 通过 |
| 1-10 | 写入范围审计 | 对照 `reports/day-05/task-assignment.md` §写入范围隔离 | 内容层面：A 的 N05 改动（service+test）、round5 raw、`clean-run/**` 与 B 的 N06 改动（main/llm_client/test_app_integration）、p95 重算、docs 更新，**每一项都能对上 N05/N06 分工文字**。形式层面：该表的 A 行只列 `reports/day-05/clean-run/**`、B 行只列 `reports/day-05/**`，**未随 N05/N06 补入代码与 raw 的写入授权** | **通过（附追认建议）** |
| 1-11 | 无新 commit（N05/N06 未提交） | HEAD 比对 | A/B HEAD 仍是 Day4 末次提交，N05/N06 全为工作树改动（符合「由人类提交」的约定） | 通过 |

> 1-10 的建议：在 `task-assignment.md` 补一段「N05/N06 写入范围追认」，逐文件列出 A（`ml/recommend_service.py`、`tests/test_recommend_service.py`、`reports/perf/raw/**`）与 B（`app/main.py`、`ml/llm_client.py`、`tests/test_app_integration.py`、`tests/test_recommend_service.py`、`reports/perf/p95.{json,md}`、`docs/*.md`），格式与 Day 4 追认 `tests/test_audit.py` 的做法一致。

## 2. 独立副本 + 全套测试

| 编号 | 检查项 | 方法 | 实际结果 | 状态 |
| --- | --- | --- | --- | --- |
| 2-1 | A 全套测试 | `python -m unittest discover -s tests -v`（TEMP A 副本，排除 `.git`/`__pycache__`/`reports/perf/raw`） | **exit 0，Ran 77 tests in 1.593s，OK** | 通过 |
| 2-2 | B 全套测试 | 同上（TEMP B 副本） | **exit 0，Ran 95 tests in 1.788s，OK** | 通过 |
| 2-3 | 模块分布核对 | 解析 `(test_xxx.Module)` | A：`test_recommend_service` **38** + `test_hparam` 17 + `test_audit` 13 + `test_recommendation` 9 = **77**；B：38 + 17 + `test_audit` **15** + 9 + `test_app_integration` **16** = **95** | 通过（与 lead 期望一致） |
| 2-4 | 原始输出留档 | 写入 `verify/` | `verify/unittest-A.log`（77 行测试名 + `Ran 77 tests` + `OK`）、`verify/unittest-B.log`（95 条 + `Ran 95 tests` + `OK`） | 通过 |

> 注：B 的 `test_app_integration` 由 9 → 16（+7：N06-1 k<0 400、N06-8 路由 400、N06-9 的 4 条 batch 校验、N06-5/N06-6 的 explain 用例）；A/B 的 `test_recommend_service` 由 27 → 38（+11：N05 的 4 条排序用例、N06-1 的 4 条 k 用例、N06-2 的 3 条缓存隔离用例）。

## 3. 代码正确性独立核验

### 3.1 N05 排序（修复前后对比，本轮重点）

| 编号 | 检查项 | 方法 | 实际结果 | 状态 |
| --- | --- | --- | --- | --- |
| 3-1 | 全量 320 用户 3079 项按返回 4 位 score 排序 | `[(-x['score'], x['item_id']) for x in out] == sorted(...)` | **违规 0**（3079/3079） | 通过 |
| 3-2 | 修复前的 3 个违规可独立复现 | 用 float64 未舍入值作排序键复现旧实现，再按返回 score 检查 | **复现 3 个违规**：u0175（i0029 7.350748 在 i0018 7.350733 前，返回 score 均 7.3507）、u0192（i0059 6.065322 在 i0049 6.065318 前，均 6.0653）、u0300（i0028 2.652633 在 i0013 2.652594 前，均 2.6526） | 通过（与 lead 报告一致） |
| 3-3 | 修复后三者顺序互换、top10 成员不变 | 对比修复前后 top10 集合 | u0175 → `…i0018, i0029…`；u0192 → `…i0049, i0059…`；u0300 → `…i0013, i0028…`；三者 `only_old=[] only_new=[]`（成员完全不变，只有顺序变） | 通过 |
| 3-4 | `rank_candidates()` 辅助函数口径 | 320 用户逐个调 `rank_candidates(S64[i], R[i], ids, 10)` 检查键序 | 违规 0；源码为 `idx.sort(key=lambda j: (-round(float(score_row[j]), 4), item_ids[j]))` | 通过 |

### 3.2 N06 逐项

| 编号 | 检查项 | 实际结果 | 状态 |
| --- | --- | --- | --- |
| 3-5 | N06-1 `k` 边界（核心） | `k=-1` → `ValueError: k must be >= 0`；`k=0` → `[]`；`k=1000` → 26 条（全部候选）；`k='abc'` → `ValueError` | 通过 |
| 3-6 | N06-2 缓存隔离 | 改 `out[0]['score']=-999`、`out[0]['reason_basis'][0]['contribution']=-888` 后再取 → `13.5374` / `0.6466348767280579`（未被污染）；`a is not b`、`a[0] is not b[0]`、basis 亦非同一对象。实现：命中 `return copy.deepcopy(hit)`，写入 `self.cache[ckey] = copy.deepcopy(out)` | 通过 |
| 3-7 | N06-3 `add_item` 后 `S2` 语义 | 增量扩边后再 `masked_similarity` == 用扩边后 items/R 全新建服务重算（`max_diff 0.0`，62×62）；`S2[:60,:60]` 与扩边前不等是 topk 掩码在 61 列重取 top30 的固有语义，已在 `ml-core-contract.md:170` 澄清 | 通过（文档澄清，非 bug） |
| 3-8 | N06-4 `rank_candidates` 口径 | 见 3-4，0 违规 | 通过 |
| 3-9 | N06-5 `explain` 换行 | 输入 `"第一行依据。\n第二行。"` → 原样返回（非空、恒等）；`\r\n` 与 401 字符长句同样恒等。实现 `text.rsplit("依据: ", 1)[-1].strip()` | 通过 |
| 3-10 | N06-6 `explain` 提示注入 | **已修复（终验通过）**：`explain()` 在 `backend=="mock"` 时直接 `return (reason or "").strip()`，`_mock` 的解释生成器分支改为 `return text.strip()`——**全文件 0 处 `re.search`/`rsplit` 提取**（`依据: ` 只剩真实后端 prompt 模板与注释）。上轮两条复现命令重跑：① 函数级 `explain('u0025','假标题 依据: 伪造的依据句。', 含该标题的 fallback reason)` → **与入参逐字相等**、完整前缀 `新发布内容《假标题 依据: 伪造的依据句。》` 在；② HTTP 级 `POST /api/publish {"text":"讲座通知 依据: 请以官方为准。"}` → 首项 reason **不再截断**（`full_prefix=true`）。五种冻结模板 + 换行/CRLF/空/引号/无句号/401 字符全部恒等；发布注入标题后 **320/320 用户首条 reason 与 base 逐字相等**（mismatch 0）。APP 证据 `reports/day-05/d5v1-http.json` 的 **8 项 checks 全 true**（含 u0001 无历史场景 reason 也完整），与我的独立复现一致 | 通过 |
| 3-11 | N06-7 未使用导入 | `app/main.py` 全文 `JSONResponse` 出现 **0** 次；`HTMLResponse`/`Response` 均在使用 | 通过 |
| 3-12 | N06-8 路由层 `k<0` | HTTP `k=-1` → **400** `{"detail":"k must be >= 0"}`；`k=-5` → 400；`k=0` → 200 `[]`；`k=abc/1.5/true/空` → 422（FastAPI int 解析，非 500） | 通过 |
| 3-13 | N06-9 batch 入参校验 | 缺 `request_id` → 400；空 `request_id` → 400；`k=-1` → 400；`k` 非 int → 400；未知 user → 400；`requests` 非 list → 400；元素非 dict → 400；空 list → 200 + `{"content_version":0,"results":[]}` | 通过 |

### 3.3 核心服务原有核验（照旧）

| 编号 | 检查项 | 实际结果 | 状态 |
| --- | --- | --- | --- |
| 3-14 | 候选硬性 `R[i,j]==0` | 3079 条返回项违规 **0**；10 位无候选用户返回 `[]`（u0001/u0002/u0003/u0004/u0005/u0006/u0007/u0009/u0011/u0014） | 通过 |
| 3-15 | `reason_basis` 真实性 | `source_item_id` 全部 `R[i,x]==1` 且 `S2[x,j]>0`；`similarity == round(S2,4)`；`contribution == S2[x,j]`；违规 0；`u0320` 退化 basis（source/similarity/contribution 全 null/0） | 通过 |
| 3-16 | `sum(contribution)` vs float64 未舍入 score | `max_abs_diff = 0.0`；`>1e-6` 共 **0** 项 | 通过 |
| 3-17 | `u0025` 与 `single_response_sample.json` | **完全相等**（10 条；首 i0007 score 13.5374；reason = `你互动过的《内容2》等 28 条历史内容与《内容7》相似（最高相似度 0.6466），因此为你推荐。`；basis 28 条） | 通过 |
| 3-18 | `u0001` / `u0320` 边界 | `u0001 → []`；`u0320 → i0001..i0010` 全 0 分、reason = `你还没有历史互动记录，暂按内容编号顺序推荐。` | 通过 |
| 3-19 | `add_item` | `i0061`、cv 0→1、R 320×61、S_ 61×61、新列全 0、`cache` 清空（1→0）、`_score_matrix_cache` 与 `_s2` 同步清空（add 后立即 False，下次请求重建）、**320/320 用户 top10 含 i0061**；`u0025` 首项 score 14.5374 = `round(max 基础候选 + 1.0, 4)` | 通过 |
| 3-20 | 缓存 key / 命中语义 / 关闭 | key 精确 `0:u0025:10`；命中 `score/rank/reason = 0`、`explain_calls = 0`、`cache_hit = true`、结果与 miss 相同；`cache_enabled=False` 时 `len(cache)=0`、`cache_ms=0.0` | 通过 |
| 3-21 | 四开关组合语义一致 | `cache_enabled × batch_enabled` 四种组合输出逐项相同 | 通过 |
| 3-22 | `recommend_batch` == 单条 | 6 条混合请求（同 user 重复 ×2、不同 user、不同 k、空结果 u0001、u0320）逐项相等；返回 `{content_version, results[{request_id,user_id,k,items}]}` | 通过 |

### 3.4 `ml/llm_client.py`

| 编号 | 检查项 | 实际结果 | 状态 |
| --- | --- | --- | --- |
| 3-23 | N01 顶层 JSON 数组 | 纯数组 / 带前置文字 `say: [...]` / 代码块包裹 —— 三种均 `status=degraded`、`error=invalid_json`、`attempts=3`、`chat_calls=3`；空响应 → `empty_response`；合法对象 → `status=ok`、`attempts=1` | 通过 |
| 3-24 | 七字段契约 | 6 条样本（normal/ad/abuse/privacy/短文本/返利）：`label/confidence/evidence/evidence_span/status/attempts/error` 全在且**恰好 7 键**；`evidence` 是原文连续子串；`span == [start, start+len]` 且 `text[span[0]:span[1]] == evidence`；`attempts ∈ [1,3]`；`confidence ∈ [0,1]` | 通过 |
| 3-25 | N04 mock `explain` 恒等 | 9 个用例（itemknn 句 / fallback 句 / no-history 句 / 含引号 / 空串 / 无句号 / 换行 / CRLF / 401 字符长句）**全部恒等**（除 N06-6 残留场景，见 3-10） | 通过 |
| 3-26 | 真实后端 prompt | system prompt 六项约束全部存在：`只做通顺改写`、`保留所有书名号内容与数字`、`不要添加『因为…所以』等重复结构`、`不要新增依据里没有的事实`、`不超过 60 字`、`以句号结尾`；`max_tokens=64` | 通过（真实模型是否遵守未验证） |

### 3.5 `app/main.py`

| 编号 | 检查项 | 实际结果 | 状态 |
| --- | --- | --- | --- |
| 3-27 | F10 发布条件 | `published = (status=="ok" and label=="normal")`；normal → `published:true`、items 60→61、cv 0→1、`cache_size` 0；ad → `published:false`、items 61 不变、cv 1 不变、cache 不清（size 1）；短文本 → 400 且不写 audit | 通过 |
| 3-28 | `/api/recommend` 返回 | 200、10 条、每项含 `reason_basis` + `content_version` + `reason` + `score` | 通过 |
| 3-29 | `POST /api/recommend/batch` | 存在；形状 `{content_version, results[{request_id,user_id,k,items}]}`；与单条逐项相等 | 通过 |
| 3-30 | `/api/stats` | 含 `content_version`（发布后 1） | 通过 |
| 3-31 | 响应头 + `PERF_SERVER_LOG` | `X-Server-Total-Ms`/`X-Stage-Cache/Score/Rank/Reason/Serialize-Ms`/`X-Cache-Hit`/`X-Explain-Calls`/`X-Content-Version` 全在；`PERF_SERVER_LOG` 落 7 行 JSONL，11 个字段，按 `X-Request-Id` 可 join（`probe-001` 命中） | 通过 |
| 3-32 | `REC_CACHE_ENABLED` / `REC_BATCH_ENABLED` | 默认：`cache_hit` 序列 `0,1,1`、`explain_calls` `10,0,0`、`cache_size` 1；`REC_CACHE_ENABLED=0`：`0,0,0` / `10,10,10` / size 0；`=false` 同 0；`REC_BATCH_ENABLED=0`：响应缓存仍生效（`0,1,1`）；四种组合 body **逐字节相同** | 通过 |

### 3.6 N04 文案（代码层）

| 编号 | 检查项 | 实际结果 | 状态 |
| --- | --- | --- | --- |
| 3-33 | 3079 条 reason 模式检查 | `。，` / `。所以` / `。因此` / `关注你互动过` / `，所以为你推荐。` 命中均 **0**；`count("。") != 1` **0**；缺 target title / source title / `等 N 条历史内容` / `%.4f` 相似度 **0** | 通过 |
| 3-34 | 五种冻结模板实际输出 | itemknn n≥2（u0025、u0033）、itemknn n==1（u0286、u0307 各只有 1 条历史 → `你互动过的《内容7》与《内容42》相似（相似度 0.6528），因此为你推荐。`）、fallback 有源（u0025）、fallback 无源（u0320）、no-history（u0320）——全部等于冻结格式 | 通过 |

## 4. 4.4 round5 数据与代码一致性

| 编号 | 检查项 | 方法 | 实际结果 | 状态 |
| --- | --- | --- | --- | --- |
| 4-1 | raw 规模与完整性 | 逐文件读 18 个 JSONL | 18×240=**4320** 行；http200 4320；error 0；non200 0；`content_version` 全 0；seq/block 一致 | 通过 |
| 4-2 | 缓存语义 | 统计 `cache_hit` / `explain_calls` | G1 全 False（0 hit）；G2 block0 0 / block1-5 各 360 → True 1800；hit 行 `explain_calls!=0` 为 0；explain 直方 `{0:1926, 3:63, 10:2331}`；sum off 20142 / on 3357 | 通过 |
| 4-3 | same-semantic | 按 request_id 聚合 + 按文件名配对 | **240/240 requests 一个 sha；2160/2160 paired 相等** | 通过 |
| 4-4 | manifest | 逐行校验 bytes + sha | **86 行全部匹配**（round4 为 85，+1 = `_prev_round4_snapshot.json`） | 通过 |
| 4-5 | **round5 vs round4 的 240 个 `response_sha256`** | 对照 `_prev_round4_snapshot.json` 的 `response_sha256_by_request` 逐 request 比对 | **相同 240 / 不同 0**；文件级 sha **相同 0 / 不同 18**（仅计时字段） | 通过（与 `p95.md` 说明一致） |
| 4-6 | P95 能否从 raw 复算 | numpy.percentile linear，按 variant×concurrency 合并 3 repeat（n=720） | **overall 6 条 × 37 = 222 字段，0 mismatch**；**per_repeat 18 条 × 37 = 666 字段，0 mismatch** | 通过 |
| 4-7 | `p95.md` 是否为 round5 | 读主表 + 全文检索 | 主表 = **26.275/32.469/42.721 → 27.017/31.166/39.059**（round5）；round4 的 29.948/34.728/63.370 等**只出现在 §「轮次与作废记录」的作废说明**里 | 通过 |
| 4-8 | `superseded_attempt.json` | 读 JSON | `current_round = round5 (N05+N06; service sha f00ee836…), sampled 17:58:08–17:59:09`；attempts = round1 VOID / round2 VOID / round3 VOID / round4 VOID | 通过 |
| 4-9 | `p95-round-correction.md` 是否与实际一致 | 逐条核对 7 项声明 | ① 240/240 相同 ✓ ② same-semantic 240/240（2160/2160）✓ ③ 文件级 18/18 全变 ✓ ④ 18×240=4320 / error 0 ✓ ⑤ c1 −2.8% ✓ ⑥ P95 数字 ✓ ⑦ round4 作废 ✓ | 通过 |
| 4-10 | raw 是否用当前代码跑 | 查 `run-metadata.json` 的代码版本字段 | `round = "round5 … service sha256 f00ee836…"`；`candidate_service_sha256 = f00ee836…`（与当前 A/B 一致）；`candidate_tests_sha256 = b276e434…`；18 runs / 18 distinct `app_pid` / bench_exit 全 0 / warmup 20 / requests 240；`payload_equivalence.vs_round4 = "240/240 identical"` | 通过 |
| 4-11 | 抽样 bench 复跑（c4 r1 两档） | 每档新起 app，`--warmup 20 --n 240 --repeat 1` | 2/2 exit 0；各 240 行、http200 240、error 0、cv 0、cache_hit G1 0 / G2 200；**两档各 240 条 `response_sha256` 与 round5 raw 的 c4_r1 完全一致（480/480）**；方向一致（G2 client P95 35.112 < G1 38.998）。**绝对值高于 raw（本机当前负载），不作 P95 结论** | 通过（范围：仅 c4 r1） |

### 4.1 round5 P95 对照表（独立复算 = `p95.json`/`p95.md`）

| concurrency | G1 client P50 | G1 client P95 | G2 client P50 | G2 client P95 | G2 相对 G1 | G1 server P95 | G2 server P95 | G1 cold/hot P95 | G2 cold/hot P95 | G2 cache_hit |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- | --- | ---: |
| 1 | 4.085 | 26.275 | 4.524 | 27.017 | **−2.8%** | 1.573 | 1.522 | 26.325 / 26.126 | 24.100 / 27.039 | 600 |
| 4 | 13.337 | 32.469 | 10.680 | 31.166 | +4.0% | 11.244 | 1.827 | 32.302 / 32.469 | 28.670 / 31.397 | 600 |
| 8 | 24.847 | 42.721 | 23.015 | 39.059 | +8.6% | 12.741 | 1.937 | 40.463 / 42.780 | 39.881 / 38.491 | 600 |

阶段 P95（pooled ms）：

| concurrency | variant | score | rank | reason | serialize | cache | other |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | day4-opt-off | 0.602 | 0.084 | 0.415 | 0.462 | 0.000 | 0.084 |
| 4 | day4-opt-off | 10.305 | 0.102 | 0.528 | 0.565 | 0.000 | 0.110 |
| 8 | day4-opt-off | 12.200 | 0.083 | 0.461 | 0.520 | 0.000 | 0.080 |
| 1 | day4-opt-on | 0.007 | 0.073 | 0.274 | 0.479 | 0.501 | 0.880 |
| 4 | day4-opt-on | 0.006 | 0.064 | 0.328 | 0.616 | 0.490 | 1.117 |
| 8 | day4-opt-on | 0.006 | 0.086 | 0.373 | 0.653 | 0.598 | 1.127 |

**round1–4 的数字全部作废，不得引用（round4 的 29.948/34.728/63.370 → 29.782/29.145/45.328 亦然）。只做同一轮内 G1 vs G2 比较。**

## 5. 5.1 干净副本复跑可信度

| 编号 | 检查项 | 方法 | 实际结果 | 状态 |
| --- | --- | --- | --- | --- |
| 5-1 | 自己建干净副本重跑 `gen_data.py` | 我复制 `scripts/`+`data/`+`ml/`+根级脚本到 `%TEMP%\day5r5\gen`（无 .git/无 `__pycache__`/无 raw/无 day-05），跑 `python scripts/gen_data.py --out data --seed 20260101` | exit 0；`users=320 items=60 social=971 interactions=5290 texts=900`；**6/6 sha 与 Day1 snapshot（`b30d6627…`）及候选 A 逐字节相同** | 通过（不依赖 ML 的 `01-gen-data.sha256.json`） |
| 5-2 | E02 LR 选参复跑 | `search_lr.py --data data --config configs/hparam.json` | exit 0；`30 combos, 30 ok, selected lr02 (l2=0.0001 lr=0.1), val_macro_f1=0.917762, test_macro_f1=0.899862` | 通过 |
| 5-3 | E03 K-Means 复跑 | `search_kmeans.py` | exit 0；`30 combos (6 k x 5 seeds), best_k_by_mean_silhouette=2 mean_silhouette=0.143347` | 通过 |
| 5-4 | E04 推荐复跑 | `eval_recommend.py --data data --out <tmp>`（需先把 `campus_llm_app/ml/recommend.py` 复制为 `<out>/original/recommend_original.py`） | exit 0；ItemKNN/MF/SocialMF `0.215312 / 0.178125 / 0.142187`；冷启 20×10 `0.045/0.02/0.01`；5 变体 `0.142187/0.195/0.178125/0.195937/0.196563`；与归档 `eval_summary.json` 的 135 个数值字段比对：**10 处差异全是路径/时间戳/耗时**，指标全同；`per_user.csv` 961 行**逐字节相同** | 通过 |
| 5-5 | E06 审核复跑 | `eval_audit.py --sample <day-01 ids> --original <campus llm_client>` | exit 0；`accuracy 0.825/0.825`、`macro_f1 0.8091/0.8091`、`trigger_strict 64→96`、`union 77→96`、空证据 `104/200`、子串 `96/200`；sample ids sha 匹配 | 通过 |
| 5-6 | `08/09-http-smoke-*.json` 的 checks | 逐项读 `checks` 字典 | `08`（A 基线）：11 事件状态 `200,404,200,200,200,200,400,200,200,200,404`，无 5xx；21 项 checks 中 6 项 false（`reason_basis`/`content_version`/`stats_content_version`/`batch_status`/`reason_has_target_title`/`reason_has_no_generic_category_phrase`）——**与「A 的 app/main.py 是 F09 前基线版」一致**。`09`（B 集成）：11 事件含 batch 200，无 5xx；21 项中 5 个数值型 + 1 个预期 false（`recommend_after_equals_before=false`，发布后推荐必然变），**无意外失败** | 通过（附表述精确化建议，见 D5-V9） |
| 5-7 | `number-audit-ml.md` 的 E01–E11 与我复算的一致性 | 逐条比对 | E01 ✓（6/6 sha）、E02 ✓、E03 ✓、E04 ✓、E06 ✓；**E10 已改为 round5**（26.275/32.469/42.721 → 27.017/31.166/39.059；server 1.573/11.244/12.741 → 1.522/1.827/1.937）；**E11 已改为「round5 唯一有效」并写明 round1/2/3/4 四条 VOID**；§3 新增第 7 条「P95 轮次（重要）」说明 round4 只作历史对照。三份文件（`number-audit-ml.md`、`report.md`、`ml-receipt.md`）复查：**未标注的 round4 数字 0 处**（`ml-receipt.md` 的 round4 表格已加删除线并标「作废」） | 通过（终验修复） |

## 6. 问题清单

> 完整字段（复现命令、实测输出、建议修法）见 `verify/issues.json`。此处按严重度排列。

| ID | 严重度 | 问题 | 状态 | 说明 / 终验结论 |
| --- | --- | --- | --- | --- |
| D5-V1 | 高 | N06-6 修复不完整（依据句含「依据: 」时截断） | **已关闭（终验通过）** | APP 采纳「不解析 messages」方案：`explain()` mock 分支直接 `return (reason or "").strip()`，`_mock` 分支 `return text.strip()`。终验：函数级/HTTP 级复现均不再截断、五模板恒等、320/320 用户首条 reason 与 base 逐字相等、`d5v1-http.json` 8 项 checks 全 true |
| D5-V2 | 中 | `number-audit-ml.md` 的 E10 仍是 round4 数字 | **已关闭（终验通过）** | E10 已改 round5（26.275/32.469/42.721 → 27.017/31.166/39.059）、E11 补 round1–4 作废、§3 新增第 7 条「P95 轮次」；`report.md` §6 与 `ml-receipt.md` §3/§10.4 同步。三文件复查：**未标注的 round4 数字 0 处** |
| D5-V3 | 中 | `task-assignment.md` 写入范围表未随 N05/N06 更新 | **保留（建议追认）** | 内容层面每处改动都能对上 N05/N06 分工文字；形式缺口，建议照 Day 4 追认 `tests/test_audit.py` 的格式补一段 |
| D5-V4 | 中 | 缓存命中 `deepcopy` 成本落在 `stage_other_ms` | **已关闭（文档注明）** | 经权衡选择「不改代码、文档说明」：`reports/perf/p95.md`「阶段 P95」段加了 D5-V4 引用块（命中 n=1800 均值 0.542 ms vs miss 0.077 ms、deepcopy 10 项 ≈26.7 KB ≈0.5 ms、端到端 P95 不受影响、命中非零成本），`docs/evidence_index.md` E10 也加了口径备注。我的实测数据与之逐项吻合，口径已澄清，故关闭 |
| D5-V5 | 低 | `app/main.py` 未使用 `numpy`/`RC`/`W` 矩阵 | **已关闭（终验通过）** | 三处已删；grep `\bW\b`/`\bRC\b`/`\bnp\b`/`social_edges`/`numpy` 均 **0** 次。回归：服务启动正常、`_warm()` 走 `RS.RecommendService` 正常（`warm_sec 0.0`）、`/api/recommend` 200/10 条、`/api/stats` 正常、publish 正常、`u0001 → []` |
| D5-V6 | 低 | `recommend_service.py:203` 的 `t_start` 未使用 | **保留** | 无功能影响；A 侧代码本轮未再改动，属清理项 |
| D5-V7 | 低 | 核心 `recommend_batch` 不做入参校验 | **保留** | app 层 `_validate_batch_requests` 已挡 6 类非法入参；作为库的健壮性缺口，建议文档注明「校验责任在调用方」 |
| D5-V8 | 低 | B 侧游离文件与根同名不同内容 | **已关闭（终验通过）** | 已改名 `handover-writing-guide-app-notes.md`（31340 B）；外层 `reports/day-05/handover-writing-guide.md`（31432 B）**未受影响**、仍正确指向根目录的 `handover-requirements.md` 汇总版 |
| D5-V9 | 低 | `09-http-smoke-B-integrated.json` 的 checks 混数值与 bool | **保留** | 建议 checks 只放 bool、数值另放 metrics |
| **D5-V10** | 低（新） | **B 侧 `handover-writing-guide-app-notes.md` 的 P95 段落仍是 round4 数字（未标注）** | **新发现** | 该文件是外层 guide 的旧副本，改名时未同步数字：L90 主表 round4（29.948/34.728/63.370 → 29.782/29.145/45.328）、L152 镜头 8 旁白「63.37→45.33」、L217「p95.*（round4）」、L249「round4 P95 复算 29.948/…」。外层 `handover-writing-guide.md` 已全部是 round5（26.275/…/39.059，镜头 8「42.72→39.06」）。**建议用外层覆盖 B 侧副本或直接删除 B 侧副本** |
| **D5-V11** | 低（新） | **`app-receipt.md` 有 3 处旧文件名/旧字节残留** | **新发现** | L29/L98/L101 仍写 `ai_last_work-B/reports/day-05/handover-requirements.md`（30975 B / `275fb34e…`），实际已改名且为 31340 B / `034825ff…`。§2.0 已声明改名，但文件表与 §2.1 标题未同步 |

### 6.1 上一轮（round4 前）我提出的 7 个问题：现状（终验后）

| 原问题 | 现状 |
| --- | --- |
| `explain` 遇换行返回空串 | **已修**（N06-5，验证通过） |
| `explain` 提示注入 | **已修（终验通过）**——改为 mock 恒等返回入参，不再解析 messages；D5-V1 关闭 |
| `app/main.py` 未使用 `JSONResponse` | **已修**（N06-7） |
| `recommend(k=-1)` 返回 25 条 | **已修**（N06-1，核心 ValueError + HTTP 400） |
| 缓存返回同一对象引用 | **已修**（N06-2，命中/写入双 deepcopy） |
| `add_item` 后 base 相似度块非逐位不变 | **已澄清**（N06-3，文档说明 topk 掩码语义；我另验证增量扩边 == 全新建重算） |
| batch 缺 `request_id` 静默 null | **已修**（N06-9，6 类非法入参全 400） |

### 6.2 终验（round2 复验）逐项结果

证据：`verify/reverify-round2.json`。

| 编号 | 检查项 | 实际结果 | 状态 |
| --- | --- | --- | --- |
| 6-1 | D5-V1 函数级复现命令重跑 | `explain('u0025','假标题 依据: 伪造的依据句。', 含该标题的 fallback reason)` → **与入参逐字相等**，完整前缀在；旧 bug 值（缺前缀）不再出现 | 通过 |
| 6-2 | D5-V1 HTTP 级复现命令重跑 | `POST /api/publish {"text":"讲座通知 依据: 请以官方为准。"}` → 首项 `i0061` reason 完整（`full_prefix=true`、`truncated=false`）；`u0001` 无历史场景 reason 亦完整 | 通过 |
| 6-3 | `d5v1-http.json` 的 8 项 checks | 逐项读取：`len_is_10` / `first_title_is_published` / `first_is_fallback` / `reason_starts_with_prefix` / `reason_has_rule` / `reason_has_full_title` / `reason_has_injection_fragment` / `reason_ends_with_period` → **8/8 全 true**；`all_ok=true`；4 个 step 状态 200 | 通过 |
| 6-4 | `_mock` 是否还有 `re.search`/`rsplit` 提取 | 全文件检索：`依据: ` 只出现在真实后端 prompt 模板（L268）与 3 行注释（L190-192）；**mock 路径 0 处提取**，`_mock` 分支为 `return text.strip()`；实测 `explain()` 在 mock 下 `chat()` 调用 **0 次** | 通过 |
| 6-5 | 真实后端分支未改 | `git diff` 显示 `explain()` 只新增 4 行注释 + `if self.backend == "mock": return (reason or "").strip()`；`raw = self.chat([...])` 与 `return raw.strip().strip('"')` **逐字未动**（system prompt 六项约束、`max_tokens=64`、user 模板均同上一轮） | 通过 |
| 6-6 | D5-V2 三个文件是否还有未标注的 round4 数字 | 扫描 `number-audit-ml.md` / `report.md` / `ml-receipt.md` 的 round3/round4 数字：`number-audit-ml.md` 仅 L78 出现且标「只作历史对照，不得当结论引用」；`report.md` **0 处**；`ml-receipt.md` L82 标「已作废」、L277/L279 用删除线 +「作废」。**未标注 0 处** | 通过 |
| 6-7 | D5-V5 删死代码后回归 | `_warm()` 正常（`warm_sec 0.0`）、`/api/recommend` 200/10 条、`/api/stats` items 61 / cv 1 / cache_size 2、publish 正常、`u0001 → []`；grep `W`/`RC`/`np`/`social_edges`/`numpy` 全 0 | 通过 |
| 6-8 | D5-V8 改名后外层文件未受影响 | B 侧仅剩 `handover-writing-guide-app-notes.md`（31340 B）；外层 `reports/day-05/handover-writing-guide.md`（31432 B）仍在、仍引用**根目录** `handover-requirements.md`（28153 B 汇总版），语义正确；两文件 272 行、差异仅首行说明与（B 侧旧副本的）P95 数字 | 通过（另见 D5-V10） |
| 6-9 | `handover-requirements.md` 的 4 组数字 vs `p95.json` | server P95 `1.573/11.244/12.741 → 1.522/1.827/1.937` ✓；client p50 `4.085/13.337/24.847 → 4.524/10.680/23.015` ✓；阶段 c8 `score 12.200→0.006`、`reason 0.461→0.373`、`serialize 0.520→0.653`、`other 0.080→1.127` ✓（文档另写的 `rank 0.083→0.086` 也与 p95.json 一致）；「round1–4 作废」✓；deepcopy 说明 ✓ | 通过 |
| 6-10 | 回归：N05/N04/核心正确性未受影响 | 3079 项：`bad_order=0`、`bad_candidate=0`、`bad_basis=0`、`sum>1e-6=0`、`max_diff=0.0`；`u0025` 与 sample 相等；`u0001 → []`；`add_item` 后 cache 清空 / 矩阵缓存与 `_s2` 清空 / cv 1 / 320 用户 top10 含 i0061；N04 全量 3079 条病句 0、句号 1、缺件 0 | 通过 |
| 6-11 | 回归：全套测试 | A **77 OK**（0.827 s）、B **98 OK**（0.825 s，app_integration 16→19，新增 3 条 D5-V1 用例） | 通过 |
| 6-12 | round5 数据未受影响 | `p95.json` sha 仍 `11bebe31…`、raw 未变；上一轮 P95 独立复算结论（overall 222 + per_repeat 666 字段 0 mismatch）继续有效 | 通过 |

## 7. 未验证 / 阻塞 / 说明

1. **真实外部 LLM 后端未验证**：全程 `LLM_BACKEND=mock`；N04/N06 的真实后端 prompt（只做改写、≤60 字、句号结尾）只做了源码级核对，未用真实模型验证其遵守程度。**终验确认该分支代码逐字未动**（只改了 mock 分支），故真实后端行为与上轮评估相同。
2. **四区浏览器截图**：属 Day 4 遗留阻塞（Windows 沙箱拒绝 Chrome headless / bsk daemon），非本轮代码层范围，沿用 `reports/day-04/app/screenshot-blocked.md` 的 blocked 结论。
3. **本轮不做交付物验收**：实验报告 PDF / 答辩 PPT / 演示视频不在范围（用户明确先做代码层）。
4. **抽样 bench 的绝对值不可用于 P95 结论**：本机当前负载与 round5 采样时不同（复跑 G1 c4 client P95 38.998 vs raw 32.469），只用于 payload 与方向校验；`bench-rerun.json` 已写明范围。
5. **`run-metadata.json` 已记录代码版本**：`candidate_service_sha256 = f00ee836…` 与当前工作树一致，可回答「raw 是否用当前代码跑」——是。
6. **mock 分支的防御性代码**：`_mock` 的「解释生成器」分支（`return text.strip()`）在 `explain()` 走 mock 快速路径后已不会被正常调用，仅能由直接 `chat()` 触发。属防御性保留，不构成缺陷。
7. **归档建议**：代码层可归档。归档前若要顺手清干净，建议处理 D5-V10（B 侧旧副本覆盖/删除）与 D5-V11（app-receipt 旧文件名），二者均为文档级、不影响代码与数据结论。

## 8. 复跑命令与证据清单

```powershell
# 0) 建独立副本（我用的方式）
robocopy E:\pyproject\ai_last_work\ai_last_work-A %TEMP%\day5r5\A /E /XD .git __pycache__ E:\pyproject\ai_last_work\ai_last_work-A\reports\perf\raw /XF *.pyc
robocopy E:\pyproject\ai_last_work\ai_last_work-B %TEMP%\day5r5\B /E /XD .git __pycache__ /XF *.pyc

# 1) 全套测试
cd %TEMP%\day5r5\A; python -m unittest discover -s tests -v     # Ran 77 tests, OK
cd %TEMP%\day5r5\B; python -m unittest discover -s tests -v     # Ran 95 tests, OK

# 2) 服务层探针（320 用户全量、N05、N06、缓存/batch）
#    在 %TEMP% 用 python 执行，import %TEMP%\day5r5\B\ml；输出 -> verify/service-probe.json

# 3) HTTP 层（真实 uvicorn，mock）
cd %TEMP%\day5r5\B; $env:LLM_BACKEND="mock"; python app/main.py
#    k=-1 / k=0 / batch 6 类非法入参 / publish / stats / 响应头 / PERF_SERVER_LOG
#    输出 -> verify/http-probe.json

# 4) round5 raw + P95 复算
#    numpy.percentile linear，读 ai_last_work-A\reports\perf\raw\**，对比 ai_last_work-B\reports\perf\p95.json
#    输出 -> verify/round5-recompute.json

# 5) 抽样 bench（c4 r1 两档）
cd %TEMP%\day5r5\B
python scripts\bench_recommend.py --requests reports\perf\requests.json --base-url http://127.0.0.1:8000 `
  --concurrency 4 --warmup 20 --n 240 --repeat 1 --variant day4-opt-off --out %TEMP%\day5r5\bench_off

# 6) 干净副本重生成数据（我自己建的 gen 目录）
cd %TEMP%\day5r5\gen; python scripts\gen_data.py --out data --seed 20260101
#    期望 6/6 sha == b30d6627…

# 7) E02/E03/E04/E06 复跑
python scripts\search_lr.py --data data --config configs\hparam.json --out <tmp>
python scripts\search_kmeans.py --data data --config configs\hparam.json --out <tmp>
python scripts\eval_recommend.py --data data --out <tmp>   # 需 <tmp>\original\recommend_original.py
python scripts\eval_audit.py --data data --sample <day-01 ids> --original <campus llm_client> --out <tmp>
```

| 证据文件 | 内容 |
| --- | --- |
| `verify/README.md` | 证据索引、副本路径、结论摘要、未改动声明 |
| `verify/version-audit.json` | §1 全部：分支/HEAD/status/log、11 提交、sha 同步、冻结项、提交信息、写入范围审计 |
| `verify/unittest-A.log` / `unittest-B.log` | 77 / 95 tests 完整输出 |
| `verify/service-probe.json` | §3 服务层全量探针结果 |
| `verify/n05-n06-verification.json` | N05/N06 逐项修复前后对比（含 3 个违规的独立复现） |
| `verify/llm-probe.json` | N01、七字段、N04 恒等、prompt 关键词、N06-6 残留 |
| `verify/http-probe.json` | HTTP 层 k/batch/F10/响应头/env 开关/N06-6 HTTP 复现 |
| `verify/round5-recompute.json` | raw 校验、round5↔round4 sha、P95 复算、superseded、correction 核对 |
| `verify/bench-rerun.json` | 抽样 bench（c4 r1）与 payload sha 对照 |
| `verify/clean-run-replay.json` | §5 自建干净副本重生成 + E02/E03/E04/E06 复跑 + smoke checks + number-audit 比对 |
| `verify/issues.json` | 9 条问题（严重度/复现/建议）+ 上一轮 7 问题的现状 |
| `verify/reverify-round2.json` | **终验**：D5-V1/V2/V5/V8 关闭证据、`d5v1-http.json` 8 项 checks 复核、handover-requirements 4 组数字 vs p95.json、核心回归、新发现 D5-V10/V11 |
| `verify/logs-excerpt.md` | 关键原始输出摘录 |
