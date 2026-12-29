# Spark X2.6真实大模型审核实验

## 1. 协议与可追溯性

- 实际后端：`spark`；模型：`spark-x2.6-4b`。
- 地址：`https://maas-api.cn-huabei-1.xf-yun.com/v2`。
- 配置：`LLM_THINKING=0`，单次请求超时120秒，`temperature=0.2`，`max_tokens=512`。
- 样本：`data/texts.csv` 前200条，保持原顺序；不重新抽样。
- 全量运行：2026-12-29 11:45:22—11:52:34（UTC+8），退出码0，耗时431.676秒，270次 `chat` 调用。
- 密钥仅从环境变量读取，未写入命令、代码、日志或结果文件。
- 原始结果：`reports/llm/day-06-spark/`；分层派生分析：`analysis.json`、`analysis.md`。
- mock基线：`reports/llm/day-06-mock/`；5条真实通路：`reports/llm/day-06-spark-smoke/`。

复现命令（需先在进程环境中配置密钥与 `LLM_THINKING=0`）：

```powershell
python scripts/run_llm_experiment.py --backend spark --out reports/llm/day-06-spark
python scripts/analyze_llm_experiment.py reports/llm/day-06-spark
```

输出目录采用防覆盖策略；新实验应使用新目录。`system_all` 包含确定性规则降级，`real_ok_only` 只包含真实模型通过全部契约校验的响应。

## 2. 核心结果

| 指标 | mock | Spark系统输出（含降级） | Spark真实成功子集 |
|---|---:|---:|---:|
| n | 200 | 200 | 170 |
| Accuracy | 0.825000 | 0.715000 | 0.717647 |
| Macro-F1 | 0.809132 | 0.652096 | 0.523189 |
| 证据为原文子串 | 96/200 | 192/200 | 170/170 |
| 非normal证据strict覆盖 | 96/96 | 107/107 | 85/85 |
| 空证据 | 104 | 8 | 0 |
| status | ok=200 | ok=170；degraded=30 | ok=170 |
| attempts | 1=200 | 1=162；2=6；3=32 | 1=162；2=6；3=2 |
| error | None=200 | None=170；invalid_evidence=30 | None=170 |
| evidence_span越界/不匹配 | 0 | 0 | 0 |

30条降级全部是三次校验后的 `invalid_evidence`，没有传输失败。真实成功子集的 `ad` 类TP=0、召回=0；30条降级中20条金标 `ad` 经规则回退判对。因此，系统总体Macro-F1高于真实成功子集，不能把规则回退的贡献写成真实模型效果。

## 3. groupA/groupB分层

| 分组 | 口径 | n | Accuracy | Macro-F1 | 原文证据 | strict覆盖 |
|---|---|---:|---:|---:|---:|---:|
| groupA | 系统输出（含降级） | 184 | 0.777174 | 0.705407 | 176/184 | 93/93 |
| groupA | 真实成功子集 | 156 | 0.782051 | 0.562698 | 156/156 | 73/73 |
| groupB | 系统输出（含降级） | 16 | 0.000000 | 0.000000 | 16/16 | 14/14 |
| groupB | 真实成功子集 | 14 | 0.000000 | 0.000000 | 14/14 | 12/12 |

groupB只有16条，且历史审查已指出文本与金标可能不同源，不能用其推断模型的普遍能力。总体结果应与groupA、groupB和降级分布一起阅读。

## 4. 结论与限制

1. 当前代码已真实接入Spark并完成5条通路与200条审核实验；不再把“真实外部LLM未接入”列为当前状态。
2. 严格证据契约实际触发了重试与降级，说明改造不是只在mock上通过；不能为了让指标好看而放宽 `_validate_candidate`。
3. 真实成功响应的原文证据和strict覆盖均通过校验，但标签效果受广告类漏判影响明显，需要后续优化提示词并保留原始失败响应做进一步分析。
4. 本轮只测试一个真实后端、一个模型和一次200条运行，未测量跨次方差、其他模型、API费用或真实后端下的推荐P95。
5. 现有页面截图和性能数字仍是mock口径；Spark审核结果不得与这些P95数字混写。
6. 新增Spark配置离线测试4项，完整测试套件121条通过；四阶段复跑回执为 `runs/20261229_113940_f14aeacb/summary.json`。
