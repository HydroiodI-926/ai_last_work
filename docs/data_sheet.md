# 数据说明书（Data Sheet）— D1–D4

| 属性 | 内容 |
| --- | --- |
| 任务 | Day 2 / 2.1（ML）——字段、噪声标记、D1/D4 对齐、实际分布 |
| 状态 | 基线快照只读；**2.1 的「双人标注一致率 / Cohen's κ」部分 = 阻塞**（无两份独立盲标，见 §7） |
| 数据快照 | `snapshot_id = b30d662739767d54ac9ee397b3cb4128875516d361695f4a68c1570757fcc86b`（与 Day 1 一致，六份 CSV 未改） |
| 冻结契约 | `docs/schema.md`（字段字典 / 对齐键 / 划分 / 种子）；本文件只补**实测分布与 2.1 的核验** |
| 原始数据 | `data/{users,items,social,interactions,texts,context}.csv` —— **一字未改**（sha256 见 §1） |
| 实测数据 | `reports/label_agreement/data_quality_profile.json`（本文件所有数字的机器可读版） |
| 运行时 | Python 3.9.9 / NumPy 2.0.2（`E:\pyproject\ai_last_work\.venv\Scripts\python.exe`） |

> 口径：本文数字均为 2026-12-17 在 `ai_last_work-A` 对 `data/*.csv` **实跑**得到，可按 §8 命令复算。
> 「原版」= 教师基线（未修改）的实际数据，不是设计文档声称的值。

---

## 1. 快照与文件

| 文件 | 数据行数 | 字节数 | 列数 | sha256 |
| --- | ---: | ---: | ---: | --- |
| `users.csv` | 320 | 11202 | 6 | `993e92ec47922f6ab0e39e4cb3769000499f8d641f027276cb15776b470d5341` |
| `items.csv` | 60 | 2466 | 5 | `63cf5fabc55de74fe306e033009056f263b8550a2b540b8ad31dad13d4740bc0` |
| `social.csv` | 971 | 18366 | 3 | `86d9cfbc2f4819fc5532a7779cef3a5369246e7dde2675358f1fdd34da958392` |
| `interactions.csv` | 5290 | 279584 | 8 | `86c6c97d1f36d96a02ba6bc39996f5c75fae86b569fe4a3b950b5ecccc2da360` |
| `texts.csv` | 900 | 60110 | 4 | `850f763e6ab38ba1f661aec85151ae0f9a98d7b53953feb1e50211d5163d1815` |
| `context.csv` | 5290 | 120032 | 5 | `67708ff7f4120ab428987fe3d02fad854794716631f2e0b43dbcf677c5cf4196` |

- 快照 ID 复算：对 `{filename: sha256}` 做 `json.dumps(sort_keys=True, separators=(',',':'))` 后 UTF-8 sha256 → 上面这个值。
- 六份文件 **UTF-8、无 BOM、CRLF 行尾**（CRLF 行数 = 数据行数 + 1；用 `\n` 重写会改 `snapshot_id`）。
- **缺失单元格 0**（六表全部）；**重复主键 0**：`user_id` 0、`item_id` 0、`text_id` 0、`(user_id,item_id)` 0（唯一对 5290）。
- 引用完整性：`interactions`→`users` 越界 0、`interactions`→`items` 越界 0、`social` 端点→`users` 越界 0、`items.owner_id`→`users` 全部存在。

---

## 2. 字段与类型（压缩版；完整字典见 `docs/schema.md` §1）

| 表 | 字段（顺序） | 类型 |
| --- | --- | --- |
| D1 `interactions.csv` | `user_id, item_id, ts, hour, device, action, dwell_sec, is_noise` | str, str, str `%Y-%m-%d %H:%M:%S`, int 0–23, str, str, int, int 0/1 |
| D2 `texts.csv` | `text_id, text, label, label_source` | str, str, str, str |
| D3 `social.csv` | `src, dst, weight` | str, str, float |
| D4 `context.csv` | `user_id, item_id, hour, device, is_weekend` | str, str, int, str, int 0/1 |
| `users.csv` | `user_id, age, dept, device, group_id, signup_day` | str, int, str, str, int, int |
| `items.csv` | `item_id, title, category, owner_id, created_ts` | str, str, str, str, int |

