# 程序检查与实验依据

任务书第一节和第四节要求找出程序与注释之间的偏差，验证后修正，并在报告中逐项说明。表中编号用于关联本项目的测试和报告。原程序的检查依据为 Git 首次提交 `33cd7ed`。

| 编号 | 起始程序中的问题 | 当前处理与验证 |
|---|---|---|
| F01 | 长尾抽样不保证 8% 的用户互动不足 3 次。误点标志由抽样后另行分配 | 按原表与训练矩阵分别计数，得到 10 人与 20 人。抽样以 6,400 为上限，最多尝试 256,000 次。重复的用户和帖子组合被跳过，种子 20260101 生成 5,290 条，其中 264 条带随机误点标记。所有交互保留 |
| F02 | 用另一类句式替换文本并保留标签。groupB 容易误读为另一位同学的标注 | 900 行按生成句式逐行检查，76 行换文留标。正式评分用原标签。对照只改变拟合行的训练目标。两人各自标注的 93 条按消息编号另算一致率 |
| F03 | 原表用周末列记晚间。互动时间把分钟数传给小时参数 | 采用 14 天的模拟窗口。按分钟生成偏移量，晚间按 18 点及以后标记，周末按周六、周日标记。更新生成和默认读取两条路径，逐行比对 5,290 条，晚间 1,363 条、周末 1,511 条 |
| F04 | 特征注释与实际字符计数、返回值不符，原来划分前建词表 | 特征矩阵、标签、词表、类别顺序分别返回。每折只用拟合消息建词表。四折按句式留出时单字计数、二值、加相邻双字的平均 Macro-F1 分别为 0.503450、0.551907、0.455446 |
| F05 | 逻辑回归权重梯度求和，偏置梯度取均值 | 统一取均值。30 组中 20 组提高、4 组持平、6 组下降。见 [梯度与聚类对照](../reports/report_checks/controls.json) |
| F06 | 首轮全分到簇 0 就停止，选 k 时重复拟合 | 初始编号改为 −1，同一 k 只拟合一次。单簇反例的 SSE 从 45 降至 18 |
| F07 | 社交项方向相反。说明写全矩阵，训练只拟合正反馈 | 修正社交项符号，原划分 2/200 增至 6/200。另固定批量更新方式，对照仅正反馈和全矩阵。20 次 SocialMF 冷启动命中分别为 112、163，ItemKNN 为 167 |
| F08 | 证据截取开头 12 个字符，异常时直接放行 | 按原文提取并校验片段，3 次失败后降级、暂不公开。含触发词的证据从 64/96 增至 96/96。见 [审核测试](../tests/test_audit.py) |
| F09 | 推荐候选误留已互动帖，缺少可核对的推荐依据 | 只保留未交互项，列出相似帖与贡献值。见 [服务测试](../tests/test_recommend_service.py) |
| F10 | 审核通过后没有更新推荐池 | 通过后更新候选、内容版本和缓存，拦截或审核失败的内容不进入推荐。见 [接口测试](../tests/test_app_integration.py) |

### 其他影响结果的问题

- KNN 分类在第 k 位遇到并列距离时，旧程序直接按数组顺序截断。225 条测试消息中有 82 条存在超过 3 个零距离且标签有分歧的邻居。计入边界全部同距票后，k=3 的 Macro-F1 从 0.8767 升至 0.8883，k=5 从 0.8903 升至 0.8951。反转训练顺序后结果相同。
- ItemKNN 用帖子编号决定近邻同分先后，在线与离线调用同一函数。默认评测也按编号处理同分。网页按展示的四位小数排序，实验按原始分数排序。旧实验排序只在显式对照中保留。
- 时间以 2026 年 3 月 1 日为互动起点，预置帖的创建分钟按此前两周计算，确保先创建后互动。原程序未注明创建时间的零点。消息数量参数按类别比例分配。用户注册日的随机上界包含 120，本批最大 119。
- 本地模型默认端口改为 8001，网页仍为 8000。空模型候选、空回复及空标签重试 3 次后降级。全体消息中的非空原文摘录与风险消息中可定位证据分别统计。200 条离线审核有 109 条非空摘录，风险判定中 109/109 可按下标定位。
- 原模型训练轮数对照中，15 轮和 25 轮分别重现实验记录和任务书的两项整体精度，原程序入口默认 40 轮。三个设置的 SocialMF 冷启动 P@10 均为 0.01。现将类与入口的默认轮数统一为 40。

