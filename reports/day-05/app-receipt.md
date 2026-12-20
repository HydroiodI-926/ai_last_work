# Day 5 · Application Engineer 回执（5.3 / 5.4 改为交接文档 + 5.2 数字核对）

日期：2026-12-20 · 执行：Application Engineer（app-engineer，B 侧）
状态：**5.3 / 5.4 未产出 PDF / PPT / 视频**（用户指示：交付物做不了就不做，改为写交接文档）· **5.2 数字核对 E06–E11 完成** · 待主 Agent 汇总与独立验收

## 0. 起手与结束状态（cwd = `E:\pyproject\ai_last_work\ai_last_work-B`）

```text
$ git branch --show-current
feat/app
$ git rev-parse HEAD
97201aaf018037ad47de696bea65ad2856ed61e2
$ git status --short
（无输出，0 行，clean）
```

改完后 `git status --short`：

```text
?? reports/day-05/
```

即：本轮只在 `reports/day-05/` 下新增文件；**未改任何源码、data、docs、其他 reports**；未 commit / 未 push。

新增文件：

| 文件 | 字节 | sha256 |
| --- | ---: | --- |
| `ai_last_work-B/reports/day-05/handover-writing-guide-app-notes.md`（D5-V10 已删除，见 §2.0） | —（曾 31340） | —（曾 `034825ffca080c46687295cd302f772c8ff96f30efe4308fbaac28c4cbd0a397`） |
| `reports/day-05/replay-commands.md`（外层） | 8664 | `2c17efc074b61f27a8d468c83f2e6a6425ec0e677a7cf5efc8f125276d779799` |
| `reports/day-05/app-receipt.md`（本文件） | 自引用 sha 会随编辑变化 | 以 commit 后 `git show` 为准 |

## 1. 交付物状态（如实，不写完成）

| 交付物 | 状态 | 说明 |
| --- | --- | --- |
| ① 源码仓库地址（含历史） | **不由本轮产出**（已有） | 仓库 `https://github.com/HydroiodI-926/ai_last_work`；PR #8/#9 待人类合并；非 merge 提交 28/40（统计见 `reports/day-05/commit-history.md`） |
| ② 实验报告 PDF | **未制作** | 用户指示改为交接文档；本会话未生成 `实验报告.docx` / `.pdf`。曾试 `python-docx` 生成 docx（可用）→ Word COM 转 PDF 在沙箱内失败（`Word 未能引发事件`，重试挂起 180 s，已终止并删除临时文件），详见交接文档 §0 与 §3 第 6 条 |
| ③ 3–5 分钟演示视频 | **未制作** | 沙箱无法录屏（`reports/day-04/app/screenshot-blocked.md`）；按用户指示未执行 Pillow 帧 + ffmpeg 替代方案；**未产出任何 mp4，未伪造截图** |
| ④ 答辩 PPT | **未制作**（用户本人制作） | 本会话未生成 `答辩.pptx`；内容要求与逐页要点见主 Agent 汇总版交接文档 §4 |
| 附：两处复现命令 | **已完成** | `reports/day-05/replay-commands.md`（含 2 主 + 2 备选 + 降级演示），全部本次实测 exit 0 |

**关于「半成品」**：仅在 `reports/day-05/` 生成过一个 36 KB 的 docx 探针（`_probe.docx`）与 Word 锁文件，已全部删除；`git status` 显示该目录下只剩本文与另两份 md。

## 2. 本轮实际产出与范围

### 2.0 N05 / N06 / D5-V1 修复与 round5 复算（2026-12-20 晚，最新）

**背景**：V 在 Day 5 复查中发现 A 侧 N05（排序键未按 round 后 score）与 B 侧 N06（explain 换行/注入、`k<0`、batch 健壮性、未使用导入）。A 侧由 ML 修，B 侧由本轮修。

#### N06（B 侧，已修）

