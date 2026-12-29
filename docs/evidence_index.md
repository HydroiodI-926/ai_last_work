# 实验证据索引（Evidence Index）

日期：2026-12-19 · 维护：Application Engineer（4.5）· 配套：`docs/defect_ledger.md`
读法：每条都给出 **报告位置 / 运行命令 / 种子或确定性说明 / 配置 / 代码版本 / 原始输出位置**。三列数字
（任务书参考值 / 随包报告值 / 本轮实测）不得混写，详见 `reports/day-01/README` 与各日 README。

## 0. 全局版本与环境

- 数据快照 `snapshot_id = b30d662739767d54ac9ee397b3cb4128875516d361695f4a68c1570757fcc86b`（`reports/day-01/data-snapshot.json`）。
- 本轮起手代码：`ai_last_work-B` / `ai_last_work-A` 均为 merged main `1f9a689ed2a739794ab61efaa7977ec381be3bc3`（Day 3 合并后）。
- 环境：Python 3.9.9 · NumPy 2.0.2 · fastapi 0.115.6 · uvicorn 0.34.0 · `LLM_BACKEND=mock`（`reports/day-04/precondition-check.json`）。
- 随机性：数据生成 20260101；分类划分 7；验证切分 20261217；稳定性种子 20261218–20261221；K-Means 42–46；
  推荐留出与初始化 42；无随机性的流程写「确定性」。
- 代码版本写法：本节所引历史数字都基于 `1f9a689` 合并态；Day 4 4.3 的改动是其后工作树（未提交），
  以 `reports/day-04/app-receipt.md` 的 改动文件 sha256 为准。

## 1. 主索引表