[复现步骤](reproduction.md)涵盖原始数据重建、[修正后的逐行对照](../reports/report_checks/corrections.json)和[单步梯度测试](../tests/test_course_corrections.py)。原始六张表保留在 `data/`。初始生成器与当前程序分开，时间修正与社交项修正分开验证。

## 历次排查记录

下文保留各次检查当时的状态和计时，当前星火接入、测试记录及结果见[实验汇总](../results/README.md)。

### 第 4 天记录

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

## 2. 本轮新发现（未列入 F01–F10，临时编号 N01–N06）

| 编号 | 位置 | 现象（修复前） | 修复 | 证据 |
| --- | --- | --- | --- | --- |
| N01 | `ml/llm_client.py` `moderate`（Day2 版 `s.index("{")..rindex("}")` 切片） | 顶层 JSON 数组 `[{"label":"normal","confidence":0.5,"evidence":""}]` 被切成对象 → 当 `status:"ok"` 返回（应 `invalid_json`，3 次后降级） | Day4 新增 `_parse_json_reply`（`ml/llm_client.py:140`）先 `json.loads` 整段；顶层 list 交 `_validate_candidate` 判 `invalid_json`；新增 2 条 `tests/test_audit.py` 用例 | `tests/test_audit.py`（`test_top_level_json_array_is_invalid_json*`）；`python -m unittest tests.test_audit -v` → Ran 15 OK |
| N02 | `ml/recommend_service.py` `batch_enabled=True` 原实现（`self.R[i] @ S2` 行点积） | 4.4 采样发现：与 G1 `rec.score(self.R)` full-gemm 在 u0225 的 i0051 差 1 ulp（3.980149984 vs 3.980150223 → round 3.9801 vs 3.9802），G1/G2 `response_sha256` 234/240（6 request） | ML 改 `batch_enabled=True` 为按 content_version 缓存整张 `rec.score(self.R)` 矩阵（`_score_matrix_cache`），位级一致；重同步 sha `2ae22e73…`；新增 2 tests（`test_u0225_score_same_for_all_switch_combinations`、`test_batch_enabled_uses_score_matrix_cache_for_unique_users`） | 重采样后 APP 复算 same-semantic **240/240 requests / 2160/2160 paired**；`reports/perf/p95.md` §same-semantic；`reports/day-04/app/p95-recompute-check.json` |
| N03 | `ml/recommend_service.py` 的 `contribution`/`score` 累加（float32） | V1 裁决：`docs/api.md` §3.4 要求 `sum(contribution)` 与未舍入 `score` 差 ≤1e-6；float32 累加在部分候选上超出该容差（3079 项中曾出现超限） | ML 改为 **float64 精确累加**（`R64 @ S2_64`）：3079 项 `sum(contribution)` vs `score` **max diff = 0.0**，top10 顺序 320/320 不变，u0025 样本仍完全相等；重同步 sha `f910ed8b…`、`tests/test_recommend_service.py` `60cc3b26…`（26 tests） | `tests/test_recommend_service.py::test_all_users_top10_contribution_sum_within_1e6`（3079 项 0 违规）、`test_g1_g2_paths_byte_identical_for_all_requests`；B 全套 `Ran 75 tests OK`（`reports/day-04/app/unittest.log`）；round3 raw 复算 same-semantic 240/240 |
| N04 | `ml/llm_client.py` mock `explain` 模板（原 `因为你关注{依据}，所以为你推荐。`） + `ml/recommend_service.py` 的 `_reason_itemknn` 依据句 | Day4 HTTP 实际返回：`因为你关注你互动过的《内容2》等 28 条历史内容与它相似（最高相似度 0.6466），支持这条推荐。，所以为你推荐。`（重复标点、语义重复、未点出被推荐目标） | B：`_mock` 的「解释生成器」分支保留 `依据: (.+)$` 提取但**直接返回依据句**（mock 下 `explain` 恒等）；真实后端 prompt 改为只做通顺改写、保留书名号/数字、不添加「因为…所以」、不新增事实、≤60 字、句号结尾。A：重写 5 类冻结文案（含 `{target_title}`、`因此为你推荐。` 等）。`make_samples.py` + 两个样例重生成；`tests/test_app_integration.py` 新增断言（无「。，」「。所以」「关注你互动过」、`reason.count("。")==1`、含 source_title/similarity/target_title、mock explain 恒等、publish fallback reason clean） | B 全套 `Ran 77 tests in 0.495s OK`（`reports/day-04/app/unittest.log`）；`n04-http.json`：S04/S08 `all_reason_clean_n04=true`；`single_response_sample.json` u0025 逐字等于 service（样本 sha 见 `docs/evidence_index.md` E08b）；**已修复·待独立验证** |
| N05 | `ml/recommend_service.py` 的候选排序键（`_rank_candidates` 与 `recommend` 内的 `cand.sort`） | 排序键取**未按 4 位 round 的原始 float**，而返回的 `score` 是 `round(...,4)`；两个候选 round 后同分时，返回列表里可能出现 `score` 相等但顺序不符合「同分按 item_id 升序」的情形（V 发现；属排序语义与展示值不一致，非数值错误）。实测影响 **3 个用户**：`u0175`、`u0192`、`u0300` | A 侧已修（ML）：两处排序键均改为 `key=lambda j: (-round(float(score_row[j]), 4), item_ids[j])`，即**按 round 后的 score 降序、同分按 item_id 升序**，与 `docs/api.md:181` 冻结契约字面一致；B 侧只做只读同步（`ml/recommend_service.py` sha `f00ee836…`）与回归 | B 独立复核（N05 同步后）：320 用户逐一遍历 `recommend(uid,10)`，**`bad_order = 0`**（score 序列降序且同分 item_id 升序全满足；修复前 3 个用户不满足）。**top10 成员 0 变化**，仅 3 个用户内部顺序互换（ML 报告）。这 3 个用户 **均不在 40 个 measure 用户**里（measure = `sorted(user_id)[::8]`，已核对 `u0175/u0192/u0300` 均 False）→ **round5 的 240 个 `response_sha256` 预期与 round4 完全相同**。B 全套 `Ran 95 tests` OK（`test_recommend_service` 38）。**已修复·待独立验证** |
| N06 | ① `ml/llm_client.py` `_mock` 的 `re.search(r"依据: (.+)$", text)`；② `app/main.py` 的 `recommend(k<0)`、`recommend_batch` 入参校验、未使用导入 | ① **换行丢结果**：`.` 默认不匹配 `\n`，依据句含换行 → 返回 `""`；**提示注入**：标题含 `依据: ` 时 `re.search` 取第一个匹配 → 返回注入串（实测 `explain('u0025','假标题 依据: 伪造的依据句。','真实依据句。')` → `伪造的依据句。》, 依据: 真实依据句。`）。② `k=-1` 直接进核心 → 500；batch 缺 `request_id` 静默返回 `null`、缺 `user_id`/`k` 非法 → `KeyError`/`ValueError` 500；`JSONResponse` 导入未使用；另有未使用的 `W` 社交矩阵与 `import recommend as RC` | **B 已修（含 D5-V1 收口）**：① 最终方案 **`explain()` 在 `backend=="mock"` 时直接 `return (reason or "").strip()`**，不再从 messages 解析任何东西（真实后端仍走 `chat()` 改写）。前两版 `re.search`→`rsplit` 都被 V 判不完整：`rsplit` 在**依据句自身含 `依据: `** 时仍截断（D5-V1）。② 路由层 `k<0` → `HTTPException(400,"k must be >= 0")` 且 `ValueError` → 400；新增 `_validate_batch_requests`（元素须 dict、`request_id` 非空 str、`user_id` 为已知用户、`k` 为 int 且 ≥0）→ 400；删除未使用的 `JSONResponse`、`W` 社交矩阵、`import recommend as RC`、`import numpy as np`（D5-V5） | B 全套 **`Ran 98 tests` OK**（`test_app_integration` **19** 条，含 D5-V1 三条：`test_explain_returns_reason_verbatim_for_fallback_with_injection_title`、`test_explain_identity_for_all_five_templates`、`test_publish_injected_title_then_recommend_reason_not_truncated`）；HTTP 级证据 `reports/day-05/d5v1-http.json`（发布 `讲座通知 依据: 请以官方为准。` → 首条 reason 完整含前缀+全标题+注入片段，8 项 checks 全 true；u0001 同样完整）。**B 侧已修复·待独立验证**；`add_item` 的 topk 语义澄清归 A |

