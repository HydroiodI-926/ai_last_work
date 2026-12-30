# 最终补充实验与验收汇总

本文件由 `scripts/summarize_results.py` 汇总仓库内已保存的结果。历史归档和最近一次复跑可能来自不同版本。

## 1. 分类：原文与句式分组

- 900 条文本，121 条不同原文，16 个句式模板。训练池 675 条，封存测试 225 条。
- 封存测试集中有 225 条原文也出现在训练池。封存测试用于拟合或选参的记录值为 False。
- 使用 `configs/hparam.json` 原 30 组网格，并单列原选中 lr02（lr=0.1，l2=0.0001）。
- 未见原文 5 次分组：Macro-F1 mean=0.899586，范围 0.880798–0.913364。
- 未见句式 4 折：Macro-F1 mean=0.503450，范围 0.218748–0.697627。
- 非有限优化组合明确标为 `diverged_nonfinite`，共 0 条；不将其计入有效指标均值。

**结论边界：** 原随机划分成绩保留，但不能外推为对全新句式的同等泛化能力；同分候选是否预测相同以 `val_prediction_sha256` 核验。
证据：`results/lr_splits.csv`、`results/lr_grid.csv`、`results/classification_summary.json`、`figures/01_lr.png`。

## 2. 聚类：选 k、收敛与生成机制

- 当前 seed=42、k=2：silhouette=0.143228，inertia=205.130228，3 轮。
- 生成组 0 进入簇 0 和簇 1 的人数分别为 80 和 0。
- 生成组 1 进入簇 0 和簇 1 的人数分别为 80 和 0。
- 生成组 2 进入簇 0 和簇 1 的人数分别为 5 和 75。
- 生成组 3 进入簇 0 和簇 1 的人数分别为 4 和 76。
- 组 0 互动占比最高的两类为课程资料、讲座信息。
- 组 1 互动占比最高的两类为讲座信息、社团活动。
- 组 2 互动占比最高的两类为失物招领、二手交易。
- 组 3 互动占比最高的两类为二手交易、失物招领。
- 0.2712 单列为任务书参考值，不与本次实测混写。
证据：`results/models.json`、`results/kmeans_iterations.csv`、`figures/02_kmeans.png`。

## 3. 推荐：10 次留出与同分口径

留出种子 42–51，MF/SocialMF 初始化固定 42。下表按未舍入分降序，同分按 item_id 升序。网页按四位小数排序。历史单次冷启动对照保留 NumPy argsort 的降序结果。

| 模型 | 整体 P@10 均值 | 范围 | 冷启动 P@10 均值 |
|---|---:|---:|---:|
| itemknn | 0.212688 | 0.208125–0.220625 | 0.047000 |
| mf | 0.175281 | 0.169375–0.179063 | 0.014500 |
| socialmf_fixed | 0.194500 | 0.190938–0.197813 | 0.019500 |

- 旧 `numpy_argsort_desc` 口径另行保留：ItemKNN 10 次均值 0.212719；不与新口径混算。
- itemknn_minus_mf|numpy_argsort_desc 中，ItemKNN 命中更多的划分占 10/10。
- itemknn_minus_mf|item_id_asc 中，ItemKNN 命中更多的划分占 10/10。
- itemknn_minus_socialmf_fixed|numpy_argsort_desc 中，ItemKNN 命中更多的划分占 10/10。
- itemknn_minus_socialmf_fixed|item_id_asc 中，ItemKNN 命中更多的划分占 10/10。
- 原始 seed=42 历史结果保留在 `archived_single_seed_reference`，10 次均值由 `results/rec_runs.csv` 重新计算。
证据：`results/rec_runs.csv`、`results/rec_summary.json`、`results/rec_cold_users.csv`、`figures/03_cold.png`。

## 4. 历史审核与补充实验

下表按 Day 3 存档重算 Day 2 规则。原文触发检查沿用当时判据。

| 分组 | n | Day2 Accuracy | 原文子串 | strict 触发覆盖 |
|---|---:|---:|---:|---:|
| groupA | 184 | 0.885870 | 84/184 | 84/84 |
| groupB | 16 | 0.125000 | 12/16 | 12/12 |
| all | 200 | 0.825000 | 96/200 | 96/96 |

groupB 在生成时换用了其他类别的句式，保留了原标签。
`t0788` 原标 privacy，预测 abuse，证据为“配”。证据可定位与分类正确分开计算。
历史分组见 `results/moderation.json` 和 `results/audit_errors.csv`。
- Spark 历史归档共 200 条，成功 170 条，降级 30 条。本汇总读取历史分析文件，未调用外部模型。
- 固定原标对照为 200 条，首轮 A 命中 165 条，正式 N 命中 179 条。该批用于回归。
- 新增模拟消息共 100 条，课程 N 判对 48 条，扩展 D 判对 64 条。
- 成对语境单句共 72 条，课程 N 判对 41 条，扩展 D 判对 51 条。

## 5. 推荐解释与页面

- `results/reasons.json` 保存模拟用户 u0025 的历史交互、推荐响应、来源贡献和新帖展示依据。
- 基点 `4ef1e048aad61d404fd32a5f92cd4f1df607a0c2` 的函数级验收覆盖 320 用户，最新投稿缺失 0 人，动态位最大 2。900 条消息中有 482 条含证据，位置异常 0 条。
screens/ 存放历史界面截图。当前交互与高亮效果另用浏览器检查。

## 6. 推荐接口压测记录

记录的提交基点为 `4ef1e048aad61d404fd32a5f92cd4f1df607a0c2`，另按源码摘要核实实际工作树。本次按 GET /api/recommend 测试，K=10，并发档 [1, 4, 8]，每档重复 3 次，每次预热 20 条。各进程共记录 4320 条。

| 并发 | client P95 off→on (ms) | 变化 | server P95 off→on (ms) |
|---:|---:|---:|---:|
| 1 | 27.590 → 26.241 | -4.889% | 1.747 → 1.367 |
| 4 | 31.774 → 30.689 | -3.415% | 1.762 → 1.011 |
| 8 | 33.137 → 29.871 | -9.856% | 1.681 → 0.905 |

配对请求共 2160 组，记录到 0 组差异。
冷/热缓存分项及阶段 P95 见 `results/perf_slices.csv`。不同请求的阶段 P95 不能相加得到端到端 P95；某一并发档的收益不能外推到全部负载。
旧 `reports/perf/` round5 仅作历史保留；当前版本以 `results/performance.json` 和 `results/perf_raw/` 为准。

## 7. 复现与剩余边界

以下命令会刷新输出，请在独立副本中执行。

```powershell
$env:LLM_BACKEND = 'mock'
python scripts/experiment_classification.py
python scripts/experiment_recommendation.py
python scripts/experiment_evidence.py
python scripts/experiment_performance.py
python scripts/plot_experiments.py
python scripts/run_final_tests.py
python verify.py --repo .
python verify.py
python scripts/summarize_results.py
```

性能在 mock 下测量，只覆盖单条推荐接口。外部审核历史实测与本地离线判定分别记录。

## 8. 验收状态与待人工事项

- 完整单元测试：191 tests，退出码 0；原始日志 `results/unittest-final.log`。
- 最近一次复跑报告 PASS，实际退出码 models=0、recommend=0、evidence=0、replay=0。重复输出差异 []。
- 回执：`runs/20261230_220329_4ef1e048/summary.json`。
- 默认静态验收：以 `results/final_verification.json` 最后一次运行结果为准。
- 分工、贡献占比、报告 PDF、答辩 PPT、演示视频与最终仓库仍需人工核对。
