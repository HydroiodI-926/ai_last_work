# Day 3 / 3.1 — 选参报告（LR & K-Means）

| 属性 | 内容 |
| --- | --- |
| 任务 | 3.1｜从**验证结果**、**跨种子稳定性**、**运行成本**三方面选参 |
| 日期 | 2026-12-18 |
| 依据 | `reports/hparam/lr/search_log.csv`（30 组）、`reports/hparam/kmeans/{search_log.csv,summary_by_k.csv}`（30 组）、`reports/hparam/selection_stability.{json,csv}`（本轮新增）、`curves/**` |
| 种子 | 划分类 `7`；验证切分 `20261217`（另 4 个稳定性种子见 §3）；聚类 `42`–`46`；MF/SocialMF 初始化 42（3.2/3.3 用） |
| 状态 | 参数已定；**封存测试集不再评估**（沿用 Day 2 唯一一次） |

## 0. 最终选择（结论）

| 模型 | 最终选择 | 关键指标（验证集） |
| --- | --- | --- |
| 逻辑回归 LR | **`lr02` → `l2=0.0001, lr=0.1, epochs=400`** | val_macro_f1 **0.917762**，val_loss **0.310311**，val_accuracy 0.925926，train_macro_f1 0.909233 |
| K-Means | **`k=2`** | 5 种子 mean silhouette **0.143347**，std 6.2e-05，mean_inertia 205.13，mean_n_iter 6.2（seed42 0.143228） |

- LR 最终选择就是 Day 2 `lr/selection.json` 的 `selected_combo = lr02`（一致，未改选）。
- **封存测试集**（225 条）：沿用 Day 2 `lr/selection.json` 的**唯一一次**评估 —— `evaluated_times=1`，
  accuracy 0.911111 / macro_f1 0.899862 / loss 0.391781（`fit_on=675 train pool`）。
  **本轮未再评**；本轮没有跑 `scripts/search_lr.py`，跨种子稳定性只用 675 train pool 内的数据（见 §3）。

## 1. 依据一：验证结果（Day 2 搜索日志）

### 1.1 LR（`reports/hparam/lr/search_log.csv`，30 组合 = l2 6 × lr 5，epochs 400）

选参**只用验证集 135 条**（`seed_validation=20261217`），不看 225 条封存 test（`seed_split=7`）。
规则（预注册、可复算）：`val_macro_f1` 最大 → `val_loss` 最小 → `combo_id` 升序。

| 排名 | combo_id | l2 | lr | val_macro_f1 | val_loss | val_accuracy | train_macro_f1 | sec |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | **lr02** | 0.0001 | 0.1 | **0.917762** | **0.310311** | 0.925926 | 0.909233 | 0.3065 |
| 2 | lr03 | 0.0001 | 0.2 | 0.917762 | 0.313149 | 0.925926 | 0.909233 | 0.2635 |
| 3 | lr07 | 0.001 | 0.1 | 0.917762 | 0.317522 | 0.925926 | 0.909233 | 0.3247 |
| 4 | lr08 | 0.001 | 0.2 | 0.917762 | 0.320976 | 0.925926 | 0.909233 | 0.2909 |
| 5 | lr04 | 0.0001 | 0.5 | 0.917762 | 0.323895 | 0.925926 | 0.909233 | 0.2714 |

- 30 个组合 **status 全 ok**，`val_macro_f1` 最高 0.917762 有 **20 个组合并列**（并列不靠猜：见 tie-break）。
- 并列的第一层里取 `val_loss` 最小 = **0.310311（lr02）**；`candidate_count=30`。
- 最差组合 lr27（l2=1.0, lr=0.1）val_macro_f1 0.403178 —— 说明大 L2 明显过度正则；搜索空间覆盖到有效范围。
- 20 个并列组合的数字都可由 `lr/search_log.csv` 复算（`val_macro_f1` 降序、`val_loss` 升序、`combo_id` 升序）。
- 曲线（真实迭代，400 epoch）：`reports/hparam/curves/lr/lr02.csv` = `epoch,train_loss,val_loss,val_macro_f1,val_accuracy`。
  第 1 epoch train_loss 1.32836 / val_loss 1.326803 / val_macro_f1 0.714378 → 第 400 epoch train_loss 0.321104 /
  val_loss 0.310311 / val_macro_f1 0.917762（逐 epoch 见该文件）。

### 1.2 K-Means（`reports/hparam/kmeans/summary_by_k.csv`，6 个 k × 5 个 seed = 30 组）

固定归一化交互矩阵：`X = R / (np.linalg.norm(R, axis=1, keepdims=True) + 1e-9)`（同 `ml/train.py:86`）。