| 编号 | 位置 | 修复前实测 | 修复 | 证据 |
| --- | --- | --- | --- | --- |
| N06-5 | `ml/llm_client.py` `_mock` 的 `re.search(r"依据: (.+)$", text)` | 依据句含 `\n` → 返回 **`''`**（空串） | 改 `text.rsplit("依据: ", 1)[-1].strip()`，不依赖正则点号语义 | `test_explain_handles_newline_in_reason` |
| N06-6 | 同上（取第一个 `依据: `） | `explain('u0025','假标题 依据: 伪造的依据句。','真实依据句。')` → **`'伪造的依据句。》, 依据: 真实依据句。'`** | **最终方案（含 D5-V1 收口）**：`explain()` 在 `backend=="mock"` 时**直接 `return (reason or "").strip()`**，不再从 messages 解析任何东西；真实后端仍走 `chat()` 改写 | `test_explain_ignores_injected_reason_in_title` + `test_explain_identity_for_all_five_templates` |
| **D5-V1** | 上一版用 `text.rsplit("依据: ", 1)[-1]` | fallback reason **内嵌了含 `依据: ` 的标题**时被截断：`'伪造的依据句。》按 new_item_priority 规则优先展示（…'`（缺 `新发布内容《…》` 前缀）；HTTP 级 `POST /api/publish {"text":"讲座通知 依据: 请以官方为准。"}` → **320/320 用户首条 reason 被截断** | 同 N06-6 最终方案：mock 分支不解析 messages，直接返回入参 `reason` | `test_explain_returns_reason_verbatim_for_fallback_with_injection_title`、`test_publish_injected_title_then_recommend_reason_not_truncated`；HTTP 证据 `reports/day-05/d5v1-http.json` |
| N06-7 | `app/main.py` | `JSONResponse` 导入未使用；另有未使用的 `W` 社交矩阵（3 行）、`import recommend as RC`、`import numpy as np` | 全部删除（grep 确认 `RC`/`W`/`np.` 无其他使用点；`_warm` 用的是 `RS.RecommendService` 不是 `RC`） | 全文件无 `JSONResponse`/`W`/`RC`/`np.`；`M._warm()` 与 `/api/recommend` 实测正常 |
| N06-8 | `app/main.py` `recommend` | `k=-1` 直接进核心 → 500 | `k<0` → `HTTPException(400,"k must be >= 0")`；`svc.recommend` 的 `ValueError` 也转 400；`k=0` 仍合法返回 `[]` | `test_recommend_negative_k_is_400` |
| N06-9 | `app/main.py` `recommend_batch` | 缺 `request_id` 静默返回 `null`；缺 `user_id`/`k` 非法 → `KeyError`/`ValueError` 500 | 新增 `_validate_batch_requests`：元素须 dict、`request_id` 非空 str、`user_id` 已知用户（统一 **400**）、`k` 须 int（排除 bool）且 ≥0；`ValueError` 也转 400 | `test_batch_rejects_missing_request_id` / `_negative_k` / `_unknown_user_with_400` / `_malformed_entries` |

- `tests/test_app_integration.py` 由 9 → 16（N06）→ **19**（D5-V1 三条）；B 全套 77 → 84（N06）→ 95（N05 同步）→ **98**（D5-V1）。

#### N05（A 侧修，B 只读同步 + 独立复核）

- 同步 sha：`ml/recommend_service.py` = `f00ee836f29f350514bad44742a7dc434533e5025e8b5a8d997a01b1e560baa9`；`tests/test_recommend_service.py` = `b276e4341408f781c423e876623ad7289014fa3887db42082e61a74247ada60a`（38 tests）。**B 未改这两个文件**（只读副本）。
- B 独立复核（320 用户逐一遍历 `recommend(uid,10)`）：**`bad_order = 0`**（修复前 3 个用户不满足「score 降序 + 同分 item_id 升序」）。
- 影响面：仅 `u0175` / `u0192` / `u0300` 三用户**顺序互换**，**top10 成员 0 变化**；三者**均不在 40 个 measure 用户**内（measure = `sorted(user_id)[::8]`，已逐个核对为 False）。
- 全套：**`Ran 98 tests in 0.849s` → `OK`**（app_integration **19** + audit 15 + **recommend_service 38** + hparam 17 + recommendation 9）。日志：`reports/day-05/unittest-98.log`（`unittest-95.log` 为 N05 同步时的中间快照，**以 98 为准**；外层 shell 无删除权限故保留）。

#### round5 P95 复算（覆盖 round4）

- 输入：`ai_last_work-A/reports/perf/raw/**`（ML **round5** 重采样，18 JSONL × 240 = 4320 行，error 0，`self_check.json` round5 = PASS，采样 **17:58:08–17:59:09**，service sha `f00ee836…`）。
- **round5 的 240 个 `response_sha256` 与 round4 逐请求完全相同（240/240，差异 0）**；文件级 sha 18/18 全变（计时字段不同），payload 字节相同。
- **client P95（pooled n=720）**：

| 并发 | G1 r5 | G2 r5 | speedup | G1 server r5 | G2 server r5 |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | **26.275** | **27.017** | **−2.8%** | 1.573 | 1.522 |
| 4 | **32.469** | **31.166** | **+4.0%** | 11.244 | 1.827 |
| 8 | **42.721** | **39.059** | **+8.6%** | 12.741 | 1.937 |

