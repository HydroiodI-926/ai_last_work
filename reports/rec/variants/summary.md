# Day 3 / 3.3 — F07 受控对照（原版 → 修方向 → alpha=0 → 冷启动改进）

**协议**（先于结果写好）：`reports/rec/protocol.md` / `configs/rec_protocol.json`。
同一划分（`_leave_out(R, 0.2, seed=42)`，train 4320 / test 970）、K=10、候选 `R_train[i,j]==0`、
`epochs=40, k=16, seed=42`；**所有变体同协议**，只有列明的差别。

原始数据：`reports/rec/variants/summary.csv`（机器可读）、`variants/details.json`、`variants/per_user.csv`；
命令：`..\.venv\Scripts\python.exe scripts/eval_recommend.py --data data --out reports/rec`（exit 0）。
`original` 用 `reports/rec/original/recommend_original.py`（= campus_llm_app 原版 sha `e2a66acd…`）。

## 1. F07 双用户算例（先红后绿）

双用户 n=2，k=2，seed=42，`R=0`（关闭重构，只走社交项），`W=[[0,1],[1,0]]`，`lr=.01, alpha=.6, epochs=1`：

- 初始 `||P_0−P_1|| = 0.2030086831`；
- 原版 `SocialMF.fit` `P_i += lr*alpha*diff`（diff = Σ_j W_ij(P_i−P_j)）→ **0.2054520956**（越拉越远，F07）；
- 修复后 `P_i -= lr*alpha*diff` → **0.2005798872**（变小 ✓）。

回归测试 `tests/test_recommendation.py::F07SocialTermDirectionTest`：
**修复前 FAIL ×2** → `reports/rec/logs/f07_prefix_fail.txt`；**修复后 OK** → `reports/rec/logs/f07_postfix_pass.txt`。
修复 = `ml/recommend.py` `SocialMF.fit` 的 `+=` → `-=` 一行（最小范围，不改公开签名，无开关）。

## 2. 变体结果（同一评估协议，全 320 用户）

| variant | 做了什么（公式） | p@10 (320×10) | Recall@10 | p@10 317 | **cold p@10 (20×10)** | cold hits | **cold p@10 (17×10)** | cold hits | hits |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `original` | 原版 SocialMF（F07 bug：社交项 +，alpha=.6） | 0.142187 | 0.4691 | 0.143533 | **0.01** | 2 | 0.011765 | 2 | 455 |
| `fix_social` | 仅修正方向：`P_i -= lr*alpha*diff`（alpha=.6） | 0.195 | 0.6433 | 0.196845 | **0.03** | 6 | 0.035294 | 6 | 624 |
| `alpha0` | alpha=0（社交项关掉；≡ MF，`alpha0_equals_mf=True`） | 0.178125 | 0.5876 | 0.179811 | 0.02 | 4 | 0.023529 | 4 | 570 |
| `cold_neighbor_score_avg` | fix_social 分数上，对 cold 用户 i：`S_i = Σ_k W[i,k]·S_fix[k]`（不归一） | 0.195937 | 0.6464 | 0.197792 | **0.045** | 9 | 0.052941 | 9 | 627 |
| `cold_group_category_prior` | fix_social 分数上，对 cold 用户 i：`S_i(j)=Σ_{k∈G_i}Σ_{j':cat(j')=cat(j)}Rtr[k,j]`，`G_i={k: users[k].group_id==users[i].group_id,k≠i}` | 0.196563 | 0.6485 | 0.198423 | **0.055** | 11 | 0.064706 | 11 | 629 |

（另：`popularity` 参考 cold20=0.03；ItemKNN cold20=0.045（见 `comparison.md` 基线表）。）

## 3. 读法与结论（不越界）

- **原版复现**：`original` = 0.142187 / cold20 0.01（hits 2/200）= Day 1 独立复跑值 ✓。
  原版 `SocialMF` 的社交项方向错（把用户推远），所以原版**没有**改善冷启动（0.01，比 MF 0.02 更差）；这是 sign 的后果。
- **仅修方向**：`fix_social` 整体 0.142187 → **0.195**（+0.0528），cold20 0.01→**0.03**（hits 2→6）。
  说明 F07 方向修复对整体与冷启动都有正贡献（对照 `alpha0`：0.178125 = MF，证明差异来自社交项）。
- **alpha=0**：与 MF 逐值相等（`alpha0_equals_mf=True`），是正确对照：社交项是唯一差别。
- **冷启动改进（两个都在 fix_social 上）**：`cold_neighbor_score_avg` cold20 0.03→**0.045**（9 hits）；
  `cold_group_category_prior` →**0.055**（11 hits，整体也提升到 0.196563）。两者都**只改 cold 用户的 score**，
  候选谓词 `R_train[i,j]==0` 与其余用户评分都不变（`variants/per_user.csv` 可复算）。
- **若实测偏离 0.01 的待验证原因**（不是结论）：0.01 只在 `original` 复现；`fix_social` 后 cold20=0.03
  是变动后的预期方向（原版 sign 是“越拉越远”的错，改对后才有邻居信号）。
  *待验证假设*：20 位 cold 的训练集交互分布为 1/9/10 位（0/1/2 条），其中 3 位无测试正例；
  分母从 20×10 换 17×10 就会把 same hits 从 0.01→0.011765、0.03→0.035294。冷启动绝对 hits 只有 2→6
  （一个 hit = 0.005），波动大，不能据 1 个 seed 下强结论；要多种子/重抽样复验。
- **未改变「只学习正反馈」目标**：所有变体都仍只对 `R[i,j] > 0` 的 j 做 SGD（没有全矩阵重构变体）；
  所以本轮没有另立 objective 变体。冷启动改进都是**评分阶段的后处理**（不改训练目标）。
- **注意**：修 sign 后 `ml/train.py --recommend` 的 socialmf 数字会变成 0.195（预期），不要拿它当原版复现；
  原版复现值一律查 `reports/rec/eval_summary.json → baselines_original`。