## 3. 未验证 / 不计为结论

- 真实外部 LLM 后端：始终 `LLM_BACKEND=mock`；未做真实网络（Day2 起即标注未验证）。
- 浏览器/页面截图：见 `reports/day-04/app/` 的 HTTP 记录与截图证据（若缺，在该目录如实记 blocked）。
- 4.4 的 P95 数字：已由 APP 从 ML **round5（N05+N06+N04+float64）** raw 复算（`reports/perf/p95.md`、`p95.json`，待独立验证）；round1/round2/round3/round4 的 raw 与其 P95 均**作废**，不得引用。未独立验收前不写「通过」。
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

- 全套测试：`python -m unittest discover -s tests -v`（cwd=`ai_last_work-B`）→ **exit 0 / Ran 95 tests / OK**
  （N05/N06 同步后；`tests.test_app_integration` 16、`tests.test_audit` 15、`tests.test_recommend_service` **38**、`tests.test_hparam` 17、`tests.test_recommendation` 9）。
  Day4 归档日志为 77 tests（`reports/day-04/app/unittest.log`）；差异 = N06 新增 7 条（app_integration 9→16）+ N05/N06 的 A 侧 11 条（recommend_service 27→38）。
- 四区 HTTP 实测（真实 uvicorn + urllib，`LLM_BACKEND=mock`）：15 事件均按预期（2 个预期 400/404，其余 200）；
  F10 通过发布后 items 60→61、`content_version` 0→1、cache 清空、新项 `i0061` 出现在推荐首位且 `reason_basis.type=new_item_fallback`；
  拦截 ad `published:false` 且不 bump/不清缓存；batch 与 single 逐项一致；`/api/stats` 含 `content_version`。
  原始回执：`reports/day-04/app/http-smoke.json`、`server-log.jsonl`、`http-smoke.md`。