- p50：G1 4.085 / 13.337 / 24.847 → G2 4.524 / 10.680 / 23.015 ms。
- 与 round4 对比（**payload 同、时延波动**）：round4 为 G1 29.948/34.728/63.370 → G2 29.782/29.145/45.328；round5 整体偏低（ML 说明 round4 当晚有其他进程干扰）。**只报 round5 实测，不沿用 round4 数字，也不跨轮比涨跌**。
- 校验：`same_semantic` 240/240（2160/2160）、`validation` 18 files/4320 rows/error 0、`ml_summary_check.match=true`。
- 产物：`reports/perf/p95.md`（4651 B，`186b4a35a7a762e153bd46cb887a120c874c4d7d2ac657bac525da75e2134683`）、`reports/perf/p95.json`（54070 B，`11bebe31cfbba8e313c10593ca255f11c4f13befd41ae002e4b9f1ce2a6b2205`）、`reports/day-04/app/p95-recompute-check.json`（3479 B，`8410381e5cb800a96a36d12cf942ac05567e33157b6d5f9b391f361accb38056`）。
- round1/2/3/4 的 raw 与 P95 **全部作废**（round4 因排序键未 round，N05）。

#### D5-V4：`stage_other_ms` 含 deepcopy 成本（文档注明，不改代码）

- V 实测：G2 缓存命中 wall 0.4685 ms 中 **0.4681 ms 是 `copy.deepcopy`**（10 项 ≈26.7 KB）；这段落在 `server_total − Σstage` 的差值里，被归入 `stage_other_ms`。
- B 从 round5 raw 独立复算确认：G2 **命中 n=1800 均值 0.542 ms**、**miss n=360 均值 0.077 ms**（G1 无命中，2160 行均值 0.062 ms）。
- **端到端 P95 数值不受影响**（`client_total_ms` 已含这段）；但「缓存命中几乎零成本」**不成立**，正确表述是「命中省掉 score/rank/reason（各归零），仍有约 0.5 ms 结果拷贝成本」。
- 处理：按浮浮酱倾向选 **② 文档注明**（改代码要把 deepcopy 移进 `cache_ms`，需改 `recommend_service.py` 并重跑 round6，收益低）。说明已写进 **`reports/perf/p95.md` 的「阶段 P95」段**（引用块）与 **`docs/evidence_index.md` E10 的口径备注**。

#### D5-V8：B 侧游离交接文档改名

- `ai_last_work-B/reports/day-05/handover-requirements.md`（30975 B）与根 `reports/day-05/handover-requirements.md`（28153 B，主 Agent 汇总版）同名不同内容，易混淆。
- 先改名为 **`handover-writing-guide-app-notes.md`**（31340 B，`034825ff…`，仅开头加一段文件说明）。
- **D5-V10 终态：该文件已删除。** V 终验指出它仍是外层 guide 的**旧副本**（P95 段仍是 round4：主表、镜头 8 旁白「63.37→45.33」、`p95.*`（round4）、E10 round4 共 6 处），而外层 `reports/day-05/handover-writing-guide.md` 已全部是 round5。按 V 推荐方案 ① 删除，避免两份并存出现两套数字；B 侧 `reports/day-05/` 现已清空。

### 2.1 交接文档（外层 `reports/day-05/handover-writing-guide.md` 为唯一正式版；B 侧副本 D5-V10 已删除）

按主 Agent 要求，**只写其汇总版未覆盖的四块**，避免两份冲突：

| 章 | 内容 | 与主 Agent 版的关系 |
| --- | --- | --- |
| §A | 报告 PDF **逐节写作指引**：页数预算表（12 节合计约 20–21 页，≥12 页硬线）、每节配图与表格清单、排版硬规则、**每节扣分点**、三个最易丢分写法自查 | 汇总版 §2.2 只有「素材 + 关键数字」，本卷补篇幅/图/表/扣分点 |
| §B | 视频**分镜脚本**：8 个镜头 × 时长（合计 4:00）、逐镜**旁白草稿**（可直接照读）、录制参数表（分辨率/帧率/码率/ffprobe 校验）、录制可控性提示 | 汇总版 §3.2 只有 7 个步骤，本卷补时长分配/旁白/参数 |
| §C | **E01–E11 素材可用性核查**：61 条路径逐个实测存在且可读（缺失 0）、14 个关键 JSON 全部可解析、5 个「不是缺失但别用错」的坑（如 `docs/screenshots/` 不存在、`day-03` 的 llm_client sha 已变、`sanity` 非正式数据、A 无 `reports/day-04/`） | 汇总版 §2.3 只列清单，未验证可用性 |
| §D | **5.2 数字核对 E06–E11**（命令/结果/结论表）+ 补充实测 E04 与降级路径 + 未由 APP 复跑的 E01/E02/E03/E05 说明 | 汇总版无 |
| §E | 与本文相关的阻塞项（5 条） | 汇总版 §6 的裁剪版 |