| ID | 实验/结论 | 报告位置 | 运行命令 | 种子/确定性 | 配置 | 代码版本 | 原始输出位置 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| E01 | 六份 CSV == 随包；320 用户/60 内容/5290 交互/971 关系/900 文本 | `docs/data_sheet.md` §1、§5；`reports/day-01/data-snapshot.json` | `python scripts/gen_data.py --out data --seed 20260101` | seed 20260101（确定性） | `scripts/gen_data.py` 常量；snapshot_id 见 §0 | `1f9a689` 基线源码 | `reports/baseline-audit-run.json` → `regenerated_csvs_equal_bundle`；`reports/day-01/data-snapshot.json` |
| E02 | 分类最佳：GaussianNB，Macro-F1 0.8999；选参 LR `lr02`（l2=0.0001,lr=0.1,epochs=400）val_macro_f1 0.917762，封存 test 0.899862，`evaluated_times=1` | `reports/hparam/selection.md` §0、§1.1；`reports/hparam/lr/selection.json` | `python scripts/search_lr.py --data data --config configs/hparam.json --out reports/hparam` | split 7；validation seed 20261217（稳定性 20261218–21） | `configs/hparam.json`（l2 6 × lr 5 × epochs400）、`reports/hparam/lr/split.json` | `ml/supervised.py`（F05 修复后） | `reports/hparam/lr/search_log.csv`、`reports/hparam/curves/lr/*.csv`、`reports/hparam/selection_stability.*` |
| E03 | K-Means：k=2，mean silhouette 0.143347（std 6.2e-05，5 seeds） | `reports/hparam/selection.md` §0、§1.2；`reports/hparam/kmeans/selected.json` | `python scripts/search_kmeans.py --data data --config configs/hparam.json --out reports/hparam` | kmeans seed 42–46；固定归一化 `X=R/(norm+1e-9)` | `configs/hparam.json`；ks=(2,3,4,5,6,8) | `ml/cluster.py`（F06 修复后） | `reports/hparam/kmeans/search_log.csv`、`summary_by_k.csv`、`curves/kmeans/*.csv` |
| E04 | 推荐原始三列：ItemKNN/MF/SocialMF 整体 P@10 0.215312/0.178125/0.142187；冷启动(20×10) 0.045/0.02/0.01 | `reports/rec/comparison.md`、`reports/rec/eval_summary.json` | `python scripts/eval_recommend.py --data data --out reports/rec` | 留出 `_leave_out(seed=42)`、MF/SocialMF seed42、epochs40 | `configs/rec_protocol.json`（k=16,epochs40,seed42,alpha .6,topk30）；分母 320×10 / 317×10 / 20×10 / 17×10 都列 | `ml/recommend.py` 原版（预 F07） | `reports/rec/per_user.csv`、`reports/rec/eval_summary.json`、`reports/rec/original/recommend_original.py` |
| E05 | F07：原版双用户 0.203008→0.205452（越拉越远）；修后 0.200580；5 变体：original .142187 / fix_social .195 / alpha0 .178125 / cold_neighbor .195937 / cold_group .196563 | `reports/rec/variants/summary.md`、`reports/day-03/verification-report.md` 3.3 | `python -m unittest discover -s tests -p "test_recommendation.py" -v`（cwd=A） | seed 42；双用户小算例确定性 | `reports/rec/variants/details.json` | `ml/recommend.py`（F07，+4−2） | `reports/rec/variants/per_user.csv`、`reports/rec/logs/f07_prefix_fail.txt`、`.../f07_postfix_pass.txt` |
| E06 | 审核复测（固定 200）：原版/Day2 的 Accuracy 0.825/0.825、Macro-F1 0.8091/0.8091；证据原文子串 96/200 同；**触发 strict 64/96→96/96**，union 77/96→96/96；空证据 104/200；无效证据 0；degraded 原版 NA→Day2 0/200 | `reports/llm/day-03/summary.md`、`summary.json` | `python scripts/eval_audit.py --data data --sample ..\reports\day-01\d2-audit-sample-ids.json --out reports\llm\day-03` | 样本：`reports/day-01/d2-audit-sample-ids.json` 200 ids 原序，ids sha 7ac53242…；确定性 | `LLM_BACKEND=mock`；`reports/llm/day-03/run-metadata.json` | `ml/llm_client.py`（Day2）、原版 campus 副本只读 | `reports/llm/day-03/per_sample.csv|json`、`summary.json`、`run-log.txt` |
| E06b | Spark X2.6真实审核：系统输出 Accuracy 0.715000、Macro-F1 0.652096；真实成功子集170条 Accuracy 0.717647、Macro-F1 0.523189；degraded30均invalid_evidence；原文子串192/200，strict107/107，span异常0 | `docs/llm_spark_experiment.md`；`reports/llm/day-06-spark/summary.json`、`analysis.json` | `python scripts/run_llm_experiment.py --backend spark --out reports/llm/day-06-spark`；`python scripts/analyze_llm_experiment.py reports/llm/day-06-spark` | 固定texts[:200]；temperature0.2；单次运行；外部模型非确定 | `LLM_BACKEND=spark`；`spark-x2.6-4b`；`LLM_THINKING=0`；timeout120s | 当前工作树 `ml/llm_client.py`；HEAD f14aeacb | `run_metadata.json`、`per_sample.json|jsonl`、`summary.json|md`；mock对照 `reports/llm/day-06-mock/`；通路 `day-06-spark-smoke/` |
| E07 | F08 审核契约：七字段；证据触发词第12字之后覆盖；有界重试 3 次、7 类 error 降级 | `reports/llm/day-02/README.md`、`samples.json` | `python -m unittest tests.test_audit -v`（cwd=B） | 确定 sample；注入 chat 不联网 | `LLM_BACKEND=mock` | `ml/llm_client.py` Day2 版（Day4 追加 N01） | `reports/llm/day-02/samples.json`、`unittest.log`、`f08-evidence-check.json` |
| E08 | Day4 应用集成：F09 候选 R[i,j]==0 / reason_basis / 批量 / 缓存 / F10 动态候选 / **N04 reason（mock explain 恒等 + 冻结文案）** / **N05 排序键（round 后 score + item_id 升序）** / **N06（explain 换行与注入、k<0→400、batch 入参校验、未使用导入）**；全套 **95 tests OK** | `tests/test_app_integration.py`、`tests/test_recommend_service.py`、`reports/day-04/app/README.md` | `python -m unittest discover -s tests -v`（cwd=B） | 无随机；固定 60 项数据 | `REC_CACHE_ENABLED/REC_BATCH_ENABLED` 默认开；`LLM_BACKEND=mock` | Day4 工作树 app/main.py（`0a8fc2bd…`）、ml/llm_client.py（`6bf4795e…`）、tests/test_app_integration.py（`102c9b9e…`, 16 tests）、ml/recommend_service.py（N05+N06 sha `f00ee836…`）、tests/test_recommend_service.py（`b276e434…`, 38 tests） | 全套 `Ran 95 tests in 0.842s OK`（N05/N06 同步后；Day4 归档 77 tests 见 `reports/day-04/app/unittest.log`）；`test_app_integration` 16 + `test_recommend_service` 38；320 用户 `bad_order 0` |
| E08b | Day4 四区 HTTP 冒烟：发布通过→items61/content_version1/cache清空/新项i0061；拦截 published=false 不 bump；batch==single；`/api/stats` content_version；**N04 后 `/api/recommend` reason 无「。，」「。所以」「关注你互动过」、恰好一个「。」、含 source/title/similarity**；**N06 后端点行为不变（15 事件复跑通过）** | `reports/day-04/app/http-smoke.md`、`http-smoke.json`（pre-N04 4.3 记录）、`n04-http.json`（N04 后 HTTP）、`server-log.jsonl` | `HTTP_SMOKE_PORT=8011 python reports/day-04/app/http_smoke.py`（真实 uvicorn + urllib，`LLM_BACKEND=mock`） | 确定性（固定文本/用户 u0025/u0033） | `REC_CACHE_ENABLED=1 REC_BATCH_ENABLED=1 PERF_SERVER_LOG=...` | 同上 Day4 工作树（N06 后 app/main.py `0a8fc2bd…`、ml/llm_client.py `6bf4795e…`） | `reports/day-04/app/n04-http.json`（S04/S08 `all_reason_clean_n04=true`）；N06 后复跑 15 事件全通过、server_log 6 行；样例 sha：single `a907fc79…`、batch `707e5d2a…`；浏览器截图 blocked 见 `screenshot-blocked.md` |
| E09 | 性能协议与固定请求集：240/档、k=10、block0 40 cold + block1-5 200 hot；warmup20、并发 [1,4,8]、n_effective240 | `reports/perf/protocol.md`、`reports/perf/requests.json`、`reports/perf/MANIFEST.json` | `python reports/perf/make_requests.py`、`python reports/perf/make_samples.py` | 确定性步长 `sorted(user)[::8]`，无随机 | `reports/perf/requests.json`（sha `3c2a16dd…`） | `1f9a689`（Day3） | `reports/perf/requests.json`、`single_response_sample.json`、`batch_response_sample.json` |
| E10 | 4.4 P95 复算（**round5**，N05 排序键 + N06 校验 + N04 reason + float64，G1 优化关 → G2 优化开）：client P95 **26.275/32.469/42.721 → 27.017/31.166/39.059**（c=1/4/8，**−2.8%/+4.0%/+8.6%**）；server P95 1.573/11.244/12.741 → 1.522/1.827/1.937；same-semantic **240/240**（2160/2160 paired）。**口径备注（D5-V4）**：G2 命中行 `stage_other_ms` 均值 **0.542 ms**（miss 0.077 ms）来自命中后 `copy.deepcopy`（10 项 ≈26.7 KB，V 实测 0.4685 ms wall 中 0.4681 ms 为 deepcopy）；**端到端 P95 不受影响**，但「命中零成本」不成立，`p95.md` 阶段段已加说明 | `reports/perf/p95.md`、`reports/perf/p95.json`、`reports/day-04/app/p95-recompute-check.json` | `python reports/day-04/app/recompute_p95.py`（读 `ai_last_work-A/reports/perf/raw/**` 18 JSONL 4320 行） | 无随机（ML 采样固定 240 请求，3 concurrency×3 repeat）；warmup20 丢弃；n=720/level pooled | `reports/perf/requests.json`；`LLM_BACKEND=mock`；`REC_CACHE_ENABLED/REC_BATCH_ENABLED` 0/0 vs1/1 | `ml/recommend_service.py` sha `f00ee836…`（N05+N06，round5） | `ai_last_work-A/reports/perf/raw/{day4-opt-off,day4-opt-on}/c<level>_r<rep>.jsonl`（**17:58:08–17:59:09 重采样**）、`run-metadata.json`、`self_check.json`、`_prev_round4_snapshot.json`；`reports/day-04/app/recompute_p95.py` |
| E11 | same-semantic 守卫（**round5**）：240/240 requests、2160/2160 paired rows 全同；**round5 的 `response_sha256` 与 round4 逐请求完全相同（240/240）**——N05 影响的 3 个用户（u0175/u0192/u0300）不在 40 个 measure 用户内、N06 只改校验；round1（N02）/round2（N03）/round3（N04 前）/round4（N05 前）的 raw/P95 均已作废 | `reports/perf/p95.json` → `same_semantic`；`reports/perf/p95.md` §same-semantic；`reports/day-04/app/p95-recompute-check.json`；`ai_last_work-A/reports/perf/raw/same_semantic.json` | 同上复算脚本 | 确定性：同一 request response_sha256 全等；**round4→round5 逐请求 sha 全同** | 同上 | `ml/recommend_service.py` `f00ee836…`；`tests/test_recommend_service.py` `b276e434…`（38 tests） | `reports/perf/p95.json`；`ai_last_work-A/reports/perf/raw/{same_semantic.json,self_check.json,_prev_round4_snapshot.json}` |

