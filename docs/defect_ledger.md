# 缺陷台账（Day 4 更新）

日期：2026-12-19 · 维护：Application Engineer · 依据：`docs/baseline-audit.md`（F01–F10 原版记录）、
`reports/day-02/verification-report.md`、`reports/day-03/verification-report.md` 及 Day 4 4.1–4.3 产物。

状态词：**已修复·已独立验证（通过）** / **已修复·待独立验证** / **已核实·已说明** / **未验证**。
未做独立验证的，只写「执行完成，待独立验证」，不写「通过」。

## 1. F01–F10 实际状态

| 编号 | 位置 | 原版问题（一句话） | 当前状态 | 归口与证据 |
| --- | --- | --- | --- | --- |
| F01 | `scripts/gen_data.py:54-89` | 注释 8% 冷启动；实测原始 10/320、训练集 20/320；`is_noise` 264 条随机标记未绑定分支 | **已核实·已说明**（原数据不改；双口径写清） | A / Day2：`docs/data_sheet.md` §4、`reports/label_agreement/data_quality_profile.json`、`reports/day-02/verification-report.md` |
| F02 | `scripts/gen_data.py:93-124` | `label_source=groupB` 76 条不是第二标注；单列 label 无法直接算双人 κ | **已核实·已说明**（另有来源注明的 κ 0.985677，不是双人盲标） | A / Day2：`docs/data_sheet.md` §4.2、`reports/label_agreement/label_agreement.{json,md}`、`reports/day-02/README.md` |
| F03 | `scripts/gen_data.py:147-148` | `is_weekend` 实际是 `hour>=18` 晚间标志（1333 vs 实际周末 1481）；D4=D1 派生 | **已核实·已说明**；另存 `data_variants/context_evening.csv` 不覆盖原表 | A / Day2：`docs/data_sheet.md` §6、`data_variants/README.md`；原 CSV 未改 |
| F04 | `ml/data.py:42-52` | docstring 说词袋+二元；实际字符计数（AA→2.0），返回 4 元组 | **已核实·已说明**（按字符级计数口径写清） | A / Day2：`docs/data_sheet.md`、`docs/schema.md` §5 F04 段 |
| F05 | `ml/supervised.py:21-42` | 权重梯度用样本和、偏置用均值（差 4 倍） | **已修复·已独立验证（通过）**：权重改均值，新增 loss/loss_history | A / Day2：`ml/supervised.py`、`tests/test_hparam.py`（先红 5 FAIL+2 ERROR → 修后 17 tests OK）、`reports/day-02/verification-report.md` 2.2 |
| F06 | `ml/cluster.py:5-21,44-47` | 首轮全零即早退，k=1 质心 0（应 3）；`choose_k` 同 k 重复拟合 | **已修复·已独立验证（通过）**：`labels=-1` 初始化、单次拟合复用 | A / Day2：`ml/cluster.py`、`tests/test_hparam.py`、`reports/day-02/verification-report.md` 2.2 |
| F07 | `ml/recommend.py:44-61,68-96` | MF 只遍历正反馈；SocialMF 把 `P_i−P_j` 差加反（越拉越远） | **已修复·已独立验证（通过）**：修符号（+4−2），5 个受控变体 | A / Day3：`ml/recommend.py`、`tests/test_recommendation.py`（先红 2 FAIL → 9 tests OK）、`reports/rec/variants/summary.md`、`reports/day-03/verification-report.md` 3.3 |
| F08 | `ml/llm_client.py:40-48,89-102` | 非 normal 证据取 `text[:12]` 截断；解析失败只 `normal/0.0` 不重试；无枚举/置信度校验 | **已修复·已独立验证（通过）**（Day2）：audit-result v1 七字段、evidence_span、有界重试 3 次、离线降级 7 错误码 | B / Day2：`ml/llm_client.py`、`tests/test_audit.py`、`reports/llm/day-02/**`、`reports/day-02/verification-report.md` 2.4–2.5；Day3 3.4 复测：`reports/llm/day-03/summary.md`（strict 触发覆盖 64/96→96/96） |
| F09 | `app/main.py:68-89` | `R[i,j] > 0` 保留已交互（应 `==0`）；理由类别通用句、无依据 | **已修复·待独立验证**（Day4 4.1 核心 + 4.3 接路由）：候选只 `R[i,j]==0`；每项带真实 `reason_basis`（source/similarity/contribution） | A / Day4：`ml/recommend_service.py`（B 已同步只读副本）、`tests/test_recommend_service.py`；B / Day4：`app/main.py`、`tests/test_app_integration.py`、`reports/day-04/app/**` |
| F10 | `app/main.py:57-65` | `published:true` 只追加 audit；候选仍 60、评分矩阵/缓存未变 | **已修复·待独立验证**（Day4 4.3）：仅 `status=="ok" and label=="normal"` 的发布 `add_item` → `dynamic_items+1`、`content_version+1`、`cache.clear()`；拦截/降级不 bump/不失效 | B / Day4：`app/main.py` 4.3、`tests/test_app_integration.py`、`reports/day-04/app/**` |

