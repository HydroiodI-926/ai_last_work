# Day 5 执行记录（主 Agent 汇总）

| 属性 | 内容 |
| --- | --- |
| 目标 | Day 5 · 任务号 5.1–5.5 |
| 日期 | 2026-12-20 |
| 工作区 | `E:\pyproject\ai_last_work`（A = ML、B = APP；原 `campus_llm_app/` 只读） |
| 候选版本 | A：`feat/ml` @ **`6100f43`**（Day4 4 次提交，已推送）<br>B：`feat/app` @ **`97201aa`**（Day4 7 次提交，已推送） |
| 环境 | Python 3.9.9 · NumPy 2.0.2 · fastapi 0.115.6 · uvicorn 0.34.0 · `LLM_BACKEND=mock` |
| 数据快照 | `b30d6627…c86b`（干净副本重建后 **6/6 sha 一致**） |
| 独立验收 | **`reports/day-05/verification-report.md`（终验）**：逐项 **79 条 · 通过 79 · 失败 0 · 阻塞 0 · 未验证 0**；**代码层可归档**（§6 未验证项：真实外部 LLM、四区截图、交付物） |
| 用户指示 | **交付物做不了就不做，改为写交接文档**；**PPT 由用户自行制作** |

> ⚠️ **P95 以 round5 为准**：Day 5 发现并修复 N05（排序键未按 `round(score,4)`）后重采样为 round5，
> **G1 26.275/32.469/42.721 → G2 27.017/31.166/39.059 ms（−2.8%/+4.0%/+8.6%）**。
> round4（29.948/34.728/63.370 → 29.782/29.145/45.328）**已作废**；两轮 240 个 `response_sha256` 完全相同。
> 详见 `reports/day-05/p95-round-correction.md`。

## 1. 按任务号的状态

| 编号 | 执行人 | 状态 | 产物 |
| --- | --- | --- | --- |
| 5.1 | ML Engineer | **完成** | `ai_last_work-A/reports/day-05/clean-run/**`（18 文件）、`reports/day-05/ml-receipt.md` |
| 5.2 | ML + APP | **完成** | `clean-run/number-audit-ml.md`（E01–E11，11/11 一致）、`reports/day-05/replay-commands.md`、`handover-writing-guide.md` §D |
| 5.3 | Application Engineer | **改为交接文档**（用户指示） | `reports/day-05/handover-requirements.md` §2 + `handover-writing-guide.md` §A |
| 5.4 | Application Engineer | **改为交接文档**（用户指示；PPT 用户自做） | `handover-requirements.md` §3、§4 + `handover-writing-guide.md` §B |
| 5.5 | 主 Agent（人工确认） | **统计完成，差距如实记录** | `reports/day-05/commit-history.md` |
| 附 | ML + APP + 主 Agent | **N05/N06 修复完成** | 见 §3.5 |

## 2. 5.1 干净副本复跑（ML）

| 检查 | 结果 |
| --- | --- |
| 干净副本 | `Temp\dsh-uWNAqB\day5clean\A`（198 文件 / 2.32 MB，排除 .git/__pycache__/raw） |
| 数据重建 | `gen_data.py --seed 20260101` → exit 0，3.23s，**六份 CSV sha 6/6 与 Day1 一致**，`snapshot_id` 相同 |
| `ml/train.py --all` | exit 0，4.7s |
| `unittest discover` | exit 0，**Ran 66 tests OK** |
| `search_lr.py` | exit 0，6.86s → **lr02**，val_f1 0.917762 / test 0.899862 |
| `search_kmeans.py` | exit 0，1.92s → **k=2**，0.143347 |
| `eval_recommend.py` | exit 0，6.3s → .215312/.178125/.142187，cold .045/.02/.01 |
| `eval_audit.py` | exit 0，0.2s → Acc .825/.825、F1 .8091/.8091、strict 64→96 |

**四区 HTTP 双版本对比**：

| 版本 | 结果 |
| --- | --- |
| A（基线 app） | 通路 OK，但无 `reason_basis`/`content_version`/batch，F10 症状 → **分支分工，不是缺陷** |
| B（集成版） | **22 项 checks 全 true**：items 61、cv 1、i0061 首位、拦截不 bump、batch 200、10/10 reason 过 N04 检查 |

