# Day 2 / 2.1 — 双人标注一致性：**阻塞登记**

| 项 | 内容 |
| --- | --- |
| 任务 | 2.1｜按 `text_id` 配对两份人工标注，计算一致率和 Cohen's κ |
| 状态 | **阻塞**：全工作区没有「两份独立人工标注」文件 |
| 日期 | 2026-12-17 |
| 依据 | `tasks/day-02.md` Acceptance：「同 ID 的两份标注经配对后才报告 κ。欠缺标注则登记阻塞。」 |
| 处置 | 不伪造标注、不编造 κ 数字；已备好空白模板与现成脚本，标注一到即可算 |

## 1. 检索范围与结果

| 检索 | 范围 | 命中 |
| --- | --- | --- |
| 文件名 glob `**/*label*` | 整个 `E:\pyproject\ai_last_work` | 仅 `.venv` 的 `webencodings/labels.py` 等第三方库；工作区数据/报告/文档 0 条 |
| 文件名 glob `**/*annot*` | 同上 | 仅 `.venv` 的 `pydantic/annotated_*.py` 等第三方库；0 条标注 |
| 文件名 glob `**/*标注*` | 同上 | 0 |
| 文件名 regex `label\|annot\|标注\|kappa\|blind\|盲标`（排除 `.venv`/`uv-cache`/`.git`） | 同上 | 只有本轮新建的 `scripts/label_agreement.py`、`reports/label_agreement/blind_template_A/B.csv`（共 3 个，**均为本轮新建**） |
| 内容 grep `annotator\|标注者\|标注人\|label_agreement\|Cohen\|kappa\|κ` | 同上（md/json/csv/txt/py） | 只有任务书/分工文档/`docs/schema.md` 的文字描述 + 本轮新建脚本；**无任何标注数据** |

结论：**工作区没有任何两份独立人工标注文件**（与主 Agent `reports/day-02/task-assignment.md` 的检索一致）。
`data/texts.csv` 只有一列 `label`（+ `label_source`），**不是**两份独立标注，不能拿来算 κ（见 `docs/schema.md` F02）。

## 2. 缺什么（解阻所需）

1. **两位标注者各自独立**对同一批 `text_id` 的 blind 标注，每份文件两列：`text_id,label`；
   - 建议 200 条：`reports/day-01/d2-audit-sample-ids.json` 的 `text_ids`（`d["texts"][:200]`，冻结样本）；
   - 两份文件必须覆盖**同** `text_id` 集合；`label ∈ {normal, ad, abuse, privacy}`。
2. 文件放到 `reports/label_agreement/annotator_A.csv` 与 `reports/label_agreement/annotator_B.csv`
   （或任意路径，传给 `--a` / `--b` 即可）。
3. 两位标注者需**互不看对方标签**；不得用 `data/texts.csv` 的 `label` 当其中一份。

## 3. 已备好的空白盲标模板（只含 text_id，不含任何标签）

- `reports/label_agreement/blind_template_A.csv`
- `reports/label_agreement/blind_template_B.csv`

两文件各 200 行：表头 `text_id,label`，`label` 列为**空**；`text_id` 顺序与
`reports/day-01/d2-audit-sample-ids.json` 的 `text_ids` 完全一致（首 `t0773`，尾 `t0821`）。
**模板里不含任何标签**（没有可抄的答案），只供 A/B 填。

生成命令（可复算，退出码 0）：

```powershell
python scripts/label_agreement.py template --ids ../reports/day-01/d2-audit-sample-ids.json --out reports/label_agreement
# -> wrote reports/label_agreement\blind_template_A.csv, ..._B.csv (200 text_id rows each, label column empty)
```

## 4. 拿到两份标注后怎么算（脚本已就绪，一条命令）

```powershell
python scripts/label_agreement.py pair --a reports/label_agreement/annotator_A.csv `
    --b reports/label_agreement/annotator_B.csv --out reports/label_agreement
```

输出：`reports/label_agreement/label_agreement.json` 与 `.md`，含
`n_paired`、`agreement_count`、`agreement_rate`、`expected_agreement_pe`、`cohen_kappa`、混淆矩阵、
`n_only_a`/`n_only_b`（只按 `text_id` 交集统计）。

统计口径（多分类、非加权 Cohen's κ）：

```text
po = (1/n) * Σ_i 1[a_i == b_i]          # agreement_rate
pe = Σ_c P_A(c) * P_B(c)                # 随机一致期望
κ  = (po - pe) / (1 - pe)               # pe == 1 时 undefined
```

`python scripts/label_agreement.py status --out reports/label_agreement` 现在打印
`{"status": "blocked", ...}` 并退出 **2**（缺文件）；补齐两份标注后应为 `ready`、退出 0。

## 5. 没有做的事（如实声明）

- **没有**任何一致率 / κ 数值写入（没有标注 → 无统计；不编造）。
- **没有**把 `data/texts.csv` 的 `label` 假装成第二份标注。
- 2.1 的其余部分（字段、噪声标记、D1/D4 对齐、实际分布）**不受阻**，见 `docs/data_sheet.md`。