## 2. 本轮新发现（未列入 F01–F10，临时编号 N01–N04）

| 编号 | 位置 | 现象（修复前） | 修复 | 证据 |
| --- | --- | --- | --- | --- |
| N01 | `ml/llm_client.py` `moderate`（Day2 版 `s.index("{")..rindex("}")` 切片） | 顶层 JSON 数组 `[{"label":"normal","confidence":0.5,"evidence":""}]` 被切成对象 → 当 `status:"ok"` 返回（应 `invalid_json`，3 次后降级） | Day4 新增 `_parse_json_reply`（`ml/llm_client.py:140`）先 `json.loads` 整段；顶层 list 交 `_validate_candidate` 判 `invalid_json`；新增 2 条 `tests/test_audit.py` 用例 | `tests/test_audit.py`（`test_top_level_json_array_is_invalid_json*`）；`python -m unittest tests.test_audit -v` → Ran 15 OK |
| N02 | `ml/recommend_service.py` `batch_enabled=True` 原实现（`self.R[i] @ S2` 行点积） | 4.4 采样发现：与 G1 `rec.score(self.R)` full-gemm 在 u0225 的 i0051 差 1 ulp（3.980149984 vs 3.980150223 → round 3.9801 vs 3.9802），G1/G2 `response_sha256` 234/240（6 request） | ML 改 `batch_enabled=True` 为按 content_version 缓存整张 `rec.score(self.R)` 矩阵（`_score_matrix_cache`），位级一致；重同步 sha `2ae22e73…`；新增 2 tests（`test_u0225_score_same_for_all_switch_combinations`、`test_batch_enabled_uses_score_matrix_cache_for_unique_users`） | 重采样后 APP 复算 same-semantic **240/240 requests / 2160/2160 paired**；`reports/perf/p95.md` §same-semantic；`reports/day-04/app/p95-recompute-check.json` |
| N03 | `ml/recommend_service.py` 的 `contribution`/`score` 累加（float32） | V1 裁决：`docs/api.md` §3.4 要求 `sum(contribution)` 与未舍入 `score` 差 ≤1e-6；float32 累加在部分候选上超出该容差（3079 项中曾出现超限） | ML 改为 **float64 精确累加**（`R64 @ S2_64`）：3079 项 `sum(contribution)` vs `score` **max diff = 0.0**，top10 顺序 320/320 不变，u0025 样本仍完全相等；重同步 sha `f910ed8b…`、`tests/test_recommend_service.py` `60cc3b26…`（26 tests） | `tests/test_recommend_service.py::test_all_users_top10_contribution_sum_within_1e6`（3079 项 0 违规）、`test_g1_g2_paths_byte_identical_for_all_requests`；B 全套 `Ran 75 tests OK`（`reports/day-04/app/unittest.log`）；round3 raw 复算 same-semantic 240/240 |
| N04 | `ml/llm_client.py` mock `explain` 模板（原 `因为你关注{依据}，所以为你推荐。`） + `ml/recommend_service.py` 的 `_reason_itemknn` 依据句 | Day4 HTTP 实际返回：`因为你关注你互动过的《内容2》等 28 条历史内容与它相似（最高相似度 0.6466），支持这条推荐。，所以为你推荐。`（重复标点、语义重复、未点出被推荐目标） | B：`_mock` 的「解释生成器」分支保留 `依据: (.+)$` 提取但**直接返回依据句**（mock 下 `explain` 恒等）；真实后端 prompt 改为只做通顺改写、保留书名号/数字、不添加「因为…所以」、不新增事实、≤60 字、句号结尾。A：重写 5 类冻结文案（含 `{target_title}`、`因此为你推荐。` 等）。`make_samples.py` + 两个样例重生成；`tests/test_app_integration.py` 新增断言（无「。，」「。所以」「关注你互动过」、`reason.count("。")==1`、含 source_title/similarity/target_title、mock explain 恒等、publish fallback reason clean） | B 全套 `Ran 77 tests in 0.495s OK`（`reports/day-04/app/unittest.log`）；`n04-http.json`：S04/S08 `all_reason_clean_n04=true`；`single_response_sample.json` u0025 逐字等于 service（样本 sha 见 `docs/evidence_index.md` E08b）；**已修复·待独立验证** |

## 3. 未验证 / 不计为结论

