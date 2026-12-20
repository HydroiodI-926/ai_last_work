# Day 5 · ML Engineer 回执（5.1 干净副本复跑 + 5.2 协助核对）

| 属性 | 内容 |
| --- | --- |
| 任务 | 5.1（干净检出复跑）、5.2 协助（E01–E11 数字核对 + 两处现场复跑） |
| 执行 | ML Engineer |
| 日期 | 2026-12-20 |
| 工作目录 | `E:\pyproject\ai_last_work\ai_last_work-A` |
| 运行时 | `E:\pyproject\ai_last_work\.venv\Scripts\python.exe` — Python 3.9.9 / NumPy 2.0.2 / `LLM_BACKEND=mock` |
| 结论 | 数据快照可复现（6/6 sha 相同）、干净副本 **66 tests OK**、离线实验与归档数字**逐位一致**；四区 HTTP 在 A（基线）与 B（集成）各跑一次 |

---

## 0. 起手 git 原文

```text
$ git branch --show-current
feat/ml
$ git rev-parse HEAD
6100f430fb73e040d6f18a1ac62ea2f4cf8729c8
$ git status --short
（空，0 行，clean）
```

收尾时：`git status --short` = `?? reports/day-05/`（仅本轮新增目录）；HEAD 未变；`data/*.csv` 六份 sha 未变
（A 侧数据未被覆盖——重建只在干净副本内做）。**未 git add/commit/push**。

## 1. 干净副本

```powershell
robocopy "E:\pyproject\ai_last_work\ai_last_work-A" "<TEMP>\day5clean\A" /E `
  /XD .git __pycache__ "reports\perf\raw" "reports\day-05" /XF *.pyc
