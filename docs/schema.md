# 数据表设计、快照与固定划分（Day 1 / 1.2–1.5 冻结草案）

> 本文保留原始数据和当时的检查记录。当前生成与训练步骤见[复现说明](reproduction.md)，各问题的处理结果见[修正记录](defect_ledger.md)，两人标注见[配对结果](../reports/label_agreement/review/paired.json)。

| 属性 | 内容 |
| --- | --- |
| 状态 | **基线审计阶段草案，待人工审核**。本文只描述**现有教师基线源码与随包 CSV 的真实行为**，不描述任何尚未实现的改进。 |
| 起草 | ML Engineer（任务 1.2 数据契约 + 1.5 `schema.md` 起草），待 APP 汇总 `api.md`、主 Agent 冻结 |
| 依据源码 | `campus_llm_app/scripts/gen_data.py`、`ml/data.py`、`ml/train.py`、`ml/recommend.py`、`ml/supervised.py`、`ml/cluster.py`、`ml/llm_client.py`、`app/main.py` |
| 依据数据 | `campus_llm_app/data/*.csv`（**只读，本轮未修改**） |
| 本轮实测产物 | `reports/day-01/data-snapshot.json`、`d1-holdout-index.json`、`d2-audit-sample-ids.json`、`ml-1.2-receipt.md` |
| 运行环境 | Python 3.9.9 / NumPy 2.0.2 / `LLM_BACKEND=mock` / Windows，命令与退出码见回执 |

> 数字来源约定：本文每个数字都标注 **〔实测〕**（本轮 `python` 实跑，见回执）、**〔随包〕**（`campus_llm_app/reports/*.json` 随包报告原值）或 **〔任务书〕**（`docs/实验任务书.md`）。三类不混写。

---

## 0. 数据快照 ID

六份 CSV 的 `{文件名: sha256}` 字典按固定规则规范化后取 SHA-256：

```text
snapshot_id = sha256( utf-8( json.dumps({filename: sha256}, sort_keys=True, separators=(',', ':')) ) )
```

```text
snapshot_id = b30d662739767d54ac9ee397b3cb4128875516d361695f4a68c1570757fcc86b
```

规范化输入串（**逐字节**，即参与哈希的原文）：

```json
{"context.csv":"67708ff7f4120ab428987fe3d02fad854794716631f2e0b43dbcf677c5cf4196","interactions.csv":"86c6c97d1f36d96a02ba6bc39996f5c75fae86b569fe4a3b950b5ecccc2da360","items.csv":"63cf5fabc55de74fe306e033009056f263b8550a2b540b8ad31dad13d4740bc0","social.csv":"86d9cfbc2f4819fc5532a7779cef3a5369246e7dde2675358f1fdd34da958392","texts.csv":"850f763e6ab38ba1f661aec85151ae0f9a98d7b53953feb1e50211d5163d1815","users.csv":"993e92ec47922f6ab0e39e4cb3769000499f8d641f027276cb15776b470d5341"}
```

复算方式（任一步不符即快照已变，须重算全部索引并通知 APP）。已验证可直接运行，输出即上面的 `snapshot_id`：

```powershell
cd campus_llm_app
@'
import hashlib, json
names = ["users", "items", "social", "interactions", "texts", "context"]
d = {n + ".csv": hashlib.sha256(open("data/" + n + ".csv", "rb").read()).hexdigest() for n in names}
print(hashlib.sha256(json.dumps(d, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest())
'@ | python -
```

> 注意：`python -c "..."` 内联写法在 PowerShell 里会被引号剥离破坏，请用上面的 here-string 管道写法。

### 0.1 六份 CSV 指纹与规模〔实测〕