- 浏览器四区截图：**blocked**（Windows 沙箱拒绝 Chrome headless/bsk daemon；详见 `reports/day-04/app/screenshot-blocked.md`）；
  不写成通过。HTTP 根页面含四区文本（S01）只证明页面内容存在，不等于浏览器渲染验证。
- `scripts/bench_recommend.py` sanity：G2（默认开）与 G1（缓存/批量关）各 240/240 成功、G1/G2 response_sha 240/240 相同；
  见 `reports/day-04/app/bench-sanity.md` 与 `reports/perf/sanity/`（**非 4.4 正式 P95**）。
- N01（顶层 JSON 数组）：已修复并由 `tests.test_audit` 15 tests 覆盖。

## 6. Day 4 4.4 复算（round5 N05+N06+N04+float64，2026-12-20，待独立验证）

- 输入：`ai_last_work-A/reports/perf/raw/**`（ML **round5** 重采样 18 JSONL，4320 行，error 0，n=240/文件；`self_check.json` round5 result=PASS；采样 **17:57–17:59**；service sha `f00ee836…`）。
- 复算：`reports/day-04/app/recompute_p95.py` → `reports/perf/p95.md` / `p95.json`（APP）。
- 端到端 client P95（c=1/4/8，pooled n=720）：G1 **26.275 / 32.469 / 42.721** → G2 **27.017 / 31.166 / 39.059** ms（**−2.8% / +4.0% / +8.6%**，c1 为负已如实写）；
  server P95 1.573 / 11.244 / 12.741 → 1.522 / 1.827 / 1.937 ms；p50 G1 4.085 / 13.337 / 24.847 → G2 4.524 / 10.680 / 23.015 ms。
