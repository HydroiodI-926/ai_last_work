# Day 5 任务分派、写入范围与验收标准

日期：2026-12-20 · 主 Agent 编制 · 目标 Day：5 · 任务号：5.1–5.5（当天全部）

## 本轮边界

- 基线阶段人工审核 = **已通过**（2026-12-16 20:58）。Day 2/3/4 已独立验收。
- **Day 4 已推送、未合并**：`origin/feat/ml` = `6100f43`、`origin/feat/app` = `97201aa`；PR #8 / #9 已创建（merge ref `59de8bb` / `78c179`，无冲突）。`origin/main` 仍是 `1f9a689`。**合并 PR 由人类执行**；本轮工作基于已推送的两条 feat 分支（内容与 PR merge ref 一致）。
- 候选副本：A `ai_last_work-A`（`feat/ml` @ `6100f43`）、B `ai_last_work-B`（`feat/app` @ `97201aa`），均 clean。
- 原 `campus_llm_app/` **只读**；`reports/day-01..04/` 已归档，只读引用。
- 冻结契约 `docs/schema.md` / `docs/api.md` 不改；`data/*.csv` 不改。
- 所有执行 Agent 修改前先跑 `git branch --show-current` 与 `git status --short` 记入回执；发现已有改动先报告主 Agent。
- 按 `AGENTS.md`：不得伪造数据；代码改动有测试；未运行的测试标明原因与状态；实验结果保留版本、样本 ID、环境、命令、配置、种子与原始输出。
- **交付物格式**：PDF 用 `python-docx` 生成 DOCX 后转 PDF（或直接生成可打印 HTML→PDF）；PPT 用 `python-pptx`；视频用 `ffmpeg` 合成 PNG 序列或录屏脚本 + ffmpeg。文档工具用 `C:\Users\10556\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe`（含 python-docx 1.2.0 / python-pptx 1.0.2 / Pillow 12.3.0 / pypdf 6.21.4）。

## 前提检查（主 Agent 已执行）

| 检查 | 结果 |
| --- | --- |
| A / B 分支 / HEAD / status | `feat/ml` @ `6100f43` / `feat/app` @ `97201aa` · 均 clean |
| 远端一致 | `origin/feat/ml` = `6100f43`、`origin/feat/app` = `97201aa`（已推送） |
| PR #8 / #9 | 已创建，merge ref 无冲突；**未合并**（`origin/main` = `1f9a689`） |
| Day 4 交接物 | `verification-report.md`、`reports/perf/p95.{md,json}`、`docs/defect_ledger.md`、`docs/evidence_index.md` 均在 |
| 数据快照 | `b30d6627…` 未变 |
| 文档工具 | python-docx / python-pptx / Pillow / pypdf 可用；ffmpeg 可用；无 LibreOffice |
| 提交数 | 非 merge 28（A 16 / B 12）；要求 40 |
| 已知阻塞 | 四区截图（沙箱）、真实 LLM、语义相关性未实现 |

## 任务分派表（按任务号）