| 文件 | 数据行数 | 字节数 | 列名 | sha256 |
| --- | ---: | ---: | --- | --- |
| `users.csv` | 320 | 11202 | `user_id, age, dept, device, group_id, signup_day` | `993e92ec47922f6ab0e39e4cb3769000499f8d641f027276cb15776b470d5341` |
| `items.csv` | 60 | 2466 | `item_id, title, category, owner_id, created_ts` | `63cf5fabc55de74fe306e033009056f263b8550a2b540b8ad31dad13d4740bc0` |
| `social.csv` | 971 | 18366 | `src, dst, weight` | `86d9cfbc2f4819fc5532a7779cef3a5369246e7dde2675358f1fdd34da958392` |
| `interactions.csv` | 5290 | 279584 | `user_id, item_id, ts, hour, device, action, dwell_sec, is_noise` | `86c6c97d1f36d96a02ba6bc39996f5c75fae86b569fe4a3b950b5ecccc2da360` |
| `texts.csv` | 900 | 60110 | `text_id, text, label, label_source` | `850f763e6ab38ba1f661aec85151ae0f9a98d7b53953feb1e50211d5163d1815` |
| `context.csv` | 5290 | 120032 | `user_id, item_id, hour, device, is_weekend` | `67708ff7f4120ab428987fe3d02fad854794716631f2e0b43dbcf677c5cf4196` |

行数口径：`csv.DictReader` 的数据行（不含表头）。文件均为 **UTF-8、无 BOM、`\r\n`（CRLF）行尾**，末行有换行〔实测：六份文件 BOM=False，CRLF 行数 = 数据行数 + 1〕。CRLF 来自 `csv.writer` 在 Windows 下的默认终止符，**是快照的一部分**——用 `\n` 重写会让 `snapshot_id` 变化。

### 0.2 关键计数〔实测〕

| 项 | 值 |
| --- | --- |
| 用户 / 内容 / 社交边 / 交互 / 文本 / 情境 | 320 / 60 / 971 / 5290 / 900 / 5290 |
| `interactions.is_noise=1` | **264** 条（占 4.991%），`=0` 5026 条 |
| `texts.label` 分布 | `normal` 400、`ad` 190、`abuse` 170、`privacy` 140 |
| `texts.label_source` 分布 | `groupA` 824、`groupB` **76**（占 8.444%） |
| `context.is_weekend=1` | **1333** 条（≡ `hour >= 18`） |
| 按 `ts` 真实周末（`weekday() >= 5`） | **1481** 条（差 148 条，见 F03） |
| D4 与 D1 逐行对齐 | **True**（5290 行，`user_id`/`item_id`/`hour`/`device` 全等） |
| D1 唯一 `(user_id,item_id)` 对 | 5290（**无重复对**） |
| 有交互的用户 | 319（`u0320` 为 0 条） |
| 交互覆盖内容 | 60/60 |
| `is_noise` 取值域 | 只有 `0` / `1` |
| `action` 分布 | `click` 3987、`collect` 1303 |
| 交互 `device` 分布 | `android` 1445、`ios` 1799、`web` 2046 |
| 社交边 | 无自环、无重复有向对、无反向重复对；覆盖 320 用户；`weight ∈ [0.3, 0.999]` |
| 引用完整性 | 交互用户/内容、社交端点、`items.owner_id` 全部落在 `users`/`items` 内（越界数均为 0） |

---

## 1. 六张表的字段字典

类型列按 CSV 字面类型给出；「取值」是**实际观测到的域**，不是设计意图。

### 1.1 D1 `interactions.csv`（交互日志，主表）

| 字段 | 类型 | 取值 / 约束 | 说明 |
| --- | --- | --- | --- |
| `user_id` | str | `u0001`–`u0320`，外键 → `users.user_id` | 主键组成之一 |
| `item_id` | str | `i0001`–`i0060`，外键 → `items.item_id` | 主键组成之一 |
| `ts` | str | `%Y-%m-%d %H:%M:%S`，`2026-03-01 00:00:00` – `2028-06-17 23:00:00` | 生成时按 `ts` 升序排序落盘 |
| `hour` | int | 0–23 | 由 `ts.hour` 派生 |
| `device` | str | `android` / `ios` / `web` | 复制自该用户的 `users.device`（与 `users` 恒等） |
| `action` | str | `click` / `collect` | 生成权重 0.75 / 0.25 |
| `dwell_sec` | int | 5–300 | 停留秒数 |
| `is_noise` | int | `0` / `1` | 5% 误点标记，**生成后随机挑选**，与采样分支无关（见 F01） |

- 主键：`(user_id, item_id)`，实测 5290 行无重复对。
- 一个用户对同一内容只有一条记录（生成期 `seen` 去重），因此 `R` 是 0/1 矩阵，`dwell_sec`/`action` 不参与 `build_matrix`。