**路径偏差（如实）**：任务书要求 `Temp\day5clean\A`，沙箱拒写，改到 `Temp\dsh-uWNAqB\day5clean\A`（仍是系统临时目录，不在 git 树内）。

## 3. 5.2 数字核对：E01–E11 全一致

| 侧 | 结论 |
| --- | --- |
| ML（E01–E11） | **11/11 一致，0 偏差**；额外发现 `lr/search_log.csv` 30×16 逐值相同、30 条 LR 曲线逐字节相同、`rec/per_user.csv` 960 行逐字节相同 |
| APP（E06–E11） | **全部一致**；另复跑 E04（.215312/.178125/.142187）、降级路径实测（6.17s → `degraded/attempts=3/transport_error`） |

**两处现场复跑**（都成功）：

| 复现 | 命令 | 结果 |
| --- | --- | --- |
| E04 推荐 P@10 | `eval_recommend.py` 第 2 次 | exit 0，5.4s，逐位相同 |
| E02 LR 选参 | `search_lr.py` 第 2 次 | exit 0，5.17s，winner 仍 lr02 |

**素材可用性核查**（APP）：61 条路径 **61/61 存在可读、缺失 0**；14 个关键 JSON **14/14 可解析**。

**5 个「不是缺失但别用错」**：

1. `docs/screenshots/` 不存在（任务书 M5 要求）→ 截图阻塞，人工补拍后再建目录
2. `llm/day-03/run-metadata.json` 的 `llm_client.py` sha 是 Day3 版 `7f4b68…`，当前 `de7bd19a…`
3. `llm/day-02/unittest.log` 是 13 tests 版，当前 15 tests
4. `reports/perf/sanity/**` 是非正式 sanity，4.4 一律用 `p95.*`
5. A 下没有 `reports/day-04/`（采样脚本在**根** `reports/day-04/sampling/`）

**脚本可移植性限制**（ML 发现）：`eval_audit.py` 在干净副本必须显式传 `--sample` 与 `--original`，否则 FileNotFoundError → 建议补进 `evidence_index.md` E06。

## 4. 5.3/5.4 交接文档（替代交付物制作）

| 文档 | 大小 | 内容 |
| --- | ---: | --- |
| `reports/day-05/handover-requirements.md` | 27,536 B | **主文档**：四项交付物要求表、报告 12 节大纲（每节素材+数字）、PPT **14 页逐页内容表**、Q&A 8 问、两处复现命令、阻塞 7 条、素材索引 23 项 |
| `reports/day-05/handover-writing-guide.md` | 31,195 B（sha `53327c94…5baa`） | **补充卷**：§A 报告逐节写作指引（页数预算 20–21 页、必配图/必含表、排版规则、**每节扣分点**、3 条最易丢分写法）· §B 视频分镜（8 镜头 4:00、**旁白草稿可直接照读**、录制参数、可控性提示）· §C 素材核查（61/61、5 个坑）· §D 5.2 核对 · §E 阻塞 |
| `reports/day-05/replay-commands.md` | 8,641 B | 2 主 + 2 备选复现命令 + 降级演示，含 cwd/期望/证据路径 |

**未产出**：`实验报告.docx`、`实验报告.pdf`、`答辩.pptx`、`演示视频.mp4`（按用户指示）。

## 4.5 N05 / N06 缺陷修复（代码层级验收发现）

代码层级验收过程中（主 Agent 自查 + V 独立验收）发现 **10 个真实问题**，全部在 84 个测试全绿时存在。