| 编号 | 执行 Agent | 独立验收人 | 输入 | 输出路径 | 允许写入 | 通过条件 | 可执行检查 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 5.1 | ML Engineer（A 侧，`ai_last_work-A`） | Verification Engineer | `data/*.csv`、`scripts/gen_data.py`、`ml/train.py`、`configs/hparam.json`、`configs/rec_protocol.json`、`reports/day-01/d1-holdout-index.json` | `reports/day-05/clean-run/**`（日志、退出码、四区 HTTP 回执）；`reports/day-05/clean-run/report.md` | `ai_last_work-A/reports/day-05/clean-run/**`；根 `reports/day-05/ml-receipt.md` | 在**独立干净副本**（不含 .git、不含 `__pycache__`、不含历史 raw）准备依赖 → 按 `scripts/gen_data.py --seed 20260101` 重新生成数据并核对六份 CSV sha == Day1 snapshot → 跑 `ml/train.py --all`、`scripts/search_lr.py`、`scripts/search_kmeans.py`、`scripts/eval_recommend.py`、`scripts/eval_audit.py`、`unittest discover` → 启动 `app/main.py` 走完四区（登录/发布/推荐流/审核记录）并留 HTTP 回执；记录每步命令、退出码、耗时、关键数字 | 干净副本 `unittest discover -s tests -v` exit 0；重新生成 CSV 六份 sha 与 Day1 一致；四区 HTTP 全 200（预期 400/404 除外） |
| 5.2 | A/B 共同（ML + APP 协助） | Verification Engineer | 5.1 输出；`docs/evidence_index.md`；各日 verification-report | `reports/day-05/number-audit.md`（逐条数字核对表）；`reports/day-05/replay.md`（两处现场复跑记录） | 根 `reports/day-05/number-audit.md`、`replay.md` | 按 `docs/evidence_index.md` 的 E01–E11 逐条核对：报告数字 → 版本/脚本/种子/配置 → 具体输出文件，标注一致/不一致/无法核对；**随机抽两处**（建议：① E04 推荐 P@10 复跑 ② E06 审核 200 条复测；或 ③ E02 LR 选参 ④ E10 P95 从 raw 复算）现场复跑并记录命令与结果 | 两处复跑 exit 0 且数字与报告一致；核对表覆盖 E01–E11 全部条目 |
| 5.3 | Application Engineer（B 侧） | Verification Engineer | 各日报告、`docs/evidence_index.md`、`docs/defect_ledger.md`、`reports/perf/p95.*`、`reports/rec/*`、`reports/llm/*`、`reports/hparam/*` | `reports/day-05/实验报告.docx` + `实验报告.pdf` | `ai_last_work-B/reports/day-05/**`；根 `reports/day-05/app-receipt.md` | 覆盖：架构与接口、数据一致性与数据说明书、算法实验（M1/M2）、审核与解释（M3/M5）、性能 P95（M4）、缺陷修正 F01–F10+N01–N04、分工与贡献占比；**三列数字分开**（任务书参考值/随包报告值/本轮实测）；含图表（LR/K-Means 曲线、P95 对照表、审核指标）；PDF 可打开、页数 ≥ 12 | `python-docx` 生成 → PDF；`pypdf` 校验页数与可读性 |
| 5.4 | Application Engineer（B 侧） | Verification Engineer | 5.3 材料、四区页面、`reports/day-04/app/**` | `reports/day-05/答辩.pptx`；`reports/day-05/演示视频.mp4`（3–5 分钟）；`reports/day-05/replay-commands.md` | 同上 | PPT ≥ 12 页，覆盖架构、数据、算法、审核、性能、缺陷、分工、两处复现命令与证据路径；视频 3–5 分钟，展示四区（登录/发布/推荐流/审核记录）+ 异常降级（degraded → published:false）；A 校验技术内容 | `python-pptx` 生成；`ffmpeg` 合成并 `ffprobe` 校验时长；PPT 可打开 |
| 5.5 | A/B 共同（人工确认） | Verification Engineer | git 历史、`reports/day-04/commit-plan.md` §9 | `reports/day-05/commit-history.md` | 根 `reports/day-05/commit-history.md` | 统计两人账号交错、非 merge 提交数、分支、提交信息有效性；**如实报差距**（当前 28 vs 40）；给出 Day 5 新增提交后的最新统计；核对仓库地址 | `git log --no-merges --format='%h %an %ad %s'`、`git shortlog -sn`、`git branch -a` |

## 写入范围隔离

### N05 追加修复（2026-12-20，主 Agent 自查发现，用户裁决方案 A）

#### N05/N06 写入范围追认（2026-12-20，主 Agent；回应 V §1-10 的形式缺口）

本表 §「写入范围隔离」的 A 行原只列 `reports/day-05/clean-run/**`、B 行只列 `reports/day-05/**`，**未随 N05/N06 补入代码与 raw 的写入授权**。经 V 指出（`verification-report.md` §1-10），现追认如下（格式同 Day 4 追认 `tests/test_audit.py`）：

| 写入人 | N05/N06 实际改动（全部追认） |
| --- | --- |
| ML Engineer（A） | `ai_last_work-A/ml/recommend_service.py`（排序键、`k<0`、缓存 deepcopy、`rank_candidates`）；`ai_last_work-A/tests/test_recommend_service.py`（27→38 tests）；`ai_last_work-A/reports/perf/raw/**`（round5 重采样，含 `_prev_round4_snapshot.json`、`superseded_attempt.json`）；`ai_last_work-A/reports/day-05/clean-run/**` |
| Application Engineer（B） | `ai_last_work-B/app/main.py`（`k<0`→400、batch 校验、删未使用导入）；`ai_last_work-B/ml/llm_client.py`（explain 换行/注入）；`ai_last_work-B/tests/test_app_integration.py`（9→16 tests）；`ai_last_work-B/reports/perf/p95.{json,md}`（round5 重算）；`ai_last_work-B/docs/defect_ledger.md`、`docs/evidence_index.md`（N05/N06 与 round5） |
| 主 Agent | `reports/day-04/README.md`、`reports/day-04/verification-report.md`（P95 轮次更正声明）；`reports/day-05/**`（除 clean-run 与 app-receipt/ml-receipt 外的汇总文档）；`reports/day-05/p95-round-correction.md`（新建） |

追认理由：这些改动都是 N05/N06 修复与 round5 重采样的**必要产物**，派发消息中已逐条写明（见本表 N05 段与 `reports/day-05/README.md` §4.5），属分派表初稿漏列，不是执行 Agent 越界。其余文件（`data/*.csv`、`docs/schema.md`、`docs/api.md`、`ml/recommend.py`、`campus_llm_app/`、`reports/day-01..04` 的历史记录）**均未改动**，V 已独立核验。