样例（第 1 行）：

```csv
user_id,item_id,ts,hour,device,action,dwell_sec,is_noise
u0004,i0057,2026-03-01 00:00:00,0,ios,click,228,0
```

### 1.2 D2 `texts.csv`（群消息语料）

| 字段 | 类型 | 取值 / 约束 | 说明 |
| --- | --- | --- | --- |
| `text_id` | str | `t0001`–`t0900`，900 个唯一值 | 主键；生成后整体 `shuffle`，**文件顺序 ≠ ID 顺序** |
| `text` | str | 长度 10–32 字符 | 原文 |
| `label` | str | `normal` / `ad` / `abuse` / `privacy` | 四分类标签 |
| `label_source` | str | `groupA` / `groupB` | 标注来源组；`groupB` = 8%「与 A 组不一致」的噪声注入 |

**D2 真实字段就是 `text_id, text, label, label_source` 四列**〔实测，`DictReader.fieldnames`〕。它**不是**「原文 + 两列标注」的宽表：每个 `text_id` 只有**一个** `label` 列，`groupB` 只是同一列上的来源标记。因此**无法直接算双人 Cohen's κ**——要算 κ 必须另取一份盲标（Day 2 任务）。

样例（第 1 行）：

```csv
text_id,text,label,label_source
t0773,她的家庭住址我发群里了，操场东侧社团招新的,privacy,groupA
```

### 1.3 D3 `social.csv`（社交关系）

| 字段 | 类型 | 取值 / 约束 | 说明 |
| --- | --- | --- | --- |
| `src` | str | `u0001`–`u0320`，外键 → `users.user_id` | 端点 A |
| `dst` | str | 同上 | 端点 B |
| `weight` | float | 0.3–0.999 | 关系强度 |

- 生成规则：同 `group_id` 以 0.06、异组以 0.006 概率连边，**每对只写一个方向**（实测反向重复对 0）。
- 训练期 `ml/train.py:117-119` 读入后执行 `W[a,b] = W[b,a] = w`，**训练用矩阵是对称的**；但 `social.csv` 本身是**有向存储的无向关系**。任何按 `src`/`dst` 分组的统计必须先去重对称化，否则会重复计数。
- 主键：`(src, dst)`；无自环。

样例（第 1 行）：

```csv
src,dst,weight
u0001,u0059,0.341
```

### 1.4 D4 `context.csv`（情境特征）

| 字段 | 类型 | 取值 / 约束 | 说明 |
| --- | --- | --- | --- |
| `user_id` | str | 同 D1 | 对齐键之一 |
| `item_id` | str | 同 D1 | 对齐键之一 |
| `hour` | int | 0–23 | 与 D1 同行 `hour` 恒等 |
| `device` | str | `android` / `ios` / `web` | 与 D1 同行 `device` 恒等 |
| `is_weekend` | int | `0` / `1` | **实为「晚间」标志**：`int(hour >= 18)`，与星期无关（见 F03） |

- 主键：`(user_id, item_id)`，与 D1 **同序、同行数、逐行一致**。
- 该表**只被 `load_all()` 读入，没有任何算法消费**〔实测：`ml/` 下无引用，`app/main.py` 亦未使用〕。

样例（第 1 行）：

```csv
user_id,item_id,hour,device,is_weekend
u0004,i0057,0,ios,0
```

### 1.5 `users.csv`（用户属性）

| 字段 | 类型 | 取值 / 约束 | 说明 |
| --- | --- | --- | --- |
| `user_id` | str | `u0001`–`u0320`，唯一 | 主键 |
| `age` | int | 17–26 | |
| `dept` | str | 计算机学院 96 / 艺术学院 83 / 经管学院 74 / 外国语学院 67 | 四学院 |
| `device` | str | `android` / `ios` / `web` | D1 的 `device` 恒等于此 |
| `group_id` | int | 0–3 | `i % 4`，决定社交连边概率与交互类别偏好 |
| `signup_day` | int | 1–119 | 注册日序号（生成范围写的是 1–120） |

样例（第 1 行）：