## 2. 文件级查证命令（复核用）

```powershell
cd E:\pyproject\ai_last_work\ai_last_work-B
E:\pyproject\ai_last_work\.venv\Scripts\python.exe -m unittest discover -s tests -v
# 复算 3.4：见 reports/llm/day-03/summary.md §复算
# 复算 4.3：见 reports/day-04/app/（HTTP 回执与测试日志）
# bench sanity（非正式 4.4）：见 reports/day-04/app/bench-sanity.md、reports/perf/sanity/
```

## 3. 状态标记约定

- 数字以原始输出文件为准；`reports/day-01` 是基线原版数字，不能当本轮实测。
- `未验证` 项（真实外部 LLM、浏览器截图）在 `reports/day-04/app-receipt.md`、`reports/day-04/app/screenshot-blocked.md` 与 `docs/defect_ledger.md` §3 明列，不写成通过。
- 4.4 的 P95 已由 APP 从 ML 重采样 raw 复算并填 E10（`reports/perf/p95.{md,json}`）；上述结论待 Verification Engineer 独立复算验收。

## E12. 单一仓库最终补充实验（2026-12-28，当前工作树）

> 本节取代早先“需要 A/B 工作树”“浏览器截图 blocked”的执行方式；旧记录仅保留历史轨迹。当前数值集中在 `results/README.md`，文件哈希在 `results/manifest.json`。