**问题**：`docs/api.md:181` 冻结契约「按 `score` 降序；同分时按 `item_id` 升序」，而 `score` 在同文档定义为 `round(float(S[i,j]),4)`。但 `ml/recommend_service.py` 的排序键用的是**未舍入** float64 值：

```python
eff = [float(Srow[j]) if j < self._n_base else float(fs) for j in range(n_now)]
cand.sort(key=lambda j: (-eff[j], self.items[j]["item_id"]))
```

返回的 `score = round(eff, 4)`，导致 **3 个用户**出现「返回的 4 位 score 相同，但未按 item_id 升序」：

| 用户 | 相邻项 | 未舍入值 | 返回 score |
| --- | --- | --- | --- |
| `u0175` | i0029 在 i0018 前 | 7.350748 / 7.350733 | 都是 7.3507 |
| `u0192` | i0059 在 i0049 前 | 6.065322 / 6.065318 | 都是 6.0653 |
| `u0300` | i0028 在 i0013 前 | 2.652633 / 2.652594 | 都是 2.6526 |

320 用户 × 3079 项自查：`bad_cand=0`、`bad_basis=0`、`bad_sum=0`、**`bad_order=3`**。

**裁决：方案 A** —— 排序键改为 `(-round(eff[j], 4), item_id)`，按**返回的 4 位 score** 排序，与契约字面一致、可被任何第三方按返回 score 验证。

**影响**：3 个用户的 top10 顺序变化 → 部分 `response_sha256` 变 → **需重跑 4.4 round5** + 重算 P95 + V 复验。round4 raw 作废（记入 `superseded_attempt.json`）。

**分工**：ML 改 `ml/recommend_service.py` 排序键 + 测试（含 u0175/u0192/u0300 显式用例）+ `ml-core-contract.md` + `ml-receipt.md`；主 Agent 同步到 B；ML 重跑 round5；APP 重算 P95 + 更新台账 N05；V 复验。

| 写入人 | 独占写入（绝对路径） |
| --- | --- |
| ML Engineer | `E:\pyproject\ai_last_work\ai_last_work-A\reports\day-05\clean-run\**`；根 `reports\day-05\ml-receipt.md` |
| Application Engineer | `E:\pyproject\ai_last_work\ai_last_work-B\reports\day-05\**`；根 `reports\day-05\app-receipt.md`、`实验报告.docx`、`实验报告.pdf`、`答辩.pptx`、`演示视频.mp4`、`replay-commands.md` |
| Verification Engineer | `E:\pyproject\ai_last_work\reports\day-05\verification-report.md`；`reports\day-05\verify\**` |
| 主 Agent | `reports\day-05\task-assignment.md`、`precondition-check.json`、`README.md`、`checks\**`、`number-audit.md`、`replay.md`、`commit-history.md`（汇总） |

除表列文件外不得改动任何文件（尤其 `data/*.csv`、`campus_llm_app/`、`docs/schema.md`、`docs/api.md`、`reports/day-01..04/**`）。

## 交付物清单（课程四项）

| # | 交付物 | 路径 | 负责 |
| --- | --- | --- | --- |
| 1 | 源码仓库地址（含历史） | GitHub `HydroiodI-926/ai_last_work`；历史统计见 `commit-history.md` | A/B |
| 2 | 实验报告 PDF（含分工与贡献占比） | `reports/day-05/实验报告.pdf` | B/APP |
| 3 | 3–5 分钟演示视频 | `reports/day-05/演示视频.mp4` | B/APP |
| 4 | 答辩 PPT | `reports/day-05/答辩.pptx` | B/APP |
| 附 | 两处复现记录、最终测试日志、证据索引 | `replay.md`、`clean-run/`、`docs/evidence_index.md` | A/ML + B/APP |

## 验证命令（V 在独立候选副本执行）

```powershell
# 独立副本（干净检出）
python -m unittest discover -s tests -v
$env:LLM_BACKEND="mock"; python app/main.py
# 四区 HTTP（urllib）
python reports/day-05/verify/http_smoke.py
# 两处复跑
python scripts/eval_recommend.py --data data --out reports/rec
python scripts/eval_audit.py --data data --sample ..\reports\day-01\d2-audit-sample-ids.json --out reports/llm/day-03
```

V 需记录候选分支/HEAD、环境、独立运行目录；从原始输出复算报告数字；核对 PDF/PPT/视频可打开且与交付版本对应；核对 Git 历史统计。

## 状态图例

`通过` / `失败` / `阻塞` / `未验证` / `待独立验证`。本轮结束后统一状态见 `reports/day-05/README.md`。