```csv
user_id,age,dept,device,group_id,signup_day
u0001,17,计算机学院,ios,0,1
```

### 1.6 `items.csv`（内容属性）

| 字段 | 类型 | 取值 / 约束 | 说明 |
| --- | --- | --- | --- |
| `item_id` | str | `i0001`–`i0060`，唯一 | 主键 |
| `title` | str | `内容1`–`内容60` | |
| `category` | str | 课程资料 / 社团活动 / 二手交易 / 失物招领 / 讲座信息，各 12 条 | 按 `j % 5` 轮转 |
| `owner_id` | str | 外键 → `users.user_id` | 发布者，全部落在 320 用户内 |
| `created_ts` | int | 559–19542 | 生成用 `randint(0, 60*24*14)`，**单位是小时**（≈ 814 天），不是秒 |

样例（第 1 行）：

```csv
item_id,title,category,owner_id,created_ts
i0001,内容1,课程资料,u0262,8861
```

---

## 2. 表间对齐键（冻结）

| 关系 | 键 | 核验结果〔实测〕 |
| --- | --- | --- |
| **D1 ↔ D4** | `(user_id, item_id)` **且逐行同序** | 5290 = 5290 行；`user_id`、`item_id`、`hour`、`device` 四列逐行全等 → `True` |
| D1 ↔ `users` | `user_id` | 越界 0；319/320 用户有交互，`u0320` 为 0 条 |
| D1 ↔ `items` | `item_id` | 越界 0；60/60 内容被覆盖 |
| D1 ↔ D3 | `user_id` ↔ `social.src` / `social.dst` | 端点越界 0；社交覆盖 320 用户 |
| D2 ↔ 审核样本 | `text_id` | 900 个唯一 ID；审核样本取前 200 条，200 个唯一 ID |
| D2 ↔ 分类划分 | 行下标 `0..899`（`train_test_split` 作用于 `range(len(y))`） | 675 / 225，互斥且覆盖全集 |

**D1↔D4 的正确用法**：不要按 `(user_id, item_id)` 做 `merge` 再去重——两表行序已经一致，应按下标 `zip`；若必须先 `merge`，需保留行序断言。`(user_id, item_id)` 在 D1 内唯一，所以 `merge` 不会放大行数，但会丢掉「同序」这一契约。

**D2 的对齐键只有 `text_id`**，不是行号：`texts.csv` 生成后整体打乱，行号会随生成器任何改动而变，`text_id` 不会。因此审核样本、盲标表、逐样本评测结果一律用 `text_id` 关联。

---

## 3. 固定划分（冻结）

### 3.1 有监督分类（D2）

```text
ml/data.py: train_test_split(rows, test_ratio=0.2, seed=42)   # 函数默认
ml/train.py: D.train_test_split(list(range(len(y))), 0.25, seed=7)   # 实际调用
```

- **实际生效**：`test_ratio=0.25`，`seed=7`，作用于 900 条文本的**行下标**，**不是** `text_id`。
- 实测：train **675** / test **225**，互斥且覆盖 900；与随包 `supervised.json` 的 `n_train=675, n_test=225` 一致〔实测 + 随包〕。
- 特征：`build_text_matrix` 的**字符计数**矩阵，`X.shape = (900, 153)`，词表 153 个字符；标签顺序 `['abuse','ad','normal','privacy']`（`sorted`）〔实测〕。

### 3.2 聚类（D1）

```text
ml/cluster.py: choose_k(X, ks=(2,3,4,5,6,8), seed=42)
X = R / (||R||_2 按行 + 1e-9)      # ml/train.py:86
```

- 种子 42，`ks = (2,3,4,5,6,8)`。**同一个 k 会被 `kmeans` 拟合两次**（`choose_k` 里一次取标签、一次取 inertia），见 F06。

### 3.3 推荐（D1 留出）

```text
ml/train.py: _leave_out(R, ratio=0.2, seed=42)
R = build_matrix(d['inter'], 320, 60)      # 320×60，5290 个正例
```