| 编号 | 问题 | 来源 | 修复 | 状态 |
| --- | --- | --- | --- | --- |
| N05 | 排序键用未舍入值，3 个用户返回 score 相同但未按 item_id 升序 | 主 Agent 自查 | `(-round(score,4), item_id)`；320 用户 `bad_order 3→0`；3 例顺序互换、**top10 成员 0 变化** | **已修复·待独立验证** |
| N06-1 | `recommend(k=-1)` 返回 25 条（负数切片） | V | 抛 `ValueError`；`k=0`→`[]`、`k=1000`→全部 | **已修复·待独立验证** |
| N06-2 | 缓存返回同一对象引用，调用方可污染 | V | 命中/写入均 `deepcopy` | **已修复·待独立验证** |
| N06-3 | `add_item` 后 base 相似度块非逐位不变（topk 掩码重算） | V | **文档澄清**（`ml-core-contract.md` §4），非 bug | 已澄清 |
| N06-4 | `rank_candidates()` 口径与主排序不一致 | V | 同步为 `(-round(score,4), item_id)` | **已修复** |
| N06-5 | `explain` 遇换行依据句返回**空串** | V | `text.rsplit("依据: ", 1)[-1].strip()` | **已修复·待独立验证** |
| N06-6 | `explain` **提示注入**（标题含 `依据: `） | V | 取**最后一个** `依据: `（模板在末尾） | **已修复·待独立验证** |
| N06-7 | `app/main.py` 未使用 `JSONResponse` 导入 | V | 删除 | **已修复** |
| N06-8 | `k<0` 在路由层应 400 而非 500 | V | `HTTPException(400, "k must be >= 0")` | **已修复·待独立验证** |
| N06-9 | batch 缺 `request_id` 静默 null；缺字段抛 `KeyError` | V | 新增 `_validate_batch_requests`，统一 400 + 具体原因 | **已修复·待独立验证** |

**测试**：B 全套 **84 → 95 tests OK**（app_integration 16 / audit 15 / recommend_service 38 / hparam 17 / recommendation 9）；A 侧 77 tests OK。

**新 sha**：

| 文件 | sha256 |
| --- | --- |
| `ai_last_work-A/ml/recommend_service.py`（= B 副本） | `f00ee836f29f350514bad44742a7dc434533e5025e8b5a8d997a01b1e560baa9` |
| `ai_last_work-A/tests/test_recommend_service.py`（= B 副本） | `b276e4341408f781c423e876623ad7289014fa3887db42082e61a74247ada60a` |
| `ai_last_work-B/ml/llm_client.py` | `6bf4795e4811b0247335c60cb47f786b8ab1de53130f478c5f74c1383139d917` |
| `ai_last_work-B/app/main.py` | `0a8fc2bd3759fa999da0e4ffbfb811c96c189baa02a812a9b5d3aeae031cb14e` |
| `ai_last_work-B/tests/test_app_integration.py` | `102c9b9ef1c9baa66f907836a11fcf4d6af9deebe543e6b9ee40b3a34e106662` |

**round5 重采样**（N05 修复后）：

| 检查 | 结果 |
| --- | --- |
| 18 文件 × 240 | **4320 行**，http 200 全过，error 0 |
| same-semantic | **240/240（2160/2160）** |
| 与 round4 的 `response_sha256` | **相同 240 / 不同 0**（N05 只影响不在 measure 集合的 3 个用户） |
| P95（round5 有效） | G1 **26.275/32.469/42.721** → G2 **27.017/31.166/39.059**（−2.8%/+4.0%/+8.6%） |

**测试覆盖缺口**（供报告 §9 引用）：排序只测了「score 降序」未测「同分 item_id」；`k` 未测负数；缓存未测「返回值不被污染」；`explain` 未测换行与注入；batch 未测缺字段。

### 4.6 代码层级独立验收（V 终验）

| 板块 | 结论 |
| --- | --- |
| §1 版本与范围审计 | **通过**（11 条）：A/B HEAD 与声明一致；Day4 的 11 个提交全在；`recommend_service.py`/`test_recommend_service.py` A=B 逐字节相同；冻结项（`docs/schema.md`/`docs/api.md`/`ml/recommend.py`/6 份 `data/*.csv`）全未变；11/11 提交信息合规 |
| §2 独立副本测试 | **通过**（4 条）：A **77 tests OK**、B **98 tests OK** |
| §3 代码正确性 | **通过**（34 条）：N05 修复独立确认（320 用户 `bad_order=0`，且能用旧实现**复现修复前的 3 个违规**）；N06-1~9 全部验证通过（含 D5-V1 终验修复） |
| §4 4.4 round5 一致性 | **通过**（11 条）：4320 行/error 0/manifest 86/86/same-semantic 240/240；round5 vs round4 payload **240/240 相同**；P95 独立复算 **222+666 字段 0 mismatch** |
| §5 5.1 干净副本可信度 | **通过**（7 条）：V 自建干净副本重生成数据 **6/6 sha == Day1**；E02/E03/E04/E06 数字逐位一致；D5-V2 已修 |
| §6 终验 | **通过**（12 条）：两个失败项确认修复，回归正常 |

