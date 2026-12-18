# 推荐评估协议（Day 3 / 3.2）— `reports/rec/protocol.md`

> 冻结：本文件写于任何 3.3 变体结果之前；`configs/rec_protocol.json` 是机器可读版（同内容）。
> 任何「本轮实测」数字来自 `scripts/eval_recommend.py --data data --out reports/rec` 的 `eval_summary.json`。

## 1. 输入与快照

- 数据：`campus_llm_app/data/` 的副本 `ai_last_work-A/data/`（**未改**），`snapshot_id = b30d662739767d54ac9ee397b3cb4128875516d361695f4a68c1570757fcc86b`。
- 读：`ml/data.py:load_all("data")` → `users 320`, `items 60`, `social 971`, `interactions 5290`, `texts 900`, `context 5290`。
- `R = ml/data.py:build_matrix(inter, n_users=320, n_items=60)`，dtype float32，`R.sum() = 5290`（0/1 隐式反馈）。
- `W`：`ml/train.py:117-119` 同构：`for a,b,w in social_edges(...): W[a,b]=W[b,a]=w`（float32，320×320，非零 1942 = 2×971）。
- 数据文件指纹见 `configs/rec_protocol.json.data`。

## 2. 留出（与 Day 1 完全同一次，逐字复现）

```text
ml/train.py:_leave_out(R, ratio=0.2, seed=42)
  全流程 a single np.random.default_rng(42)，但按用户 i=0..319 顺序消费 rng.shuffle(idx)
  for i in range(320):
      idx = np.where(R[i] > 0)[0]
      if len(idx) < 2: Rtr[i, idx] = R[i, idx]; continue   # 无测试正例
      rng.shuffle(idx); cut = max(1, int(len(idx)*0.2))
      Rte[i, idx[:cut]] = 1; Rtr[i, idx[cut:]] = 1
```

本轮 `split_check.json` 实测（可由 `eval_recommend.py` 复算）：

| 项 | 值 |
| --- | ---: |
| R 正例（全量） | 5290 |
| `train_pos` | **4320** |
| `test_pos` | **970** |
| 重叠 | 0（`train+test=R`） |
| 有测试正例用户 | **317** |
| 无测试正例用户 | 3：`u0286`、`u0307`、`u0320` |
| 冷启动用户 `(Rtr>0).sum(1)<3` | **20** |
| 冷启动中有测试正例 | **17** |
| 冷启动无测试正例 | 3：`u0286`、`u0307`、`u0320` |
| holdout index sha256（= Day 1 `d1-holdout-index.json` 的 `index_sha256`） | **`0d6e79888f09418cec2631d67dd398df22009c7a29260e1d7452df8615df2c8e`**（match=True） |

- 冷启动 20 位的 `n_train` 分布：0 条 1 位、1 条 9 位、2 条 10 位；`n_test` 1 条 17 位、0 条 3 位。
- 原版口径 vs 有正例口径**都要列**：见 §3 的三个分母。

## 3. 评估协议（固定，所有模型与变体共用）

- `K = 10`。对用户 i 的候选 = `[j for j in np.argsort(S[i])[::-1] if R_train[i, j] == 0][:10]`
  （**候选谓词 `R_train[i,j]==0`**，与 `ml/recommend.py:108 precision_at_k` 的候选条件逐字相同；
  排序即原版 `np.argsort(S[i])[::-1]`，**不加**额外的 tie-break）。
- `hit_i = Σ_{j∈cand_i} R_test[i, j]`（0/1）。
- 指标（原版 `ml/recommend.py:103-130` 的三个函数逐字）：

| 指标 | 公式 | 分母说明 |
| --- | --- | --- |
| 整体 P@10（原版口径） | `Σ_i hit_i / (320×10)` | **含 3 位无测试正例**（u0286/u0307/u0320） |
| `p_at_10_317`（补充参考） | `Σ_{i: Rte[i]>0} hit_i / (317×10)` | 仅 317 位有正例 |
| Recall@10 | `Σ_i hit_i / Σ_i Rte[i] = Σ hit / 970` | 原版 `recall_at_k` |
| `cold_p_at_10_20`（原版口径） | `Σ_{i∈cold} hit_i / (20×10)` | **原版分母**，含 3 位无正例 |
| `cold_p_at_10_17`（有正例口径） | `Σ_{i∈cold∧test>0} hit_i / (17×10)` | 只 17 位 |
| 逐用户 `p_at_10_user` | `hit_i / 10` | 逐用户值；`mean_i p_at_10_user = 上一行整体 P@10` |

- 冷启动定义：`cold = (R_train[i] > 0).sum() < 3`（同 `cold_start_users(min_inter=3)` 默认）。
- 逐用户输出：`reports/rec/per_user.csv`（3.2 三个原版模型）、`reports/rec/variants/per_user.csv`（3.3 变体）
  — 每行 `model/variant, user_id, n_train, n_test, is_cold, is_cold_with_test, hits_at_10, p_at_10_user, top10_item_ids`
  （`top10_item_ids` 为分号分隔的 `iXXXX`，可逐一重算）。

## 4. 模型参数（原版复跑，Day 3 3.2）

| 模型 | 参数 | 来源 |
| --- | --- | --- |
| ItemKNN | `topk=30` | `ml/train.py:122` 原版 |
| MF | `k=16, epochs=40, lr=0.01, lam=0.05, seed=42` | `ml/train.py:123`（`epochs` 传 40） |
| SocialMF | `k=16, epochs=40, lr=0.01, lam=0.05, alpha=0.6, seed=42` | `ml/train.py:124` |

- `epochs=40` 来自 `ml/train.py:170` `--epochs default=40`；类自身默认 60 **未生效**（见 `docs/schema.md` §3.4）。
- 「原版」= `campus_llm_app/ml/recommend.py` 的只读副本 `reports/rec/original/recommend_original.py`
  （sha256 `e2a66acd23b5a5bd594184b508dc3808296358d14f810660e394154b2828191a`，与 `campus_llm_app/ml/recommend.py` 一致），
  用 `importlib` 载入，**不是**候选修改后的 `ml/recommend.py`。
- 结果三列对照：`reports/rec/comparison.md` / `comparison.json`（任务书 / 随包报告 / 本轮实测）。

## 5. 复算命令

```powershell
cd E:\pyproject\ai_last_work\ai_last_work-A
..\.venv\Scripts\python.exe scripts/eval_recommend.py --data data --out reports/rec
```

预期 stdout 开头 `eval_recommend: split train=4320 test=970 users_with_test=317 cold=20 cold17=17`
（退出码 0）。产物：`eval_summary.json`、`split_check.json`、`comparison.{json,md}`、`per_user.csv`、
`variants/{summary.csv,per_user.csv,details.json}`；stdout 原样在 `logs/eval_recommend_stdout.txt`。

- 复核：`split_check.holdout_index_sha256 == 0d6e…c8e`（Day 1）；`per_user.csv` 每模型 320 行且
  `Σ hits_at_10 / 3200` 等于 `eval_summary.json.baselines_original[*].p_at_10`；
  `variants/summary.csv` 的 `cold_p_at_10_20` 等于 `cold_hits_20 / 200`。
- 本协议**不**重跑 `ml/train.py`（它写 `reports/recommend.*`），也不改 `data/*.csv` / `docs/*`。