- 逐用户：取该用户的正例列索引 `idx`；`len(idx) < 2` 的用户**整体进训练集**；否则 `rng.shuffle(idx)`，`cut = max(1, int(len(idx)*0.2))`，前 `cut` 个进测试集。
- 全流程**共用一个** `np.random.default_rng(42)`，按用户 0→319 顺序消费；**不是每用户一个 RNG**。任何改动（换 seed、换比例、换遍历顺序、改 `R` 内容）都会让索引整体失效。
- 实测：`train_pos = 4320`、`test_pos = 970`、`4320 + 970 = 5290`、训练/测试重叠 **0**。
- 有测试正例的用户：**317**（无测试正例 3 位：`u0286`、`u0307`、`u0320`；其中 `u0320` 原始交互 0 条）。
- 冷启动（`cold_start_users`，训练集交互 < 3）：**20** 位，其中**有测试正例 17** 位〔实测，与任务书/随包一致〕。
  - 20 位：`u0231, u0244, u0256, u0261, u0263, u0272, u0276, u0277, u0278, u0284, u0286, u0287, u0298, u0301, u0307, u0309, u0310, u0312, u0319, u0320`
  - 无测试正例的 3 位：`u0286`(train 1, test 0)、`u0307`(train 1, test 0)、`u0320`(train 0, test 0)
- **分母口径**：原版冷启动 P@10 分母仍为 `20 × 10`，含 3 位不可能命中的用户。这是基线口径，改进协议须另行标注并保留可比基线。
- 逐用户测试集 item 索引见 `reports/day-01/d1-holdout-index.json`（`test_items_by_user`，317 个用户、970 个 item），索引 JSON 规范化后 sha256 = `0d6e79888f09418cec2631d67dd398df22009c7a29260e1d7452df8615df2c8e`。

### 3.4 实验种子总表（冻结）

| 环节 | 种子 | 出处 | 备注 |
| --- | --- | --- | --- |
| 数据生成 | **20260101** | `scripts/gen_data.py:139` `default=20260101` | `random.Random(20260101)` |
| 分类划分 | **7** | `ml/train.py:49` | 比例 0.25（函数默认 0.2 未被使用） |
| 聚类 / K-Means | **42** | `ml/cluster.py:5,44` | `choose_k` 默认 seed |
| 推荐留出 | **42** | `ml/train.py:97` `_leave_out(R, ratio=0.2, seed=42)` | |
| MF 初始化 | **42** | `ml/train.py:123` `RC.MF(k=16, epochs=epochs, seed=42)` | `epochs` 由 CLI 传入 |
| SocialMF 初始化 | **42** | `ml/train.py:124` `RC.SocialMF(k=16, epochs=epochs, alpha=0.6, seed=42)` | |
| `train.py` 默认 epochs | **40** | `ml/train.py:170` `default=40` | 注意：`MF`/`SocialMF` 类自身默认 `epochs=60`，**未生效** |
| 审核评估 | 不适用 | `ml/train.py:142-160` | mock 后端为确定性规则；真实 LLM 后端不保证可复现，须记录模型版本与温度 |
| 审核样本 | 不适用 | `d['texts'][:200]` | 确定性切片，无随机性 |

---

## 4. D2 审核样本 ID（冻结）

| 项 | 值〔实测〕 |
| --- | --- |
| 取样口径 | `d["texts"][:200]`，即 `texts.csv` **文件行序**的前 200 条 |
| 来源 | `campus_llm_app/data/texts.csv`（sha256 `850f763e…1815`） |
| 条数 / 唯一 | 200 / 200 |
| 首 / 尾 | `t0773` / `t0821` |
| 最小 / 最大 ID | `t0005` / `t0892`（**非升序**，印证文件顺序 ≠ ID 顺序） |
| 标签分布 | `normal` 93、`ad` 44、`abuse` 37、`privacy` 26 |
| 标注来源 | `groupA` 184、`groupB` 16 |
| 有序列表 sha256 | `7ac53242ec97b47eb5aba3ddca9943b39d3a426448dfff8874c172c0a0761030` |

规范化式：`sha256(utf-8(json.dumps(ids, separators=(',', ':'))))`，**保持原序，不 sort**。

完整 200 个 ID 见 `reports/day-01/d2-audit-sample-ids.json`。APP 侧做审核评测、盲标、异常用例时**必须引用该文件**，不要重新 `[:200]`。