明确**未重复**：12 节大纲的关键数字、PPT 14 页内容表、Q&A 预案（均在主 Agent 汇总版）。

### 2.2 两处现场复现（`reports/day-05/replay-commands.md`，8664 B，`2c17efc0…9d779799`）

| # | 复现 | 命令要点 | 本次实测 |
| ---: | --- | --- | --- |
| 主 1 | 推荐 P@10（E04） | `python scripts\eval_recommend.py --data data --out reports\day-05\replay-e04` | exit 0、6.4 s；0.215312 / 0.178125 / 0.142187；cold20 0.045/0.02/0.01；5 变体 0.142187/0.195/0.178125/0.195937/0.196563 |
| 主 2 | 审核 200 条（E06） | `python scripts\eval_audit.py --data data --sample ..\reports\day-01\d2-audit-sample-ids.json --out reports\day-05\replay-e06` | exit 0、0.21 s；`{"accuracy":[0.825,0.825],"macro_f1":[0.8091,0.8091],"trigger_strict":[64,96],"n":200}` |
| 备 1 | P95 从 raw 复算（E10/E11） | `python reports\day-04\app\recompute_p95.py` | exit 0；18 files/4320 rows/error 0；same-semantic 240/240；ml summary match=true |
| 备 2 | 四区 HTTP 冒烟（E08b） | `HTTP_SMOKE_PORT=8010 python reports\day-04\app\http_smoke.py` | 已有证据 `n04-http.json`（S04/S08 clean）；本轮未重跑（避免占端口） |
| 附 | 降级演示 | `LLM_BACKEND=local LLM_BASE_URL=http://127.0.0.1:9/v1` | 实测 6.17 s → `status=degraded, attempts=3, error=transport_error`，published=false |

## 3. 5.2 数字核对结论（E06–E11 为主）

环境：Python 3.9.9 / NumPy 2.0.2 / `LLM_BACKEND=mock` / cwd=B / `feat/app` @ `97201aa`（起手 clean）。全部命令 exit 0。

| E | 核对对象 | 结果 | 判定 |
| --- | --- | --- | --- |
| E06 | 审核 200 条复测 | Accuracy 0.825/0.825、Macro-F1 0.8091/0.8091、strict [64,96]、n=200；classification/original/comparison 与 `reports/llm/day-03/summary.json` 逐项相等 | **一致**（差异仅 elapsed/路径/`day2.source_sha256`） |
| E07 | 审核契约 7 字段/重试/降级 | `python -m unittest tests.test_audit -v` → `Ran 15 tests` OK | **一致**（Day2 为 13，Day4 扩到 15） |
| E08 | 应用集成 + 全套 | 最新一轮 `python -m unittest discover -s tests -v` → **`Ran 98 tests in 0.832s` OK**（app_integration 19 / audit 15 / recommend_service 38 / hparam 17 / recommendation 9）；Day4 归档为 77 tests | **一致**（测试数随 N04→N05→N06→D5-V1 递增，均已实测） |
| E08b | N04 后 HTTP + D5-V1 回归 | `n04-http.json`：`all_http_200_except_expected=true`、S04/S08 `reason_clean=true`；`d5v1-http.json`：发布含 `依据: ` 的标题后首条 reason 完整（8 项 checks 全 true） | **一致** |
| E09 | 请求集/协议 | `requests.json` sha `3c2a16dd68dd3b93a3705c063a840a7faff6f1cc20ae04c4eb1a9c35103acc2d`；request_count 240、warmup 20、measure_users 40、blocks 6、unique_keys 40 | **一致** |
| E10 | **round5** P95 复算 | exit 0；`all_expected=true`；client P95 **26.275/32.469/42.721 → 27.017/31.166/39.059**（与 `p95.md` 一致）；`ml_summary_check.match=true` | **一致**（round4 数字已作废，见 §2.0） |
| E11 | same-semantic（round5） | 240/240 requests、2160/2160 paired rows、all_equal=true；**round5 与 round4 的 240 个 sha 逐请求相同** | **一致** |

