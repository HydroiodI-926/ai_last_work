# Day 3 · 3.4 审核复测（固定 200 条）

日期：2026-12-18 · 角色：Application Engineer · 状态：**执行完成，待独立验证**

## 文件

| 文件 | 内容 |
| --- | --- |
| `per_sample.json` | 200 条 × 两实现的逐条记录（含 text_id、gold_label、text、orig/day2 的 label/confidence/evidence、正确性、evidence 子串/空/分类、trigger_related 两种口径、day2 的 evidence_span/status/attempts/error） |
| `per_sample.csv` | 同一 200 条逐条记录的扁平表（复算入口） |
| `summary.json` | 机器可读汇总（口径说明、原版 vs Day 2、逐类、混淆矩阵、分母） |
| `summary.md` | 人类可读汇总表与复算说明 |
| `run-metadata.json` | 环境、命令、所有输入 sha256、sample ids sha256 校验 |
| `../scripts/eval_audit.py` | 复测脚本（相对 ai_last_work-B） |

## 复跑

cwd = `E:\pyproject\ai_last_work\ai_last_work-B`：

```powershell
$env:LLM_BACKEND='mock'
E:\pyproject\ai_last_work\.venv\Scripts\python.exe scripts\eval_audit.py --data data --sample ..\reports\day-01\d2-audit-sample-ids.json --out reports\llm\day-03
```

## 关键口径（详见 summary.json 的 metrics_definitions）

- 固定样本：读 `reports/day-01/d2-audit-sample-ids.json` 的 `text_ids`（200 个、按原顺序），并验证
  sha256=`7ac53242...1030` 与 `texts.csv[:200]` 的 text_id 顺序一致（不是重新切片）。
- 两个实现：原版 `campus_llm_app/ml/llm_client.py`（只读 importlib 载入）；Day 2 `ai_last_work-B/ml/llm_client.py`（backend=mock）。
- 「原文子串命中」= `evidence` 非空且 `evidence in text`；「触发相关」= 预测非 normal 的 96 条里，证据覆盖该标签触发依据。
  二者分开：分别报 strict 触发词正则（ad: 微信|代写|刷单|返利|代理；abuse: 脑子|笑死|滚|丢人|配；privacy: 身份证|手机号|住址|钥匙）
  与 `strict 或 EVIDENCE_PAT`（EVIDENCE_PAT 回退）两口径。
- 每个 rate 都带 numerator/denominator；分母 200 总样本 或 96 预测 nonnormal。
- 原版没有 `status/attempts/error/evidence_span` 字段 → 降级 N/A（不可判），不得写成 0。