- 主键：`users.user_id`、`items.item_id`、`texts.text_id`、`interactions.(user_id,item_id)`、`context.(user_id,item_id)`、`social.(src,dst)`。
- **D2 只有 4 列**：`text_id,text,label,label_source`。**没有** `label_A`/`label_B` 这种两列标注——
  每个 `text_id` 只有**一个** `label`；`label_source ∈ {groupA, groupB}` 是「哪一组给的」标记。
  因此**不能**直接算双人 κ（见 §4.2、§7）。
- `interactions.device` 与 `users.device` 逐用户恒等（`True`）；`interactions.hour == ts.hour` 全部成立（`True`）。
- 每用户对同一内容仅 1 条（生成期 `seen` 去重），故 `R` = 0/1 矩阵（`build_matrix` 不读 `action`/`dwell_sec`）。

---

## 3. D1 ↔ D4 对齐核验〔实测〕

| 核验项 | 结果 |
| --- | --- |
| 行数相等（5290 = 5290） | `True` |
| 逐行 `user_id` ==、`item_id` ==、`hour` ==、`device` == 四列全等 | `True`（5290/5290） |
| 对齐键 | `(user_id, item_id)`，**且逐行同序**（按行下标 zip 即可；不需 merge） |
| `is_weekend == int(hour >= 18)` 全 5290 行 | `True` |

**结论**：D4 是 D1 的纯派生表（`context` 无独立信息）；`ml/` 与 `app/main.py` 无任何算法消费 D4（源码检索：只有 `ml/data.py:21` 读入）。

---

## 4. 噪声标记（本案）

### 4.1 `is_noise`（误点噪声）

| 项 | 实测 |
| --- | --- |
| 条数 | **264**=1 / 5026=0，占 **4.991%** |
| 生成方式 | 交互**全部生成完之后** `rng.sample(rows, int(len(rows)*0.05))` 随机挑 264 条置 1（`scripts/gen_data.py:87-88`，`int(5290*0.05)=264`） |
| 与采样分支的关系 | **无绑定**：第 71–76 行的 80% 偏好池 / 15% 好友池 / 5% 全量池三支随机，与 `is_noise` 无关（`is_noise` 是事后随机标记） |
| 分布抽查 | `click` 200/3987=5.02%、`collect` 64/1303=4.91%；`android` 78、`ios` 89、`web` 97；覆盖 **148** 个用户、**60** 个内容 |
| dwell 均值 | noise=1 159.95 vs noise=0 153.02（几乎无差 → 不是「误点=低停留」） |

**用法结论**：`is_noise` **只能**当「5% 随机噪声标记」，**不是误点 ground truth**（它不记录哪条是误点来源）。
**不要**把它当作可解释的负样。`is_noise=1` 的条目过滤与否必须作为实验变量单独报告。

### 4.2 `label_source=groupB`（标注噪声）

| 项 | 实测 |
| --- | --- |
| `groupA` / `groupB` | **824 / 76**（groupB 占 **8.444%**） |
| `label × label_source` | normal 31、ad 17、abuse 17、privacy 11（groupB） |
| 机制 | `gen_texts`: 以 p=0.08 抽中 → **把文本整体换成另一类模板，但 `label` 保留原类**，`label_source=groupB`（`gen_data.py:118-121`） |

**结论**：groupB 是「文本内容与标签**不符**」的**噪声注入**，**不是**第二位标注者的不同判断——
`texts.csv` 里只有一个 `label` 列（`text_id` 只出现一次），**无法直接算双人 κ**。
若要算「标注一致性」，必须另取**两份独立盲标**（见 §7，当前阻塞）。

### 4.3 其他与「字段名 / 声称」不符的实测