```

- 源 HEAD `6100f43`；副本 **198 文件 / 2,317,941 字节**。
- 排除核对：无 `.git`、`__pycache__` 0 个、无 `reports/perf/raw`（原始 4.5 MB 采样未带入）、无 `reports/day-05`。
- **路径偏差（如实）**：任务书的 `C:\Users\10556\AppData\Local\Temp\day5clean\A` 被沙箱拒写
  （`PermissionError`，`New-Item`/`robocopy` 均失败），改用本会话可写的 TEMP 根
  **`C:\Users\10556\AppData\Local\Temp\dsh-uWNAqB\day5clean\A`**（仍为系统临时目录、不在任何 git 工作树内）。
  记录：`clean-run/00-clean-copy.json`。
- 第一次 robocopy 因「目标在源目录内」递归膨胀（26k 文件），已终止并删除；改到 TEMP 后正常。

## 2. 命令与退出码（cwd = 干净副本；全部实跑）

| # | 命令 | exit | 耗时 | 关键结果 |
| --- | --- | ---: | ---: | --- |
| 1 | `python scripts/gen_data.py --out data --seed 20260101` | **0** | 3.23 s | `users=320 items=60 social=971 interactions=5290 texts=900`；**六份 sha 6/6 与 Day1 相同**，`snapshot_id` 仍 `b30d6627…c86b` |
| 2 | `python ml/train.py --all` | **0** | 4.7 s | 分类 675/225、最优 0.8999；K-Means k=2/0.1432；推荐 itemknn .2153、mf .1781、**socialmf .195（F07 修后，预期）**；审核 .825/.8091 |
| 3 | `python -m unittest discover -s tests -v` | **0** | 0.67 s | **Ran 66 tests … OK** |
| 4 | `python scripts/search_lr.py --data data --config configs/hparam.json --out reports/hparam` | **0** | 6.86 s | 30 combos 全 ok；**lr02**（l2=0.0001,lr=0.1）val_f1 **0.917762**、test **0.899862** |
| 5 | `python scripts/search_kmeans.py --data data --config configs/hparam.json --out reports/hparam` | **0** | 1.92 s | 30 combos；**k=2**，mean silhouette **0.143347** |
| 6 | `python scripts/eval_recommend.py --data data --out reports/rec` | **0** | 6.3 s | .215312/.178125/.142187；cold20 .045/.02/.01；split 4320/970/317/20/17 |
| 7 | `python scripts/eval_audit.py --data data --sample <root>\reports\day-01\d2-audit-sample-ids.json --out reports/llm/day-03 --original <root>\campus_llm_app\ml\llm_client.py` | **0** | 0.2 s | Acc .825/.825、F1 .8091/.8091、trigger strict 64→96、union 77→96（n=200） |
| 8 | `python <clean-run>\http_smoke.py --repo <clean A> --port 8010 --out 08-http-smoke-A.json` | **0** | 2.3 s | A 基线四区：通路 OK，但无 reason_basis/content_version/batch（F09/F10 未实现） |
| 9 | 同上 `--repo ai_last_work-B --port 8011` | **0** | 2.3 s | B 集成版四区 **全绿** |
| 10 | **复跑 E04** `eval_recommend.py`（第 2 次） | **0** | 5.4 s | 与第 1 次逐位相同 |
| 11 | **复跑 E02** `search_lr.py`（第 2 次） | **0** | 5.17 s | winner 仍 **lr02**、0.917762 / 0.899862 |

原始输出全部落 `clean-run/`（见 §6）。B 侧 `unittest discover` → **Ran 77 tests OK**（集成版含 `test_app_integration.py`）。

## 3. 数字核对（5.2，E01–E11）

`clean-run/number-audit-ml.md` 逐条列出。**11/11 条可核对项全部一致，0 处数字偏差**：

| ID | 核对方式 | 结果 |
| --- | --- | --- |
| E01 | 干净副本重生成 → 6 份 sha 比对 Day1 snapshot | **一致**（snapshot_id 相同） |
| E02 | `search_lr.py` 重跑 | **一致**（lr02 / 0.917762 / 0.899862 / evaluated_times=1） |
| E03 | `search_kmeans.py` 重跑 | **一致**（k=2 / 0.143347） |
| E04 | `eval_recommend.py` 两次跑 | **一致**（.215312/.178125/.142187；cold .045/.02/.01） |
| E05 | 变体 5 个 + `test_recommendation.py` | **一致** |
| E06 | `eval_audit.py` 复测 200 条 | **一致**（含 trigger strict 64→96） |
| E07 | `test_audit.py` 13 tests | **一致** |
| E08 | B 侧 `unittest discover` | **一致（跨副本）**：77 tests OK |
| E08b | B 侧真实 uvicorn + urllib 四区 | **一致**：items 61 / cv 1 / i0061 进 top10 / 拦截 false / batch 200 / N04 reason 10/10 |
| E09 | `requests.json` sha + 字段 | **一致**（`3c2a16dd…`、240/20/[1,4,8]/240/40） |
| E10 | A round5 `summary.json` p95 vs B `p95.json.comparison` | **一致（跨副本，round5）**（G1→G2 client **26.275/32.469/42.721 → 27.017/31.166/39.059**；server 1.573/11.244/12.741 → 1.522/1.827/1.937） |
| E11 | A `same_semantic.json` | **一致**（240/240，0 mismatch）；round1–4 作废，round5 唯一有效；round5 与 round4 的 240 个 `response_sha256` 相同 |

> **轮次说明（重要）**：上表 E10/E11 为 **round5**（2026-12-20 17:58–17:59，服务 sha `f00ee836…`）。
> 本节写作时（Day 5 上午）4.4 还是 round4；当日 17:59 重采样为 round5 后，**round4 的 P95
> （29.948/34.728/63.370 → 29.782/29.145/45.328）已作废**，只在 §10.4 作历史对照保留并标注。
> 依据：`reports/day-05/p95-round-correction.md`、`reports/perf/raw/superseded_attempt.json`。

## 4. 四区 HTTP 结论

- **A 副本（基线 app）**：`login 200 / unknown 404 / publish 正常 200 published:true / 拦截 200 published:false / 过短 400 /
  recommend 200（10 条）/ audit 200（2 条）/ stats 200` 全部按基线工作；但
  `reason_basis=false`、`content_version=null`、`/api/recommend/batch=404`、
  **发布后推荐与发布前完全相同**（`recommend_after_equals_before=true`，F10 症状）、
  reason 仍是 `因为你关注与你关注方向相近的《讲座信息》内容，所以为你推荐。`（无依据类别通用句）。
- **B 副本（集成版）**：全绿 —— `items 61`、`content_version 1`、新项 `i0061` 进 top10 第 1 位、
  拦截 `published:false` 不 bump、`batch 200`、10/10 reason 通过 N04 检查（无 `。，`/`。所以`/`关注你互动过`，
  **恰好 1 个「。」**，含被推荐项 title）、`reason_basis` 可核验。
- **说明**：A 副本 `app/main.py` 是基线原版（F09 `R[i,j] > 0` 仍在），因为 `app/main.py` 归 B 所有、A 从未改它。
  所以「四区集成验收」只能在 B 上做，本轮已做并留证。**这不是缺陷，是分支分工。**

## 5. 偏差 / 未做（如实）

| 项 | 状态 | 原因 |
| --- | --- | --- |
| 副本路径 `Temp\day5clean` | **偏差** | 沙箱拒写该目录，改用 `Temp\dsh-uWNAqB\day5clean`（系统临时目录，隔离等价） |
| A 副本 app 为基线版 | **说明，非缺陷** | `app/main.py` 归 B；A 未改。四区集成在 B 验证 |
| `eval_audit.py` 默认路径不可移植 | **限制** | 干净副本无同级 `campus_llm_app/`、无 `reports/day-01/`，须显式 `--sample`/`--original`；建议补进 `docs/evidence_index.md` E06（文档归 B/主 Agent，我未改） |
| E10 从 raw 独立重算 P95 | **未做** | 分工归 APP；本轮只做交叉核对（B `p95.json` vs ML `summary.json`，逐位相同） |
| 浏览器 UI 截图 | **未做** | 沙箱无浏览器；与 Day4 `screenshot-blocked.md` 状态一致 |
| 真实外部 LLM | **未验证** | 无 API key/网络，全程 `LLM_BACKEND=mock` |
| 教师原版 G0 对照 | **未复跑** | 协议 §2 明确语义不同、不得用于收益计算 |

## 6. 产物路径

`ai_last_work-A/reports/day-05/clean-run/`：

```
00-clean-copy.json                 副本元信息（路径偏差、排除项、198 文件）
01-gen-data.stdout.txt             gen_data 输出
01-gen-data.sha256.json            六份 sha + snapshot_id 比对
02-train-all.stdout.txt
03-unittest.stdout.txt             66 tests 全文
04-search-lr.stdout.txt
05-search-kmeans.stdout.txt
06-eval-recommend.stdout.txt
07-eval-audit.stdout.txt
08-http-smoke-A.json (+ .app.log)          A 基线四区
09-http-smoke-B-integrated.json (+ .app.log) B 集成四区
10-replay-E04-eval-recommend.stdout.txt
11-replay-E02-search-lr.stdout.txt
http_smoke.py                      四区冒烟脚本（urllib，自动起停 app，可指定端口）
number-audit-ml.md                 E01–E11 逐条核对
report.md                          5.1 完整报告
```

干净副本本体（临时目录，不入库）：`C:\Users\10556\AppData\Local\Temp\dsh-uWNAqB\day5clean\A`。

## 7. 给人类 A 的建议 commit message

`day5(ml): clean-checkout replay report, data snapshot verification and E01-E11 number audit`

## 8. 写入范围声明

本轮只写：`ai_last_work-A/reports/day-05/clean-run/**`（新目录）与根 `reports/day-05/ml-receipt.md`。
未改源码、`data/*.csv`、`docs/`、其他 reports、B 的任何文件；未 git add/commit/push。

---

## 9. 追加 N05 + N06（Day 5 代码修复；**未重跑 4.4**）

### 9.1 N05 — 排序键与 `docs/api.md:181` 不一致

**问题**：契约「按 `score` 降序，同分按 `item_id` 升序」，而 `score` 在同文档定义为 `round(float(S[i,j]),4)`；
实现却用**未舍入 float64** 排序。后果：3 个用户出现「返回的 4 位 score 相同却没按 item_id 升序」。

**修法（用户裁决方案 A）**：排序键改为 `(-round(eff[j], 4), self.items[j]["item_id"])`；
`_fallback_score` 本就返回 4 位，动态项天然一致。`rank_candidates()` 同步改为 `(-round(score,4), item_id)`（N06-4）。

**修复前后对比（实测）**：

| 用户 | 修复前（未舍入排序） | 修复后（4 位排序） | 成员 | 顺序 |
| --- | --- | --- | --- | --- |
| `u0175` | i0048, i0054, **i0029, i0018**, i0023, i0059, i0013, i0028, i0009, i0053 | i0048, i0054, **i0018, i0029**, i0023, i0059, i0013, i0028, i0009, i0053 | **不变** | 变（i0018/i0029 互换） |
| `u0192` | i0029, i0054, **i0059, i0049**, i0003, i0024, i0044, i0004, i0013, i0038 | i0029, i0054, **i0049, i0059**, i0003, i0024, i0044, i0004, i0013, i0038 | **不变** | 变（i0049/i0059 互换） |
| `u0300` | i0044, i0059, i0054, i0003, i0018, i0023, i0048, i0053, **i0028, i0013** | i0044, i0059, i0054, i0003, i0018, i0023, i0048, i0053, **i0013, i0028** | **不变** | 变（i0013/i0028 互换） |

- 三对的 4 位 score 确实相同：u0175 `i0018/i0029` 均 **7.3507**；u0192 `i0049/i0059` 均 **6.0653**；u0300 `i0013/i0028` 均 **2.6526**。
- **320 用户全量自查**：`[(-score, item_id)] == sorted(...)` → **bad_order = 0**（修复前 3）。
- **全部 320 用户里只有这 3 个用户的 top10 顺序变化；top10 成员 0 变化**（第 10 名附近无同分替换）。

### 9.2 N06-1 — `k<0` 返回错误条数

| k | 修复前 | 修复后 |
| ---: | --- | --- |
| `-1` | 返回 **25 条**（`cand[:-1]` 负数切片） | **`ValueError("k must be >= 0")`** |
| `0` | `[]` | `[]`（保持） |
| `1000` | 26 条（全部候选） | 26 条（保持） |

APP 路由层把 `ValueError` 转 400 属 B 侧，本轮只在核心抛。

### 9.3 N06-2 — 缓存返回同一对象引用

| 场景 | 修复前 | 修复后 |
| --- | --- | --- |
| `out=recommend('u0025',5); out[0]['score']=-999` 后再取 | **-999 被持久化** | 仍为 **13.5374**（原值） |
| 同上改 `reason_basis[0]['contribution']=-1` | -1 被持久化 | 仍为 `0.6466348767280579` |
| 同上改 `item_id='HACK'` | 被持久化 | 仍为 `i0007` |
| 两次调用的返回对象 | 同一 list/同一 dict | `a is not b`、`a[0] is not b[0]`，内容相等 |

修法：命中时 `return copy.deepcopy(hit)`，写入时 `self.cache[ckey] = copy.deepcopy(out)`
（两条路径都要挡：miss 时返回的 `out` 与缓存原本是同一对象）。

### 9.4 N06-3 — `add_item` 后 base 相似度块并非逐位不变（文档澄清，非 bug）

`S2 = masked_similarity(rec)` 在扩边后对 **61 列**重新取 top30，`S2[:60,:60]` 与扩边前不逐位相等，
`u0025`/`u0033` 的基础分数会变。这是 topk 掩码固有语义，不是缺陷；`new_item_priority` 仍保证新项排第 1。

**文档位置**：`reports/day-04/ml-core-contract.md` **§4「`add_item` 的状态变化」** 中新增 `> **N06-3（澄清，不是 bug）**` 引用块
（在「已知边界：`add_item` 后 `masked_similarity(rec)` 重新计算…」段之后）。
代码未改；测试 `test_add_item_state_and_extension` 保留现状（不要求 base 块相等）。

### 9.5 N06-4 — `rank_candidates()` 口径

该辅助函数对外用于复算/测试，已同步为 `(-round(score,4), item_id)`，docstring 注明与 `docs/api.md:181` 同口径。
测试 `test_rank_helper_uses_rounded_score`：`1.00004` vs `1.00003`（4 位都 1.0）→ 按 item_id 升序返回。

### 9.6 测试与文件

| 项 | 值 |
| --- | --- |
| `python -m unittest tests.test_recommend_service -v` | **exit 0，Ran 38 tests OK**（原 27 → 38，新增 11 条） |
| `python -m unittest discover -s tests -v` | **exit 0，Ran 77 tests OK** |
| `ml/recommend_service.py` | 16204 B · sha256 `f00ee836f29f350514bad44742a7dc434533e5025e8b5a8d997a01b1e560baa9` |
| `tests/test_recommend_service.py` | 33552 B · sha256 `b276e4341408f781c423e876623ad7289014fa3887db42082e61a74247ada60a` |
| `reports/day-04/ml-core-contract.md` | 17497 B · sha256 `f5eefd4346ddcaea370e29ff5945143d4d5dc75b7fbd7a3d3e0a68bf84306384` |

新增测试：`test_order_uses_rounded_score_then_item_id`、`test_order_regression_u0175_u0192_u0300`、
`test_order_membership_unchanged_for_three_users`、`test_rank_helper_uses_rounded_score`、
`KArgumentTest`（4 条：负 k / k=0 / k=1000 / k=候选数）、`CacheIsolationTest`（3 条：改 miss 结果 / 改 hit 结果 / 对象不共享）。
原始输出：`clean-run/12-n05n06-service-tests.stdout.txt`、`clean-run/12-n05n06-unittest-all.stdout.txt`。

### 9.7 未做

- **未重跑 4.4**（按指示）。待主 Agent 同步 A 的新文件到 B 后跑 round5。

> ⚠ **重要更正（预期与实测不一致）**：派单里预计「3 个用户的 top10 顺序会变 → 部分 `response_sha256` 会变」。
> 实测：`u0175`、`u0192`、`u0300` **都不在** `reports/perf/requests.json` 的 40 个 measure 用户里
> （measure 用户是 `sorted(user_id)[::8]`：u0001, u0009, u0017, u0025, … u0297, u0305, u0313）。
> 对 40 个 measure 用户逐个比对修复前后 top10：**payload 变化 0 个**。
> 因此 **round5 的 240 个 `response_sha256` 预期与 round4 完全相同**（same-semantic 仍应 240/240）。
> 若 round5 出现 sha 变化，说明还有别的差异，需要单独查。
- 未改 `ml/recommend.py`（离线评估口径冻结）、未改 B、未改 data/docs。

---

## 10. 4.4 round5（N05+N06 后重采样）— **预测被证实**

### 10.1 关键结论

- **round5 的 240 个 `response_sha256` 与 round4 完全相同：相同 240 / 不同 0。**
  逐条比对 `reports/perf/raw/_prev_round4_snapshot.json` 的 `response_sha256_by_request`。
- 即：N05 只影响 `u0175`/`u0192`/`u0300` 的 top10 顺序，而**这 3 个用户都不在 40 个 measure 用户里**
  （measure = `sorted(user_id)[::8]`），所以 240 条计时请求的 payload 一个字节都没变。
- 因此 **P95 无需因 N05 重算**：APP 可直接复用现有 `p95.json` 的结论（payload 同）；
  但 raw 已换（计时重新采集），APP 若按流程复算一遍，量级应一致（见 §10.4）。

### 10.2 运行

| 项 | 值 |
| --- | --- |
| 服务版本 | `ml/recommend_service.py` sha256 **`f00ee836f29f350514bad44742a7dc434533e5025e8b5a8d997a01b1e560baa9`**（A/B 一致） |
| 测试版本 | `tests/test_recommend_service.py` sha256 **`b276e4341408f781c423e876623ad7289014fa3887db42082e61a74247ada60a`** |
| 命令 | `cd E:\pyproject\ai_last_work; .venv\Scripts\python.exe reports\day-04\sampling\run_sampling.py` |
| 退出码 / 耗时 | **0** / **62.1 s** |
| 时间窗口 | **2026-12-20 17:58:08 → 17:59:09 +08:00** |
| app 进程 | 18 个新进程（`run-metadata.json.app_pids`），每 run 一个，20 warmup 丢弃 + 240 计时 |
| 端口 | 8000（启动前确认无 LISTENING） |

### 10.3 自查（`self_check.json` → PASS）

| 项 | 值 |
| --- | --- |
| 文件 / 行数 | **18 / 4320**（每文件 240 行） |
| HTTP / error | 200 = 4320、non-200 = 0、**error = 0** |
| content_version | `0: 4320` |
| cache_hit | G1 `False:2160`（True 0）；G2 block0 `False:360`、block1-5 `True:1800` |
| hit 行 explain≠0 | 0 |
| explain 合计 | G1 **20142** / G2 **3357** |
| G1 explain=0 行 | 108，全部是空响应 `[]` |
| **same-semantic** | **240/240**（0 mismatch；by block 40/40 ×6） |
| server/stage null | 0 / 0 |

### 10.4 与 round4 的时延对照（**历史对照，round4 已作废，不得引用为结论**）

> 下表左列 round4 行仅用于说明「同一协议下量级一致」，**round4 已于 N05 后作废**
> （见 `reports/day-05/p95-round-correction.md` §3.1）。**有效数字只有 round5 行**。

| 组 | c=1 p50/p95 | c=4 p50/p95 | c=8 p50/p95 |
| --- | --- | --- | --- |
| ~~G1 round4（作废）~~ | ~~6.178 / 29.948~~ | ~~15.438 / 34.728~~ | ~~39.769 / 63.370~~ |
| **G1 round5** | **4.085 / 26.275** | **13.337 / 32.469** | **24.847 / 42.721** |
| ~~G2 round4（作废）~~ | ~~5.837 / 29.782~~ | ~~12.921 / 29.145~~ | ~~24.375 / 45.328~~ |
| **G2 round5** | **4.524 / 27.017** | **10.680 / 31.166** | **23.015 / 39.059** |

- **有效数字只有 round5 行**：G1→G2 client P95 **26.275/32.469/42.721 → 27.017/31.166/39.059**
  （−2.8% / +4.0% / +8.6%）；server P95 1.573/11.244/12.741 → 1.522/1.827/1.937。
  c1 为负（−2.8%）如实列出。
- 量级一致（同机同协议）；round4 的 c8 G1 p95 偏高属当晚机器负载（round4 期间有其它进程）。
- **P95 结论归 APP 复算**（`reports/perf/p95.{md,json}` 已按 round5 更新）；此处只报原始采集。

### 10.5 关键 sha（`ai_last_work-A/reports/perf/raw/`）

| 文件 | bytes | sha256 |
| --- | ---: | --- |
| `day4-opt-off/summary.json` | 8919 | `679f7757de3fa872174f64b8fa45618ade66498a02f93bf8f54d1b9afc232f1f` |
| `day4-opt-on/summary.json` | 8906 | `24ab32b712119a49b3ac423f8a7edd8af1b630d9567ae01f38ce122ea31754a1` |
| `run-metadata.json` | 24796 | `afbcef4d70b984df23788b394ad9a83ffc6c4211128a03fc6cbe8f421086ac3c` |
| `self_check.json` | 1751 | `4fed05febe4ecef36e22371d73016742a3c49d76b4d62518c095b43f906a5eb0` |
| `same_semantic.json` | 803 | `184a37f23fe3d2a819457dfbcf369e0ad7f51238b733a05f04d115ba7e7f646e` |
| `manifest_sha256.csv`（86 条） | 9222 | `e25ec4be58397ba0b495662bb77e496980328af579c785bb94c76941cbdaeb5a` |
| `README.json` | 1701 | `cf495fd6fa5a9b120579a137ed6843f4cf289e6c421a9a7a0745d50058d091d0` |
| `superseded_attempt.json` | 57653 | `91f40cd36d69e730b41e5d7533835c5c560f3ac2b14fedeb62a533a401113f5f` |
| `sampling_stdout.txt` | 2328 | `739d72c9f26383b60d03d5486cd165e42fd7ca82cbeed596228ed0460d404ac7` |

### 10.6 作废轮次

`superseded_attempt.json` 现含 **round1 / round2 / round3 / round4 全 VOID**，round5 为唯一有效 raw：

| round | 时间 | 作废原因 |
| --- | --- | --- |
| 1 | 12-19 20:17–20:19 | same-semantic 234/240（float32 row-dot 1 ulp） |
| 2 | 12-19 20:24–20:27 | float32 精度未达 1e-6（V1 裁决） |
| 3 | 12-19 21:00–21:02 | float64 但 N04 前旧 reason |
| 4 | 12-19 23:22–23:23 | N05 排序键未舍入 + N06-1/N06-2 |
| **5** | **12-20 17:58–17:59** | **有效** |

快照留档：`_prev_float32_snapshot.json`（r2）、`_prev_round3_snapshot.json`（r3）、
`_prev_round4_snapshot.json`（r4，含 240 条 sha）。

### 10.7 未做

- 未从 raw 独立重算 P95（分工归 APP；本轮只做 sha 等价性与自查）。
- 未改 B、`ml/recommend.py`、data、docs。
