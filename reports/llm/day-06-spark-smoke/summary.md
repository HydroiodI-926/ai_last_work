# 大模型审核实验结果

- 实际后端：`spark`
- 实际模型：`spark-x2.6-4b`
- 接口地址：`https://maas-api.cn-huabei-1.xf-yun.com/v2`
- 样本数：5；退出状态：completed
- Accuracy：0.6
- Macro-F1：0.375
- 证据原文子串：5/5
- 非normal证据strict覆盖：3/3
- 空证据：0/5
- status分布：`{"ok": 5}`
- attempts分布：`{"1": 5}`
- error分布：`{"None": 5}`
- evidence_span越界/不匹配：0
- chat调用次数：5；耗时：17.831s

Accuracy/Macro-F1、原文子串和strict触发覆盖是三类不同指标，不能合并。
degraded结果来自确定性离线规则，不计为真实模型成功响应。