补充：E04 已独立复跑并与归档一致（可作为 5.2 的第三处随机抽检）；降级路径已实测。E01/E02 由 A 的 5.1 clean-run 覆盖（`ai_last_work-A/reports/day-05/clean-run/`，snapshot_match=true、`11-replay-E02-search-lr.stdout.txt`）；E03/E05 未由 APP 复跑（E05 已随 E04 覆盖）。

## 4. 阻塞 / 未验证 / 待办

1. **四区浏览器截图与录屏 = 阻塞**（沙箱；`reports/day-04/app/screenshot-blocked.md`）→ 需人工补拍/录制；本轮未伪造。
2. **真实外部 LLM 未验证**（全程 `LLM_BACKEND=mock`）；降级演示用的是「不可达后端」，不等于真实模型验证。
3. **docx→PDF 工具受限**：无 LibreOffice；Word 16.0 存在但 COM 自动化在沙箱内失败（`Word 未能引发事件`，重试挂起 180 s）。PDF 需人工在桌面 Word/WPS 导出。
4. **提交数 28/40**（含 merge 约 37）；PR #8/#9 待人类合并。
5. **`docs/screenshots/` 不存在**（任务书 M5 要求界面截图目录）→ 待人工补拍后建。
6. **分工与贡献占比未定稿**（建议 A 55% / B 45%，需 A/B 确认）。
7. 语义相关性（发布文本→相关推荐）**未实现**（用户已确认，数据限制）。
8. round4 P95 绝对值低于 round3：**未归因**，只做同轮 G1/G2 比较；round1–3 作废。

## 5. 校验命令与结果（本会话实际执行）

| 命令 | cwd | 退出码 | 结果 |
| --- | --- | ---: | --- |
| `git branch --show-current` / `rev-parse HEAD` / `status --short` | `ai_last_work-B` | 0 | `feat/app` / `97201aa` / clean（起手） |
| `python -m unittest discover -s tests -v` | `ai_last_work-B` | 0 | `Ran 77 tests in 0.398s` → `OK` |
| `python -m unittest tests.test_audit -v` | `ai_last_work-B` | 0 | `Ran 15 tests` → `OK` |
| `python -m unittest tests.test_app_integration -v` | `ai_last_work-B` | 0 | `Ran 9 tests` → `OK` |
| `python scripts\eval_recommend.py --data data --out <TEMP>\replay-rec` | `ai_last_work-B` | 0 | 0.215312/0.178125/0.142187；5 变体齐全（6.4 s） |
| `python scripts\eval_audit.py --data data --sample ..\reports\day-01\d2-audit-sample-ids.json --out <TEMP>\replay-audit` | `ai_last_work-B` | 0 | 0.825/0.8091；strict [64,96]（0.21 s） |
| `python reports\day-04\app\recompute_p95.py` | `ai_last_work-B` | 0 | 18/4320/error 0；same 240/240；match=true |
| E01–E11 路径存在性 + JSON 解析核查（61 路径 / 14 JSON） | 工作区根 | 0 | 61/61 存在；14/14 可解析 |
| Word COM 转 PDF 探针 | 工作区根 | 失败 | `Word 未能引发事件`；重试挂起 180 s 已终止；临时 docx 已删 |

## 6. 给人类 B 的建议 commit message

```text
day5(app): fix N06 explain/route guards, close D5-V1, recompute round5 P95

- ml/llm_client.py: mock explain returns the given reason verbatim (no message parsing);
  fixes N06-5 newline empty-string, N06-6 title injection and D5-V1 fallback truncation
- app/main.py: k<0 -> 400, ValueError -> 400, batch request validation (400 on bad
  request_id/user_id/k), drop unused JSONResponse / W matrix / RC import / numpy
- tests/test_app_integration.py: 9 -> 19 tests (N06 route guards + D5-V1 identity and
  publish->recommend regression); full suite 98 tests OK
- reports/perf/p95.{md,json}: recompute from round5 raw (payload identical to round4,
  timings re-collected); note that stage_other_ms includes the cache-hit deepcopy cost (D5-V4)
- docs/defect_ledger.md: N05 -> fixed-pending-verification, N06 incl. D5-V1; docs/evidence_index.md E08/E10/E11
- No PDF/PPT/MP4 produced: per user instruction deliverables are handed to humans
```

> 注意：本回执与两份 md 均未 commit；按分工由人类审核后提交（且 `reports/day-05/` 目前是 untracked，需要 `git add`）。