| k | mean_silhouette | max | min | std | mean_inertia | mean_n_iter | seed42_silhouette |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **2** | **0.143347** | 0.143387 | 0.143228 | **6.2e-05** | 205.13 | 6.2 | 0.143228 |
| 3 | 0.109319 | 0.115781 | 0.097827 | 0.00659 | 197.94 | 10.0 | 0.115781 |
| 4 | 0.081581 | 0.096535 | 0.067175 | 0.011964 | 190.35 | 13.2 | 0.092061 |
| 5 | 0.065843 | 0.08847 | 0.006015 | 0.030831 | 186.02 | 7.2 | 0.066698 |
| 6 | 0.068387 | 0.086186 | 0.013445 | 0.027697 | 182.79 | 7.4 | 0.075593 |
| 8 | 0.070312 | 0.089513 | 0.026409 | 0.022745 | 176.95 | 10.2 | 0.089513 |

- 规则：`mean_silhouette` 最大 → **k=2**（0.143347）。与 `kmeans/selected.json` 的 `best_k_by_mean_silhouette=2` 一致。
- k=2 的 max/min 差 **1.6e-4**、std 6.2e-05，是 6 个 k 里最稳的；次优 k=3 只有 0.109319，差 **0.034**（> 5 个标准差）。
- `seed=42` 单种子：k=2 的 0.143228 = Day 1 基线 0.1432，可对比。

## 2. 依据二：跨种子稳定性（本轮新增，只用 675 train pool）

证据：`reports/hparam/selection_stability.json` / `selection_stability.csv` / `selection_stability_kmeans.csv`；
脚本：`scripts/selection_stability.py`（可复算，退出码 0）。

### 2.1 LR：换 5 个 validation split seed 重切 540/135 重跑全部 30 个候选

- 只使用 `train_test_split(range(900), 0.25, seed=7)` 得到的 **675 train pool**；
  在其内 `train_test_split(range(675), 0.2, seed=valid_seed)` → 每次 540 fit / 135 val。
  **未接触 225 封存 test_idx**（脚本内有集合断言：所有 fit/val 索引 ∩ test_idx = ∅）。
- 验证种子：`20261217`（Day 2 原 seed） + `20261218, 20261219, 20261220, 20261221`（共 5 个，见 json `validation_seeds`）。
- 重跑 30 组合 × 5 种子 = 150 次 fit（400 epochs，同 `configs/hparam.json` 的 l2×lr 网格）。
- 结果（`selection_stability.csv` 排序第 1，`rank_by_mean=1`）：**lr02** mean 0.920432、std 0.009813、
  min 0.90304、max 0.932132、mean val_loss 0.343819。
- 并列：mean val_macro_f1 最高 0.920432 也是 **20 个组合并列**（同 std 0.009813）→ 按 mean val_loss 最小取
  **lr02**（0.343819，其后 lr07 0.35058、lr01 0.351171）。
- 逐 seed 的 winner（同 Day2 规则：max val_f1 → min val_loss → combo_id）：
  `20261217 lr02`、`20261218 lr02`、`20261219 lr02`、`20261220 lr02`、**`20261221 lr01`** → `winner_counts={lr02:4, lr01:1}`。
  唯一不同的 20261221：lr01 与 lr02 同 val_f1 0.90304，val_loss 0.404569 vs 0.410625，两者差 0.006；这里只报告观测差值，不作“噪声级”归因。
  → **lr02 在 5 个种子中 4 个排第一，平均也第一**，选参稳定；lr01 不是反复赢家。
- 结论：跨种子稳定性支持 **lr02**（不是偶发于 seed 20261217 的偶然；5 个 seed 的 mean/rank 一致）。

### 2.2 K-Means：5 个 seed 的 per-seed best k

- 由 `reports/hparam/kmeans/search_log.csv` 逐 seed 取 silhouette 最大：
  `{42: 2, 43: 2, 44: 2, 45: 2, 46: 2}` → `winner_counts={2:5}`，**5/5 seed 均选 k=2**。
- 数值见 `selection_stability_kmeans.csv`（= `summary_by_k.csv`）与 `selection_stability.json.kmeans`。

## 3. 依据三：运行成本（`sec` / `n_iter`，来自 Day 2 搜索日志）

| 项 | 值 |
| --- | ---: |
| LR 30 组合 `sec` 合计 / 均值 / 范围 | 8.45 s / 0.2817 s / 0.1611–0.4408 s |
| LR 选中 lr02 的 `sec` | 0.3065 s（中位附近，**不构成选择理由**） |
| LR 单组合 epochs / n_fit / n_val | 400 / 540 / 135 |
| K-Means 30 组合 `sec` 合计 / 均值 | 1.68 s / 0.056 s |
| K-Means k=2 的 mean_sec / mean_n_iter | 0.045 s / 6.2（6 个 k 里 mean_n_iter 最小） |
| K-Means k=8 的 mean_sec / mean_n_iter | 0.066 s / 10.2（最大） |