| 项 | 自称 | 实测 | 位置 |
| --- | --- | --- | --- |
| `is_weekend` | 是否周末 | 实为 `hour >= 18`（**晚间**）：`is_weekend=1` **1333** 条；按 `ts` 的星期六日 **1481** 条；差 **148** | `gen_data.py:147-148` |
| 时间跨度 | 「14 天」 | `ts` 从 2026-03-01 00:00:00 到 2028-06-17 23:00:00（**839.958 天**；`60*24*14` 小时=840 天） | `gen_data.py:82` |
| `items.created_ts` | 无单位 | 小时为单位：559–19542 | `gen_data.py:41` |
| `users.signup_day` | 1–120 | 实测上界 119（`randint(1,120)` 不含 120） | `gen_data.py:33` |
| 冷启动 8% | 「末尾约 8% 用户交互数 < 3」 | 原始 **10/320（3.125%）**；训练集 **20/320（6.25%）** | `gen_data.py:62` |

> 修正版另存（不只读原文件）：`data_variants/context_evening.csv`，
> 列 = `user_id,item_id,hour,device,is_evening,is_weekend_true,weekday`，
> 5290 行，`is_evening` 1333 条 = 原 `is_weekend`；`is_weekend_true` 1481 条；
> sha256 `68b898f721368884cbc3fdb04d41bb886c324245eb35b4981f0326d0e712c2c0`；
> 原 `data/context.csv` sha256 未变。详见 `data_variants/README.md`。

---

## 5. 实际分布〔实测〕

### 5.1 users（320）

| 字段 | 分布 |
| --- | --- |
| `age` | min 17, max 26, mean 21.375, median 21 |
| `dept` | 计算机学院 96 / 艺术学院 83 / 经管学院 74 / 外国语学院 67 |
| `device` | web 126 / ios 97 / android 97 |
| `group_id` | 0/1/2/3 各 80 |
| `signup_day` | min 1, max 119, mean 61.9719, median 61 |

### 5.2 items（60）

| 字段 | 分布 |
| --- | --- |
| `category` | 课程资料 / 社团活动 / 二手交易 / 失物招领 / 讲座信息 = 各 12 |
| `owner_id` | 53 个不同 owner；出现 1 次的 46 人、2 次的 7 人 |
| `created_ts` | 559–19542，mean 10724.4，median 11376 |

### 5.3 interactions（5290）

| 字段 | 分布 |
| --- | --- |
| `action` | click 3987 (75.4%) / collect 1303 (24.6%) |
| `device` | web 2046 / ios 1799 / android 1445 |
| `hour` | 0–23，mean 11.55，median 12 |
| `dwell_sec` | min 5, max 300, mean 153.37, median 154 |
| per-user 交互数 | min 1, max 60, mean 16.58, median 11；分位 [1, 6, 11, 23, 60] |
| per-item 交互数 | min 61, max 121, mean 88.17, median 95；分位 [61, 72, 95, 101, 121] |
| 有交互用户 / 内容 | 319 用户（`u0320` = 0 条） / 60 内容（全） |
| `users_lt3_raw` / `users_lt2_raw` | 10 / 3（含 0 交互的 `u0320` 后） |
| `ts` 范围 | 2026-03-01 00:00:00 – 2028-06-17 23:00:00（839.958 天） |

### 5.4 social（971）

| 字段 | 分布 |
| --- | --- |
| `weight` | 0.3–0.999，mean 0.6459，median 0.642 |
| 度（按无向计） | 320 节点全覆盖；min 1, max 15, mean 6.07, median 6；分位 [1,4,6,7,15] |
| 结构 | 自环 0；重复有向对 0；反向对 0（**每对只写一个方向**；训练期 `W[a,b]=W[b,a]` 对称化） |

### 5.5 texts（900）

| 字段 | 分布 |
| --- | --- |
| `label` | normal 400 / ad 190 / abuse 170 / privacy 140 |
| `label_source` | groupA 824 / groupB 76（8.444%） |
| `text` 长度 | 10–32 字符，mean 15.73，median 14 |
| `text_id` | `t0001`–`t0900`，900 个唯一；**文件顺序≠ID 顺序**（生成后 shuffle） |

### 5.6 context（5290）

`is_weekend=1` 1333；按 ts 真实周末 1481（weekday: Mon 723, Tue 791, Wed 791, Thu 747, Fri 757, Sat 771, Sun 710）。
`is_weekend == (hour>=18)` 全 5290 行成立；`hour>=18` 也是 1333。

