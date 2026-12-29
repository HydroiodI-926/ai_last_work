# 大模型审核实验结果

- 实际后端：`spark`
- 实际模型：`spark-x2.6-4b`
- 接口地址：`https://maas-api.cn-huabei-1.xf-yun.com/v2`
- 样本数：200；退出状态：completed
- Accuracy：0.715
- Macro-F1：0.652096
- 证据原文子串：192/200
- 非normal证据strict覆盖：107/107
- 空证据：8/200
- status分布：`{"degraded": 30, "ok": 170}`
- attempts分布：`{"1": 162, "2": 6, "3": 32}`
- error分布：`{"None": 170, "invalid_evidence": 30}`
- evidence_span越界/不匹配：0
- chat调用次数：270；耗时：431.676s

Accuracy/Macro-F1、原文子串和strict触发覆盖是三类不同指标，不能合并。
degraded结果来自确定性离线规则，不计为真实模型成功响应。
