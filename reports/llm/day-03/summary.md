# Day 3 · 3.4 审核复测汇总（固定 200 条）

日期：2026-12-18 · 样本：`reports/day-01/d2-audit-sample-ids.json` 的 200 个 text_id（顺序照抄，不重新切片）

## 输入与样本校验

- n=200，unique=200；ids_sha256 计算 `7ac53242ec97b47eb5aba3ddca9943b39d3a426448dfff8874c172c0a0761030` == 文件 `7ac53242ec97b47eb5aba3ddca9943b39d3a426448dfff8874c172c0a0761030` → True
- `texts.csv[:200]` 的 text_id 顺序 == sample list：True
- 金标分布：{"normal": 93, "ad": 44, "abuse": 37, "privacy": 26}

## 总览（原版 vs Day 2 审核实现）

| 指标 | 原版 | Day 2 | 分母 |
| --- | ---: | ---: | --- |
| 预测标签分布 | {'normal': 104, 'ad': 35, 'abuse': 42, 'privacy': 19} | {'normal': 104, 'ad': 35, 'abuse': 42, 'privacy': 19} | 200 |
| Accuracy | 0.825 | 0.825 | 200（correct 165） |
| Macro-F1 | 0.8091 | 0.8091 | 4 类（gold all present） |
| 证据原文匹配（非空且是原文子串） | 96/200 | 96/200 | 200 |
| 非 normal 证据覆盖触发词（strict） | 64/96 | 96/96 | 预测非 normal 96 |
| 非 normal 证据覆盖触发词（strict 或 EVIDENCE_PAT 回退） | 77/96 | 96/96 | 预测非 normal 96 |
| 空证据 | 104/200 | 104/200 | 200 |
| 无效证据（not_substring + span_mismatch + 非normal空） | 0/200 | 0/200 | 200 |
| status=degraded | 无 status 字段（NA，不可判） | 0/200 | 200 |

关键差异：原版 `text[:12]` 的 **evidence 原文子串恒真**（96/200，与 Day 2 相同），但 **触发词覆盖只有 64/96（strict）/ 77/96（union）**；Day 2 实现为 96/96（strict）。原文子串命中与触发证据相关性是两行，不得合成一个数。

## 逐类/混淆

两类实现的预测完全相同（same_predictions=True）。

| class | support | tp | fp | fn | precision | recall | f1 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| normal | 93 | 86 | 18 | 7 | 0.8269 | 0.9247 | 0.8731 |
| ad | 44 | 32 | 3 | 12 | 0.9143 | 0.7273 | 0.8101 |
| abuse | 37 | 28 | 14 | 9 | 0.6667 | 0.7568 | 0.7089 |
| privacy | 26 | 19 | 0 | 7 | 1.0000 | 0.7308 | 0.8444 |

混淆矩阵（行=gold，列=pred，label_order=['normal', 'ad', 'abuse', 'privacy']）：

```
normal: [86, 2, 5, 0]
ad: [9, 32, 3, 0]
abuse: [9, 0, 28, 0]
privacy: [0, 1, 6, 19]
```

## 证据空/无效分类（逐样本列 *_evidence_class 汇总）

| evidence_class | 原版 | Day 2 |
| --- | ---: | ---: |
| empty_pred_normal | 104 | 104 |
| valid_substring | 96 | 96 |

## Day2 的 status/attempts/error（原版没有这些字段）

- Day2 status: {'ok': 200}；attempts: {'1': 200}；error: {'None': 200}
- 原版：`status_field_present=false`，status/attempts/error/evidence_span 均无 → 降级不可判，记 NA，不能写成 0。

## 复算（从 per_sample 逐列）

- `accuracy` = sum(orig_correct)/200 或 sum(day2_correct)/200；`macro_f1` 用 gold_label 与各自 label 的 4x4 混淆矩阵按 `ml/train.py:36-44` 算每类 f1 平均。
- `evidence_is_substring` = sum(booleans *_evidence_is_substring)/200；`evidence_class_counts` 对 *_evidence_class 计数。
- `trigger_related_strict` = 对 pred label != normal 的 96 条，evidence 匹配该 label 的 `TRIGGER_REGEX[label]` 的条数 /96。
- `trigger_related_with_evidence_pat` = strict 或 EVIDENCE_PAT.search(evidence) 的条数 /96。
- 所有中间布尔列都在 `per_sample.csv` / `per_sample.json` 中。

原始数字文件：`summary.json`（机器可读）；逐样本：`per_sample.csv`（方便复算）、`per_sample.json`（带 text/span）。