- 成本量级都很小（秒级）；**成本**不是 LR 的区分度依据：30 组合 sec 差 ≤ 0.28s、与指标无单调关系
  （如 top5 的 lr03 0.2635 比 lr02 0.3065 更便宜，但 val_loss 差 0.0028 排第 2）。
  选参依据以 **验证指标** 为主，成本仅确认「选中配置可负担」。
- K-Means 的 k=2 在 6 个候选中 mean_n_iter（6.2）与 mean_sec（0.045）都最小 → 成本与指标同向，无冲突。

## 4. 选参规则复算（一行命令）

```powershell
# 由 Day2 日志复算 LR 排序: val_macro_f1 降序 -> val_loss 升序 -> combo_id 升序 -> 第 1 即 lr02
python -c "import csv;r=list(csv.DictReader(open('reports/hparam/lr/search_log.csv',encoding='utf-8')));r.sort(key=lambda x:(-float(x['val_macro_f1']),float(x['val_loss']),x['combo_id']));print(r[0]['combo_id'],r[0]['val_macro_f1'],r[0]['val_loss'])"
# 跨种子稳定性（可复算，10s，只用 train pool；不碰 test）
python scripts/selection_stability.py --data data --config configs/hparam.json --out reports/hparam
# K-Means 聚合读 kmeans/summary_by_k.csv (k=2 行 mean_silhouette=0.143347)
```

- 证据文件：`reports/hparam/lr/search_log.csv`、`lr/selection.json`、`lr/split.json`、
  `kmeans/search_log.csv`、`kmeans/summary_by_k.csv`、`kmeans/selected.json`、
  `curves/lr/lr02.csv`、`curves/kmeans/**`、`selection_stability.{json,csv}`、`selection_stability_kmeans.csv`。
- 复算所依赖的划分：`train_test_split(range(900),0.25,seed=7)` → 675/225（`lr/split.json` 的
  `train_pool_idx`/`test_idx`）；675 内 `seed=20261217` → `fit_idx` 540 / `val_idx` 135。
- **本轮没有重跑 `scripts/search_lr.py`**（会二次评估 225 条封存 test；`sealed_test.evaluated_times` 已为 1）。
  也未改 `lr/search_log.csv`、`kmeans/search_log.csv` 等既有文件（仅新增 selection*）。

## 5. 最终选择对应的封存测试结果（沿用 Day 2 唯一一次；本轮未再评）

| 项 | 值 | 来源 |
| --- | ---: | --- |
| 封存 test 大小 | 225 | `lr/selection.json.sealed_test.n` |
| accuracy | 0.911111 | 同上 |
| macro_f1 | 0.899862 | 同上 |
| loss | 0.391781 | 同上 |
| evaluated_times | **1** | 同上（Day2 唯一一次） |
| fit_on | 675 train pool（选参后重拟合） | 同上 |

> 复用说明：本轮只在 §0/§5 引用这一组数字，**未产生新的 test 评估**；`selection_stability.py`
> 不读 `split.json` 的 `test_idx`，其输入只来自 675 train pool（代码断言）。

## 6. 未做 / 局限

- 跨种子稳定性只是 **validation split 重抽样**（5 个 seed，30 组合 × 5 = **150 次 fit**）；不是重复训练
  LR 的随机初始化（LR 初始化全零、确定性，无 init 随机性）。
- LR 的 `val_macro_f1` 在 20 个组合上完全并列（同 5 个 seed 同值，std 同 0.009813）→ 真正的区分来自
  `val_loss` 的 tie-break；这只是「并列候选内最稳」的结论，不是「lr02 唯一显著最优」。
- `epochs=400` 固定未搜索；`epochs` 的取法见 `configs/hparam.json`（Day 2 已定，未改）。
- 无「候选数」以外的新候选；未看 225 test。

## 7. 后续原文/句式分组补充（当前统一仓库）

- 脚本：`scripts/experiment_classification.py`；明细：`results/lr_splits.csv`、`results/lr_grid.csv`；图：`figures/01_lr.png`。
- 只在同一 675 条训练池内划分，封存 225 条测试集未参与拟合或选参。900 条文本共有 121 条不同原文；225 条封存测试原文均曾在训练池出现。
- 锁定原选中配置 `lr=0.1,l2=0.0001`（lr02）作协议对照：完全未见原文的 5 次分组验证 mean Macro-F1=0.899586；完全未见句式模板的 4 折验证 mean Macro-F1=0.503450。
- 因而 §5 的随机划分封存成绩只能代表原协议，不能外推为对全新句式的同等泛化能力。完整均值、范围、预测哈希与发散组合状态见 `results/classification_summary.json`。