**最终计数：逐项 79 条 · 通过 79 · 失败 0 · 阻塞 0 · 未验证 0。代码层可归档。**

**未验证（不计入 79 条）**：真实外部 LLM 后端（全程 mock）；四区浏览器截图（Day 4 遗留沙箱阻塞）；四项交付物（PDF/PPT/视频，按用户指示未制作）。

**遗留文档级瑕疵**（不影响代码与数据）：D5-V10（B 侧旧副本 `handover-writing-guide-app-notes.md` 仍含 round4 数字）、D5-V11（`app-receipt.md` 旧文件名）——已派 APP 清理。

## 5. 5.5 提交历史（差距如实）

| 指标 | 数值 |
| --- | ---: |
| 非 merge 真实提交（并集） | **28**（A 16 / B 12） |
| 含 merge 总提交（合并 PR #8/#9 后预计） | 约 **37** |
| 要求 | **≥ 40** |
| 差距 | 非 merge 差 **12**；含 merge 差 **约 3** |
| 提交信息有效性 | 21/21 合规（`dayN(ml|app):` 18、`chore:` 1、`Revert` 2） |

- Day 4 出现 B 侧 7 连发（代执行时序），内容真实但密集；Day 5 严格 A/B 交替。
- **PR #8/#9 仍未合并**（`origin/main` = `1f9a689`）。

## 6. 尚需人工确认 / 阻塞

| # | 项 | 状态 |
| ---: | --- | --- |
| 1 | 四区浏览器截图 / 录屏 | **阻塞**（沙箱拒绝 bsk daemon 与 Chrome headless 0x5） |
| 2 | 真实外部 LLM 后端 | **未验证**（全程 mock） |
| 3 | docx → PDF | **环境受限**（无 LibreOffice；Word COM 在沙箱内报「未能引发事件」并挂起） |
| 4 | 提交数 28 / 40 | **不足** |
| 5 | PR #8/#9 合并 | **待人工** |
| 6 | `docs/screenshots/` | 不存在，需人工补拍后建目录 |
| 7 | 分工占比 | 建议 A 55% / B 45%，**待 A/B 确认** |
| 8 | 轮间 P95 绝对值逐轮下降（round3 126.343 → round4 63.370 → round5 42.721，G1 c8） | 未归因，只做轮内比较 |
| 9 | 语义相关性（发布文本→相关内容） | **未实现**，`items.csv` 无正文是数据限制 |
| 10 | V 独立验收 | **未做**（本轮 Agent 已结束，需派 V） |

## 7. 交付物清单（课程四项）

| # | 交付物 | 状态 | 谁做 |
| ---: | --- | --- | --- |
| 1 | 源码仓库地址（含历史） | 仓库就绪，PR 待合并，提交数不足 | 人工 |
| 2 | 实验报告 PDF | **未制作**，要求见交接文档 | 人工 |
| 3 | 3–5 分钟演示视频 | **未制作**，分镜/旁白见补充卷 | 人工 |
| 4 | 答辩 PPT | **未制作**，14 页内容见交接文档 | **用户自做** |
| 附 | 两处复现记录 | **已完成**（`replay-commands.md` + 实测结果） | Agent |
| 附 | 最终测试日志 | 66 tests（A）/ 77 tests（B） | Agent |
| 附 | 证据索引 | `docs/evidence_index.md` E01–E11 | Agent |

## 8. 交给后续

- **先读**：`handover-requirements.md`（主）+ `handover-writing-guide.md`（补充卷）
- **人工待办**：合并 PR #8/#9 → 补截图/录屏 → 写报告 → 做 PPT → 补提交到 40 → 确认分工占比
- **可选**：派 V 做 Day 5 独立验收（验证 5.1 复跑结论、5.2 数字核对、交接文档准确性）