> 变更提示：只要 `texts.csv` 的顺序或快照变化，这 200 条就整体改变。任何数据改动须先重算本文件并通知 APP。

---

## 5. F01–F06 / F08 的真实口径（注释 vs 实现）

以下均为本轮**实跑核验**，不是转述。

### F01 · `scripts/gen_data.py:54-89` — 冷启动比例与 `is_noise`

- 注释（第 62 行）：「末尾约 8% 用户交互数 < 3」。**实测：原始交互 < 3 的用户是 10/320（3.125%）**，不是 8%。按训练集统计则是 **20/320（6.25%）**——两个口径差一倍，报告里必须分开写。
- `is_noise`：第 87–88 行在**全部交互生成完之后**用 `rng.sample(rows, int(len(rows)*0.05))` 随机挑 264 条置 1。**它与生成时走了哪个采样分支（80% 偏好池 / 15% 好友池 / 5% 全量池）没有任何绑定**，所以 `is_noise=1` 不代表「真的误点」，只是随机标记。实测 264/5290 = 4.991%。
- 结论：`is_noise` 只能当「5% 随机噪声标记」使用，不能当误点 ground truth；冷启动比例应报 **10/320（生成期）** 与 **20/320（训练期）** 两个数。

### F02 · `scripts/gen_data.py:93-124` — groupB 与单列标签

- `plan = [("normal",400),("ad",190),("abuse",170),("privacy",140)]` → 实测分布完全吻合（400/190/170/140）。
- 第 118–121 行：以 `p=0.08` 抽中后，**把文本整体换成另一类模板，但 `label` 仍保留原类**，只把 `label_source` 置 `groupB`。所以 `groupB` 样本是「**文本内容与标签不符**」，而不是「第二个标注者给了不同标签」。
- 实测 `groupB` = 76 条（8.444%），`label × source` 交叉：normal 31 / ad 17 / abuse 17 / privacy 11。
- 结论：**D2 只有一个 `label` 列，不存在两列标注，无法直接算双人 κ**。要算一致性必须另做盲标（Day 2）。`groupB` 应理解为「标注噪声注入标记」，可作为噪声鲁棒性实验的天然对照组。

### F03 · `scripts/gen_data.py:147-148` — `is_weekend` 是晚间标志

- 代码：`"is_weekend": int(r["hour"] >= 18)`。**字段名说周末，实现是晚间**。
- 实测：`is_weekend=1` **1333** 条；按 `ts` 的 `weekday() >= 5` 计算真实周末 **1481** 条；差 **148** 条。逐行核验 `is_weekend == int(hour >= 18)` 全 5290 行成立。
- 实测：D4 与 D1 的 `user_id`/`item_id`/`hour`/`device` **逐行全等**（5290 行），所以 D4 是 D1 的纯派生表，不携带独立信息。
- 结论：D4 目前**没有任何算法消费**；若要使用，字段应重命名为 `is_evening`，周末需由 `ts` 现算。

### F04 · `ml/data.py:42-52` — 字符计数，不是词袋 + 二元特征

- 文档字符串：「词袋 + 二元特征, 返回 X, y, vocab」。实际：
  - 词表是**单字符集合** `{c for t in texts for c in t["text"]}`，实测 153 个字符；
  - 特征是**字符出现次数**，不是词、也不是二元组；
  - 返回值是 **4 个**：`X, y, vocab, labels`（docstring 只写了 3 个）。
- 实测：`build_text_matrix([{"text":"AA",...},{"text":"AB",...}])` → `X = [[2.0, 0.0], [1.0, 1.0]]`，重复字符 `A` 计 **2.0**。
- 结论：契约应写成「**字符级计数向量**，153 维，返回 `(X, y, vocab, labels)`」。任何「词袋/二元特征」的表述都是错的。

### F05 · `ml/supervised.py:21-42` — 权重用样本和、偏置用均值

- 代码：`w -= lr * (X.T @ err + l2 * w)`（**样本和**），`b -= lr * err.mean(axis=0)`（**均值**）。两者梯度口径不一致。
- 实测（`X=[[1],[2],[3],[4]]`，`y=[0,0,1,1]`，`lr=0.5`，`l2=0`，一轮）：`w` 步长 = `[-1.0, 1.0]`，而均值梯度步长应为 `[-0.25, 0.25]`，**比值恰为 4.0 = 样本数 n**。偏置步长为 0（该算例对称）。
- 结论：权重更新被放大了 `n` 倍，等价于把学习率乘上批大小；`lr` 的物理含义随 batch size 漂移。修正时权重与偏置必须统一为均值（或统一为和）。