| 实验/缺口 | 可复算命令 | 原始与结构化结果 | 当前结论与边界 |
| --- | --- | --- | --- |
| 分类原文/句式分组 | `python scripts/experiment_classification.py` | `results/lr_splits.csv`、`lr_grid.csv`、`classification_summary.json`；`figures/01_lr.png` | 675 训练池内、原 30 组网格；lr02 的未见原文/句式 Macro-F1 均值 0.899586/0.503450，不外推随机划分成绩 |
| 推荐 10 次留出与同分口径 | `python scripts/experiment_recommendation.py` | `results/rec_runs.csv`、`rec_summary.json`、`rec_cold_users.csv`、`rec_splits.json`；`figures/03_cold.png` | 初始化固定 42，留出种子 42–51；同时保留 item_id 与旧 argsort 口径，10 次均值不覆盖历史 seed42 |
| 聚类、审核与解释 | `python scripts/experiment_evidence.py` | `results/models.json`、`kmeans_iterations.csv`、`moderation.json`、`audit_errors.csv`、`reasons.json`；`figures/02_kmeans.png` | k=2/seed42、组簇对应、指标分子分母与 t0788 双重性质均可追溯；参考值与实测分列 |
| 最终性能复测 | `python scripts/experiment_performance.py` | `results/performance.json`、`perf_slices.csv`、`perf_raw/` | 4320 请求 0 错误、2160 配对响应一致；c1/c4/c8 client P95 变化 −6.347%/+31.382%/−29.639%，不跨档外推 |
| C01–C04 函数级与真实 HTTP | `python reports/day-06/verify_c01_c04.py`；`python reports/day-06/http_smoke.py` | `reports/day-06/c01-c04-evidence.final.json`、`c01-c04-http.final.json` | status=ok；320 用户最新投稿无缺失、span 异常 0；mock 明示、完整长文本与 span 对齐 |
| 页面实证 | 临时 uvicorn 8023 + 内置浏览器 | `screens/04-blocked.png`、`05-logs.png`、`06_c04_mock.png`、`07_longtext_highlight.png`、`08_newitem_reason.png`、`manifest.json` | 真实页面截图已补齐，历史 blocked 状态不再适用于当前版本 |
| 完整回归与统一验收 | `python scripts/run_final_tests.py`；`python verify.py` | `results/unittest-final.log/.json`、`final_verification.json` | 117 tests OK；72/72 PASS |
| 四阶段复跑 | `python verify.py --repo .` | `runs/20261228_223528_f14aeacb/summary.json` 与各阶段日志 | models/recommend/evidence/replay 退出码均为 0；`different_outputs=[]` |

复现固定使用项目虚拟环境 `E:\pyproject\ai_last_work\.venv\Scripts\python.exe`。真实外部 LLM、mock 之外的线上性能和普遍句式泛化仍未验证，不写成已通过。
