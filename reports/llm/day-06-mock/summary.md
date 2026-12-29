# 大模型审核实验结果

- 实际后端：`mock`
- 实际模型：`mock-rules（离线规则，非大模型）`
- 接口地址：`（mock无网络地址）`
- 样本数：200；退出状态：completed
- Accuracy：0.825
- Macro-F1：0.809132
- 证据原文子串：96/200
- 非normal证据strict覆盖：96/96
- 空证据：104/200
- status分布：`{"ok": 200}`
- attempts分布：`{"1": 200}`
- error分布：`{"None": 200}`
- evidence_span越界/不匹配：0
- chat调用次数：200；耗时：0.015s

Accuracy/Macro-F1、原文子串和strict触发覆盖是三类不同指标，不能合并。
degraded结果来自确定性离线规则，不计为真实模型成功响应。