### F06 · `ml/cluster.py:5-21,44-47` — 首轮全零即早退 + 同 k 重复拟合

- `labels = np.zeros(len(X), dtype=int)` 初始化；若首轮 `argmin` 结果恰好全 0，`np.array_equal(new, labels)` 成立 → **直接 break，质心从未更新**。
- 实测：`X=[[0],[3],[6]]`，`k=1`，`seed=42` → `labels=[0,0,0]`，质心 **0.0**，而真实均值是 **3.0**，inertia **45.0**（若正确应为 18.0）。`silhouette` 对单簇返回 **0.0**（第 28–29 行 `len(set(labels)) < 2`）。
- `choose_k`（第 46 行）对同一个 k 调用 **两次** `kmeans(X, k, seed)`：一次取 `[0]` 算轮廓、一次取 `[2]` 拿 inertia。同种子同输入结果一致，但**计算量翻倍**，且一旦 `kmeans` 引入任何非确定性，两者会不一致。
- 结论：`k=1` 时质心错误；`choose_k` 应复用单次拟合结果。

### F08 · `ml/llm_client.py:40-48,89-102` — 证据截断、无效 JSON 静默降级

- `extract_evidence`：对非 `normal` 一律 `return text[:12]`，**不查找触发词**。实测 12 字之后的触发词（如「微信」「手机号」在第 12 字后）会被完全截掉。`normal` 返回空串。
- `moderate()`：第 101 行**用 `extract_evidence` 覆盖**了模型返回的 `evidence`，所以模型给的证据片段被丢弃。
- 解析失败：第 99–100 行 `except` → 直接返回 `{"label":"normal","confidence":0.0,"evidence":""}`，**不重试**；非法标签、越界置信度**不校验**，原样透传。
- 实测（200 条样本，`LLM_BACKEND=mock`）：`Accuracy 0.825`、`Macro-F1 0.8091`、证据「非空且在原文中」**96/200**，**空证据 104 条**（全部来自判为 `normal` 的样本）。
- 结论：`96/200` 的真实含义是「**证据非空且是原文子串**」，空证据被算作不通过；它**不能**说明触发词被正确定位——因为证据恒等于原文前 12 字，只要非空就必然命中子串检查。修复后必须另报「证据覆盖率」「触发词命中率」「空证据状态」。

### 5.1 本轮新发现（未列入 F01–F10，需人工确认归口）

| 观察 | 证据〔实测〕 | 影响 |
| --- | --- | --- |
| 交互时间跨度是 **840 天**，不是 14 天 | `ts` 范围 `2026-03-01 00:00:00` – `2028-06-17 23:00:00`，约 839.9 天 | `gen_data.py:82` 写的是 `timedelta(hours=rng.randint(0, 60*24*14))`，`60*24*14 = 20160` **小时 = 840 天**；注释意图是「14 天」。周末/时段分析会失真 |
| `items.created_ts` 原始单位未注明 | 559–19542，同为 `randint(0, 60*24*14)` | 字段无单位说明，按秒解读会得到 1970 年 |
| `users.signup_day` 上界 119 | 生成写 `randint(1,120)`（含 1 不含 120） | 与注释「1–120」差 1 |

---

## 6. 三列对照：任务书 / 随包报告 / 本轮实测

> 本轮（1.2）重算了与数据快照、划分、样本 ID 直接相关的项，以及**聚类网格**（确定性、只依赖 D1 与种子 42）。有监督与推荐指标**未重跑** `ml/train.py --all`，凡标「未重跑」的一律引用 `reports/baseline-audit-run.json` 的独立复跑值并注明。

### 6.1 数据规模