- same-semantic：**240/240 requests、2160/2160 paired rows**；**round5 的 `response_sha256` 与 round4 逐请求完全相同（240/240）**——N05 影响的 3 个用户（u0175/u0192/u0300）不在 40 个 measure 用户内、N06 只改校验不改进出参；同 request 的 G1/G2 仍逐字节一致。
- 作废：round1（234/240，N02）、round2（float32 累加超 1e-6，N03）、round3（旧 reason，N04 前）、round4（排序键未 round，N05）的 raw 与 P95 **均不得引用**；round2 P95（31.942/90.281/188.312 → 32.456/38.729/68.533）、round3 P95（32.971/63.242/126.343 → 29.870/39.118/66.804）、round4 P95（29.948/34.728/63.370 → 29.782/29.145/45.328）作废。
- round5 计时整体低于 round4（绝对值），**未归因**；只做同轮 G1 vs G2 比较，不跨轮比涨跌。
- 与 ML `summary.json` 数值逐项 match=True。**待 Verification Engineer 独立复算；未写通过。**

## 7. Day 6 C01–C04 修复（依据 `项目问题修改交接.md` §5，2026-12-28）

基线 `3119d93`；`data/*.csv` 一字未改，`snapshot_id b30d6627…c86b` 不变。
证据：`reports/day-06/c01-c04-evidence.json`、脚本 `reports/day-06/verify_c01_c04.py`；契约说明见 `docs/api.md` §3.7。

| 编号 | 原现象（已复现） | 修复 | 验收（实测） | 状态 |
| --- | --- | --- | --- | --- |
| C01 | u0025 连续追加 11 条投稿后，10 条动态内容回退分全相同（`round(max+1.0,4)`），按 `item_id` 升序 → 最新 `i0071` **进不了前十**，且前十被动态占满 10/10、个性化 0/10 | 回退分按新近度加步长 `round(基准 + 0.001*t, 4)`；单次返回动态内容最多 `MAX_DYNAMIC_SLOTS=2` 位 | top-10 = `i0071,i0070,i0007,i0017,i0022,i0019,i0032,i0042,i0012,i0052`；动态 2 / 个性化 8；320 用户 `missing_latest=[]`、`dynamic_slots_over_limit=[]`；`t=0` 与旧实现逐位相同 | **已修复·已实测（待独立验证）** |
| C02 | `_itemknn_basis` 只留 `S2>0` 项 → 有历史但零贡献时 basis 为空，误走「无历史」分支。`u0066` k=25 第 25 条（`i0004`, score 0.0）输出「你还没有历史互动记录…」，而其历史数 22 | 新增 `_has_history()` 分流：真无历史（`u0320`）保持原文案；有历史零贡献走 `_zero_contribution_basis()`，`source_item_id` 取真实历史条目、`similarity=contribution=0.0`，文案改为「暂无正向相似贡献…按内容编号顺序展示」 | `u0066` 第 25 条 → `i0004 / 0.0 / source i0005`，`misreports_no_history=false`；320×25 全量扫描：有历史却误报「没有历史互动记录」= **0**；`u0320` 仍为原文案、`source_item_id=null` | **已修复·已实测（待独立验证）** |
| C03 | `reason = self.llm_explain(...)` 无保护：解释器抛异常令 `/api/recommend` 整体 500；返回 `None`/空串把空理由写进响应 | `llm_explain` 调用包 try/except，异常或非字符串/空白一律保留 `base_reason`；`explain_calls` 仍按实际调用计次 | 异常 / `None` / `"   "` 三种情形，u0025 top-5 的 `reason` 与无解释器时**逐字相同**、basis 完整；审核侧 `_post_json` 全程抛 `OSError`（零外网）→ 调用 3 次、`degraded`、`attempts=3`、`transport_error`、`published=false`、`content_version` 与 `items` 不变 | **已修复·已实测（待独立验证）** |
| C04 | ① `PROFILES` 无 `mock` 键 → `__init__` 回退 `PROFILES["local"]`，`LLM_BACKEND=mock` 时 `/api/stats` 返回 `llm_model="Qwen2.5-7B-Instruct"`，页头照显示；② 审核记录只显示 `text.slice(0,26)`，长文本无法人工核对 `evidence_span` | ① 新增 `"mock": ("", "mock-rules（离线规则，非大模型）")`，回退目标改 `PROFILES["mock"]`，新增 `is_mock` 属性与 `/api/stats.llm_is_mock`，页面按真伪分支显示；② 新增 `auditFullText()` 完整显示原文并按 span 高亮，标注 `[a, b) · 长度 n / 原文 m`，span 缺失/越界显式提示 | stats → `{mock, mock-rules（离线规则，非大模型）, true}`；900 条 `texts.csv`：有证据 422、带 span 422，**越界/形状非法 0、切片≠evidence 0** | **已修复·已实测（待独立验证）** |