### 5.7 与 Day 1 / schema.md 的关系

上面所有数字与 `docs/schema.md` §0.2 和 Day 1 `reports/day-01/data-snapshot.json` 一致（同一快照、同一批实测）。
本轮新增补充：`is_noise` 的按 action/device 拆分、dwell 均值对比、degree 分位、per-item 分位等（`data_quality_profile.json`）。

---

## 6. 数据变体（另存，不改原）

`data_variants/context_evening.csv` —— F03 的「晚间字段修正版」：

- 列 `user_id,item_id,hour,device,is_evening,is_weekend_true,weekday`
- `is_evening = int(hour>=18)`（原 `is_weekend` 的真身），`is_weekend_true = int(datetime(ts).weekday()>=5)`
- 5290 行，与原 `context.csv` 逐行同序同 4 列；`is_evening` 1333 条、`is_weekend_true` 1481 条
- sha256 `68b898f721368884cbc3fdb04d41bb886c324245eb35b4981f0326d0e712c2c0`（141216 字节）
- 原 `data/context.csv` **未改**，sha256 仍 `67708ff7...4196`
- 详 `data_variants/README.md`。**这是参考资料，不是冻结快照的一部分**；引用须注明「另存变体」。

---

## 7. 2.1 的「双人标注一致率 / Cohen's κ」= **阻塞登记**（不编数字）

- **全工作区没有两份独立人工标注**（文件名/内容双检索，只有 `.venv` 第三方库和本轮新建模板；详见
  `reports/label_agreement/blocked.md` / `blocked.json`）。
- 按 `tasks/day-02.md` Acceptance：**欠缺标注则登记阻塞**。本文件**不写任何 κ / 一致率数字**。
- 已备好：`scripts/label_agreement.py`（`template` / `pair` / `status` 三个子命令）与两张**空白**模板
  `reports/label_agreement/blind_template_A.csv`、`_B.csv`（仅 `text_id,label` 两列，`label` 全空，200 行，
  顺序 = `reports/day-01/d2-audit-sample-ids.json` 的 `text_ids`：首 `t0773`、尾 `t0821`）。
- 收齐两份后一条命令出结果（统计口径：多分类非加权 κ，`po=(1/n)Σ1[a_i=b_i]`，`pe=Σ_c P_A(c)P_B(c)`，
  `κ=(po−pe)/(1−pe)`）：
  `python scripts/label_agreement.py pair --a reports/label_agreement/annotator_A.csv --b reports/label_agreement/annotator_B.csv --out reports/label_agreement`
- `python scripts/label_agreement.py status --out reports/label_agreement` 现在打印 `blocked`，退出码 2。

---

## 8. 复算命令（可在 `ai_last_work-A` 下直接跑）

```powershell
# 1) 快照指纹 + snapshot_id
@'
import hashlib, json
names = ["users","items","social","interactions","texts","context"]
d = {n+".csv": hashlib.sha256(open("data/"+n+".csv","rb").read()).hexdigest() for n in names}
print(hashlib.sha256(json.dumps(d, sort_keys=True, separators=(",",":")).encode("utf-8")).hexdigest())
'@ | python -

# 2) 分布 / 对齐 / 噪声：全部数字在 reports/label_agreement/data_quality_profile.json，
#    由本轮 python 实跑写入（同样的 count 逻辑）

# 3) 空白模板 / 状态
python scripts/label_agreement.py status --out reports/label_agreement   # -> blocked, exit 2
python scripts/label_agreement.py template --ids ../reports/day-01/d2-audit-sample-ids.json --out reports/label_agreement
```

---

## 9. 未解决 / 待确认

| 项 | 状态 |
| --- | --- |
| 两份独立盲标 + Cohen's κ | **阻塞**（无人标文件）；模板与脚本已就绪 |
| 是否把 `context_evening.csv` 作为正式特征 | 未定；只另存，未改冻结的 `data/*.csv` 与 `docs/schema.md` |
| 这些「字段名与实现不符」的观察是否升级成 F 编号 | 见 `docs/baseline-audit.md` 补充观察表；待人工确认归口 |
