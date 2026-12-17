# Day 2 / 2.2–2.3 — 超参数搜索产物（`reports/hparam/`）

入口（cwd = `ai_last_work-A`，配置在 `configs/hparam.json`）：

```powershell
python scripts/search_lr.py --data data --config configs/hparam.json --out reports/hparam
python scripts/search_kmeans.py --data data --config configs/hparam.json --out reports/hparam
```

两脚本均可独立执行、确定性复算（种子见配置）；`--out` 为报告根目录。

## 目录

| 路径 | 内容 |
| --- | --- |
| `lr/search_log.csv` | LR 全网格 30 个组合（l2 6 × lr 5）× 一行：组合/种子/状态/指标/耗时/`curve_file` |
| `lr/selection.json` | 选参结果（`selected_combo`、`selected_params`、`sealed_test`） |
| `lr/split.json` | 实际使用的划分索引：`train_pool_idx`(675) `test_idx`(225) `fit_idx`(540) `val_idx`(135) |
| `kmeans/search_log.csv` | K-Means 30 个 (k, seed) 组合（k 6 × seed 5）：silhouette / inertia / n_iter / 曲线引用 |
| `kmeans/summary_by_k.csv` | 按 k 跨种子聚合（mean/max/min/std silhouette, mean_inertia, mean_n_iter, seed42 参考） |
| `kmeans/selected.json` | 聚合结果 + `best_k_by_mean_silhouette`（供 Day 3 选参） |
| `curves/lr/lr00..lr29.csv` | 每组合 400 epoch 的 `epoch,train_loss,val_loss,val_macro_f1,val_accuracy`（实际迭代产生） |
| `curves/kmeans/km00..km29.csv` | 每 (k,seed) 的 `iteration,inertia`（实际迭代轮次） |
| `curves/index_lr.json` / `index_kmeans.json` | 曲线清单（combo -> path, n_rows） |
| `logs/prefix_test_fail.txt` | 修复前 F05/F06 回归测试**失败**的原始输出（先固化的证据） |
| `logs/postfix_regression_pass.txt` | 修复后同样的 7 个测试通过（exit 0） |

## 协议摘要（与 `configs/hparam.json` 对应）

**LR**
- 冻结分类划分 `ml/data.py:train_test_split(list(range(900)), 0.25, seed=7)` → **675 train pool / 225 封存 test**；
- 在 675 内再切 `train_test_split(list(range(675)), 0.2, seed=20261217)` → **540 fit / 135 val**（只用 val 选参）；
- 网格：`l2 ∈ {0.0001, 0.001, 0.01, 0.1, 0.3, 1.0}` × `lr ∈ {0.01, 0.05, 0.1, 0.2, 0.5}`，`epochs=400` 固定（`train.py` 默认 40 未用，这里取类默认 400 以看收敛）；
- 选参：`max val_macro_f1`；并列 → `min val_loss` → `combo_id` 升序；
- **封存 test 只在选参后评估 1 次**（`selection.json: sealed_test.evaluated_times = 1`，选择后以 675 train pool 重拟合）。

**K-Means**
- `R = build_matrix(inter, 320, 60)`；`X = R / (np.linalg.norm(R, axis=1, keepdims=True) + 1e-9)`（同 `train.py:86`）；
- `ks = (2,3,4,5,6,8)` × `seeds = 42..46`（5 个）× `iters = 100`；记录 `silhouette`、最终 `inertia`、`n_iter`（实际迭代轮数）、逐轮 inertia 曲线；
- `seed=42` 与 `docs/schema.md` §3.2 的单种子基线对齐；聚合按 k 的跨种子均值，`best_k_by_mean_silhouette = 2`。

## 关键数字（本轮实测）

- LR 全 30 组合 `status=ok`；`val_macro_f1` 最高 0.917762（20 个组合并列）→ 按 `val_loss` 最小选 **lr02 = (l2=0.0001, lr=0.1, epochs=400)**，`val_loss=0.310311`、`val_accuracy=0.925926`、`train_macro_f1=0.909233`；
- 选中组合封存测试（n=225）：**accuracy 0.911111，macro_f1 0.899862，loss 0.391781**（评估 1 次）；
- K-Means 按种子均值：k=2 最高 **0.143347**（max 0.143387, min 0.143228, std 6.2e-05，mean_inertia 205.13，mean_n_iter 6.2）；seed42 的 k=2 为 **0.143228**（对比 day-01 基线 0.1432）。