**回归边界**：320 用户基础 top-10 与 `round(S,4)`+`item_id` 逐项比对 **0 偏差**；`cache_enabled × batch_enabled` 四组合输出逐项一致；`data/*.csv` 未改。
**测试**：A **112 OK** / B **112 OK**（原 98 → +14：`test_recommend_service` +8、`test_app_integration` +6）。
**历史边界**：真实外部 LLM 后端未接入；此前浏览器截图曾受阻，现已在 §8 用真实浏览器补齐。

## 8. 统一仓库最终补充与复测（2026-12-28）

此后只在 `code/ai_last_work` 单一工作树维护，不再分 A/B 提交。历史 A/B 记录仅用于追溯，不作为本次复现路径。

- C01–C04：单仓库函数级与真实 HTTP 验收均通过；新证据为 `reports/day-06/c01-c04-evidence.final.json` 与 `c01-c04-http.final.json`。mock 明示、拦截、完整审核记录、36 字长文本高亮和新投稿依据截图见 `screens/04-blocked.png`、`05-logs.png`、`06_c04_mock.png`、`07_longtext_highlight.png`、`08_newitem_reason.png`。
- 分类：675 条训练池内完成原文 5 次分组与句式 4 折验证；原选中 lr02 的 Macro-F1 均值分别为 0.899586 / 0.503450。结果证明原随机划分成绩不能外推为全新句式泛化，明细在 `results/lr_*`、`classification_summary.json`。
- 推荐：完成种子 42–51 的 10 次留出，初始化固定 42；ItemKNN / MF / 修复版 SocialMF 在 item_id 同分口径下平均 P@10 为 0.212687 / 0.175281 / 0.194500，旧 argsort 口径另列。明细在 `results/rec_*`。
- 聚类、审核、解释：`results/models.json`、`moderation.json`、`audit_errors.csv`、`reasons.json` 已补齐；三张图由实际结果生成，不手改数值。
- 性能：当前工作树 18 个独立进程、4320 个有效请求全部成功，2160 个配对响应一致。client P95 的 off→on 变化为 c1 **−6.347%**、c4 **+31.382%**、c8 **−29.639%**；分档报告，不宣称所有负载均有收益。冷/热和阶段数据在 `results/perf_slices.csv`。
- 最终测试：**117 tests OK**，原始日志 `results/unittest-final.log`；统一静态验收 `python verify.py` **72/72 PASS**，回执 `results/final_verification.json`。
- 四阶段复跑：models/recommend/evidence/replay 退出码均为 0，`different_outputs=[]`；回执 `runs/20261228_223528_f14aeacb/summary.json`。
- 剩余实验边界：真实外部 LLM 未接入、性能在 mock 下测量、groupB 仅 16 条；这些不作为“已完成真实 Qwen 或普遍泛化”的依据。
