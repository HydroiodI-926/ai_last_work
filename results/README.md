# 最终补充实验与验收汇总

本文件由 `scripts/summarize_results.py` 从 `results/` 实际输出生成。原始 CSV、历史 JSON/图和 round5 P95 数据未覆盖；当前仓库不再分 A/B。

## 1. 分类：原文与句式分组

- 数据：900 条文本，121 条不同原文，16 个句式模板；675 条训练池 / 225 条封存测试。
- 封存测试集中有 225 条原文也出现在训练池；补充划分未使用封存测试拟合或选参。
- 使用 `configs/hparam.json` 原 30 组网格，并单列原选中 lr02（lr=0.1，l2=0.0001）。
- 未见原文 5 次分组：Macro-F1 mean=0.899586，范围 0.880798–0.913364。
- 未见句式 4 折：Macro-F1 mean=0.503450，范围 0.218748–0.697627。
- 非有限优化组合明确标为 `diverged_nonfinite`，共 0 条；不将其计入有效指标均值。

**结论边界：** 原随机划分成绩保留，但不能外推为对全新句式的同等泛化能力；同分候选是否预测相同以 `val_prediction_sha256` 核验。
证据：`results/lr_splits.csv`、`results/lr_grid.csv`、`results/classification_summary.json`、`figures/01_lr.png`。

## 2. 聚类：选 k、收敛与生成机制

- 当前 seed=42、k=2：silhouette=0.143228，inertia=205.130228，3 轮。
- 组 0/1 分别全部进入簇 0；组 2/3 进入簇 1 的人数为 75/76（各 80 人）。
- 生成器组 0/1 偏课程资料、社团活动、讲座信息；组 2/3 偏二手交易、失物招领，与两簇结构一致。这里只解释当前合成数据，不外推到其他群体。
- 0.2712 单列为任务书参考值，不与本次实测混写。
证据：`results/models.json`、`results/kmeans_iterations.csv`、`figures/02_kmeans.png`。

## 3. 推荐：10 次留出与同分口径

留出种子 42–51；MF/SocialMF 初始化固定 42。下表使用“展示分数降序、同分 item_id 升序”：

| 模型 | 整体 P@10 均值 | 范围 | 冷启动 P@10 均值 |
|---|---:|---:|---:|
| itemknn | 0.212687 | 0.208125–0.220625 | 0.047000 |
| mf | 0.175281 | 0.169375–0.179063 | 0.014500 |
| socialmf_fixed | 0.194500 | 0.190938–0.197813 | 0.019500 |

- 旧 `numpy_argsort_desc` 口径另行保留：ItemKNN 10 次均值 0.212718；不与新口径混算。
- ItemKNN 对 MF、修复版 SocialMF 的逐种子命中差在两种同分口径下均为 10/10 正数；该结论只适用于当前数据、参数和两种已测排序规则。
- 原始 seed=42 历史结果保留在 `archived_single_seed_reference`，10 次均值由 `results/rec_runs.csv` 重新计算。
证据：`results/rec_runs.csv`、`results/rec_summary.json`、`results/rec_cold_users.csv`、`figures/03_cold.png`。

## 4. 审核：三类指标与 groupA/groupB

| 分组 | n | Day2 Accuracy | 原文子串 | strict 触发覆盖 |
|---|---:|---:|---:|---:|
| groupA | 184 | 0.885870 | 84/184 | 84/84 |
| groupB | 16 | 0.125000 | 12/16 | 12/12 |
| all | 200 | 0.825000 | 96/200 | 96/96 |

groupB 只有 16 条且来源金标与文本可能不同源，应单独讨论，不能用总体 0.825 掩盖分组差异。
`t0788`：金标 privacy、预测 abuse，证据“配”能在原文定位，因此是“证据可回溯但分类错误”。
本轮未修改审核规则，不伪造新的独立 200 条结果。证据：`results/moderation.json`、`results/audit_errors.csv`。

## 5. 推荐解释与页面

- `results/reasons.json` 保存 u0025 的真实历史交互、完整推荐响应、similarity/contribution、零贡献与无历史样例，以及 11 次投稿后的新内容回退依据。
- Day 6 函数级验收：320 用户最新投稿缺失 0、动态位最大 2；900 条证据 span 异常 0。
- 页面明确显示“离线规则后端（mock，非大模型）”；长文本完整显示并按 `[a,b)` 高亮；正常新投稿展示 `new_item_fallback`。
截图：`screens/04-blocked.png`、`screens/05-logs.png`、`screens/06_c04_mock.png`、`screens/07_longtext_highlight.png`、`screens/08_newitem_reason.png`。

## 6. 当前工作树性能复测

协议：真实 uvicorn、GET、K=10、两个优化开关组合、并发 1/4/8、每档 3 次、每次 240 个有效请求并丢弃 20 个 warmup，共 4320 条。

| 并发 | client P95 off→on (ms) | 变化 | server P95 off→on (ms) |
|---:|---:|---:|---:|
| 1 | 3.939 → 3.689 | -6.347% | 1.302 → 1.153 |
| 4 | 19.476 → 25.588 | +31.382% | 7.601 → 1.743 |
| 8 | 39.482 → 27.780 | -29.639% | 16.352 → 1.264 |

响应语义：2160 个配对请求全部一致=True。
冷/热缓存分项及阶段 P95 见 `results/perf_slices.csv`。不同请求的阶段 P95 不能相加得到端到端 P95；某一并发档的收益不能外推到全部负载。
旧 `reports/perf/` round5 仅作历史保留；当前版本以 `results/performance.json` 和 `results/perf_raw/` 为准。

## 7. 复现与剩余边界

```powershell
python scripts/experiment_classification.py
python scripts/experiment_recommendation.py
python scripts/experiment_evidence.py
python scripts/experiment_performance.py
python scripts/plot_experiments.py
python reports/day-06/verify_c01_c04.py
python reports/day-06/http_smoke.py
python scripts/run_final_tests.py
python scripts/summarize_results.py
python verify.py
python verify.py --repo .
```

仍属实验边界而非未完成事项：真实外部 LLM 未接入；性能在 mock 下测量；groupB 仅 16 条；句式分组表现明显低于随机/原文分组，不能宣称普遍泛化。

## 8. 验收状态与待人工事项

- 完整单元测试：117 tests，退出码 0；原始日志 `results/unittest-final.log`。
- 四阶段复跑：PASS；models/recommend/evidence/replay 退出码均为 0，`different_outputs=[]`。
- 回执：`runs/20261228_223528_f14aeacb/summary.json`。
- 默认静态验收：以 `results/final_verification.json` 最后一次运行结果为准。
- 待人工/本代码任务之外：唯一主稿 DOCX 与同版 PDF、PPT、真实贡献分工、演示视频，以及最终提交后的独立新克隆复核；这些未被自动标记为完成。