| 项 | 任务书 | 随包报告 | 本轮实测 |
| --- | --- | --- | --- |
| D1 交互 | 5290 条，320 用户 × 60 内容 | 六份 CSV 与生成器输出逐字节一致 | **5290 / 320 / 60** ✓ |
| D1 `is_noise` | 含 5% 误点噪声标记 | — | **264 条 = 4.991%** ✓ |
| D2 文本 | 900 条，含 8% 第二标注组噪声 | — | **900 条，groupB 76 条 = 8.444%** ✓ |
| D3 社交 | 971 条带权无向边 | — | **971 条**（有向存储、训练时对称化）✓ |
| D4 情境 | 与 D1 对齐 | — | **5290 行，逐行四列全等 = True** ✓ |
| `is_weekend` | 「是否晚间」 | — | **1333 条**；真实周末 1481 条（F03） |

### 6.2 指标

| 指标 | 任务书 | 随包报告 | 本轮实测 / 说明 |
| --- | --- | --- | --- |
| 分类最佳 Macro-F1 | 0.9055（KNN k=3） | 0.8999（`logreg lr=0.2,l2=0.01` 与 `nb`；KNN k=3 = 0.8711） | **未重跑 `--all`**。仅核验划分：675/225、词表 153、标签顺序一致 ✓。基线审计独立复跑为 `nb 0.8999`、`knn k=3 0.8767` |
| K-Means 最佳 k / 轮廓 | 2 / 0.2712 | 2 / 0.1432 | **本轮实测 2 / 0.1432** ✓（完整网格 6 个 k 的 silhouette 与 inertia 全部逐值复现随包报告，见回执 §3.8） |
| ItemKNN 整体 P@10 | 0.2153 | 0.2153 | **未重跑**；本轮仅核验留出划分（4320/970） |
| MF 整体 P@10 | 0.1709 | 0.1659 | **未重跑** |
| SocialMF 整体 P@10 | 0.1528 | 0.1569 | **未重跑** |
| 冷启动用户数 | 20 | 20 | **20** ✓（`cold_start_users`，训练集 < 3） |
| 冷启动有测试正例 | 17 | 17 | **17** ✓ |
| 冷启动 ItemKNN P@10 | 0.045 | 0.045 | **未重跑** |
| 冷启动 SocialMF P@10 | 0.01 | 0.01 | **未重跑** |
| 审核 Accuracy | 0.825 | 0.825 | **0.825** ✓（本轮用 mock 重算 200 条） |
| 审核 Macro-F1 | 0.8091 | 0.8091 | **0.8091** ✓ |
| 证据可回溯 | 96/200 | 96/200 | **96/200** ✓；**空证据 104 条**（本轮补充，原报告未单列） |

### 6.3 与基线审计报告的差异

- 本轮实测与 `reports/baseline-audit-run.json` **没有数字冲突**：数据规模、`is_noise`、`groupB`、`is_weekend`、`675/225`、`4320/970`、`20/17`、审核三项全部一致。
- **本轮补充、基线审计报告未单列**的项：`is_weekend` 字段为 1 的 1333 条 vs 真实周末 1481 条的具体差值（148）；审核空证据 104 条；交互时间跨度 840 天；`items.created_ts` 单位为小时；`users.signup_day` 上界 119。
- 任务书与随包报告在**分类最优模型**（KNN k=3 0.9055 vs LR/NB 0.8999）和 **K-Means 轮廓系数**（0.2712 vs 0.1432）上不一致，属既有的三方差异，归 Day 2 受控对照，本轮不下结论。

---

## 7. 待办与冻结边界

| 项 | 状态 |
| --- | --- |
| `data/*.csv` | **冻结**。任何改动须重算 `snapshot_id`、`d1-holdout-index.json`、`d2-audit-sample-ids.json`，并通知 APP |
| 划分种子（20260101 / 7 / 42 / 42） | **冻结**。改进实验另建协议并保留本基线可比 |
| 冷启动分母 `20×10` | 保留为基线口径；新协议须显式标注分母 |
| D2 双人 κ | 未做，需另取盲标（Day 2） |
| D4 使用方式 | 未定；字段语义需先按 F03 澄清 |
| `docs/api.md` | APP 起草，本文不涉及 |

---

*本文所有数字均由 `reports/day-01/ml-1.2-receipt.md` 记录的命令实跑得出；未实跑的项已标注「未重跑」并注明引用来源。*