- 真实外部 LLM 后端：始终 `LLM_BACKEND=mock`；未做真实网络（Day2 起即标注未验证）。
- 浏览器/页面截图：见 `reports/day-04/app/` 的 HTTP 记录与截图证据（若缺，在该目录如实记 blocked）。
- 4.4 的 P95 数字：已由 APP 从 ML **round4（N04+float64）** raw 复算（`reports/perf/p95.md`、`p95.json`，待独立验证）；round1/round2/round3 的 raw 与其 P95 均**作废**，不得引用。未独立验收前不写「通过」。
- 教师原版 G0 只有参考意义（语义不同），不能当优化前基线；不是缺陷状态。
- 本轮所有 `已修复·待独立验证` 均不等于 Verification Engineer 的独立验收结果。

## 4. 归口与证据索引（快速定位）

| 编号 | 主责 | 回归测试/报告 |
| --- | --- | --- |
| F01–F04 | ML Engineer | `docs/data_sheet.md`、`reports/label_agreement/**`、`reports/day-02/verification-report.md` |
| F05–F06 | ML Engineer | `ai_last_work-A/tests/test_hparam.py`（B 副本也含）、`reports/hparam/**` |
| F07 | ML Engineer | `ai_last_work-A/tests/test_recommendation.py`、`reports/rec/variants/**` |
| F08 | Application Engineer | `ai_last_work-B/tests/test_audit.py`、`reports/llm/day-02/**`、`reports/llm/day-03/**` |
| F09 | ML Engineer 4.1 / APP 4.3 | `ai_last_work-B/tests/test_app_integration.py`、`reports/rec/**`、`reports/day-04/app/**` |
| F10 | Application Engineer | `ai_last_work-B/app/main.py`、`tests/test_app_integration.py`、`reports/day-04/app/**` |

## 5. Day 4 4.3 执行结果（2026-12-19，待独立验证）

- 全套测试：`python -m unittest discover -s tests -v`（cwd=`ai_last_work-B`）→ **exit 0 / Ran 77 tests / OK**
  （`reports/day-04/app/unittest.log`）；其中 `tests.test_app_integration` 9、`tests.test_audit` 15、`tests.test_recommend_service` 27、`tests.test_hparam` 17、`tests.test_recommendation` 9。
- 四区 HTTP 实测（真实 uvicorn + urllib，`LLM_BACKEND=mock`）：15 事件均按预期（2 个预期 400/404，其余 200）；
  F10 通过发布后 items 60→61、`content_version` 0→1、cache 清空、新项 `i0061` 出现在推荐首位且 `reason_basis.type=new_item_fallback`；
  拦截 ad `published:false` 且不 bump/不清缓存；batch 与 single 逐项一致；`/api/stats` 含 `content_version`。
  原始回执：`reports/day-04/app/http-smoke.json`、`server-log.jsonl`、`http-smoke.md`。
- 浏览器四区截图：**blocked**（Windows 沙箱拒绝 Chrome headless/bsk daemon；详见 `reports/day-04/app/screenshot-blocked.md`）；
  不写成通过。HTTP 根页面含四区文本（S01）只证明页面内容存在，不等于浏览器渲染验证。
- `scripts/bench_recommend.py` sanity：G2（默认开）与 G1（缓存/批量关）各 240/240 成功、G1/G2 response_sha 240/240 相同；
  见 `reports/day-04/app/bench-sanity.md` 与 `reports/perf/sanity/`（**非 4.4 正式 P95**）。
- N01（顶层 JSON 数组）：已修复并由 `tests.test_audit` 15 tests 覆盖。

## 6. Day 4 4.4 复算（round4 N04+float64，2026-12-19，待独立验证）

- 输入：`ai_last_work-A/reports/perf/raw/**`（ML round4 重采样 18 JSONL，4320 行，error 0，n=240/文件；`self_check.json` round4 result=PASS；采样 23:21–23:23）。
- 复算：`reports/day-04/app/recompute_p95.py` → `reports/perf/p95.md` / `p95.json`（APP）。
- 端到端 client P95（c=1/4/8，pooled n=720）：G1 **29.948 / 34.728 / 63.370** → G2 **29.782 / 29.145 / 45.328** ms（+0.6% / +16.1% / +28.5%）；
  server P95 2.416 / 9.005 / 23.410 → 0.885 / 1.269 / 0.975 ms。
- same-semantic：**240/240 requests、2160/2160 paired rows**（round4 sha 相对 round3 整体变化/reason 文案改变，但同 request 的 G1/G2 逐字节一致）。
- 作废：round1（234/240，N02）、round2（float32 累加超 1e-6，N03）、round3（旧 reason 文案，N04 前）的 raw 与 P95 **均不得引用**；round2 P95（31.942/90.281/188.312 → 32.456/38.729/68.533）、round3 P95（32.971/63.242/126.343 → 29.870/39.118/66.804）作废。
- 与 ML `summary.json` 数值逐项 match=True。**待 Verification Engineer 独立复算；未写通过。**
