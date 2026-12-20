# Day 5 · 4.4 P95 数据轮次更正说明（round4 → round5）

日期：2026-12-20 · 编制：主 Agent · 状态：**已生效，凡引用 P95 的地方一律以 round5 为准**

## 1. 为什么改

Day 4 归档的 4.4 P95 用的是 **round4** 采样。Day 5 代码层级自查发现 **N05**（排序键未按 `round(score,4)` 取值，与 `docs/api.md:181` 字面不符，影响 `u0175`/`u0192`/`u0300` 三个用户），修复后必须重新采样验证，于是产生 **round5**。

## 2. 两轮的关系（关键结论）

| 项 | round4 | round5 | 说明 |
| --- | --- | --- | --- |
| 采样时间 | 12-19 23:22–23:23 | 12-20 17:58–17:59 | |
| 服务代码 | `6fa88c5e…`（N05 前） | `f00ee836…`（N05 后） | |
| 240 个 `response_sha256` | — | **与 round4 相同 240 / 不同 0** | 主 Agent 与 APP 各自独立核实 |
| same-semantic | 240/240 | **240/240（2160/2160）** | |
| 文件级 sha | 18 个 | **18/18 全变** | 计时字段不同，payload 字节相同 |
| 18×240 行 / error | 4320 / 0 | **4320 / 0** | |

**结论**：N05 只重排了 3 个并列项，而这 3 个用户（`u0175`/`u0192`/`u0300`）**都不在 40 个 measure 用户里**（measure = `sorted(user_id)[::8]`），所以计时请求的 payload 一个字节未变；文件 sha 变化仅来自计时字段。

## 3. P95 数字（**以 round5 为准**）

| 并发 | G1 client P95 | G2 client P95 | speedup | G1 server P95 | G2 server P95 |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | **26.275** | **27.017** | **−2.8%** | 1.573 | 1.522 |
| 4 | **32.469** | **31.166** | **+4.0%** | 11.244 | 1.827 |
| 8 | **42.721** | **39.059** | **+8.6%** | 12.741 | 1.937 |

- p50（client）：G1 4.085 / 13.337 / 24.847 → G2 4.524 / 10.680 / 23.015 ms
- **c1 是负的（−2.8%）**，如实列出，不只报 c4/c8 的有利值
- 复算入口：`reports/perf/p95.{md,json}`（APP 从 round5 raw 实算）、`ai_last_work-A/reports/perf/raw/**`

### 3.1 作废的 round4 数字（**不得再引用**）

| 并发 | G1 client P95 | G2 client P95 | speedup |
| ---: | ---: | ---: | ---: |
| 1 | ~~29.948~~ | ~~29.782~~ | ~~+0.6%~~ |
| 4 | ~~34.728~~ | ~~29.145~~ | ~~+16.1%~~ |
| 8 | ~~63.370~~ | ~~45.328~~ | ~~+28.5%~~ |

**为什么不能混用**：round4 与 round5 的 payload 完全相同，但**计时环境不同**（round4 当晚有其它进程负载，round5 较低）。**只能在同一轮内做 G1 vs G2 比较**，绝不能把 round4 的 G1 和 round5 的 G2 相减。

## 4. 已更新的文件

| 文件 | 更新内容 |
| --- | --- |
| `ai_last_work-B/reports/perf/p95.{md,json}` | 全部换成 round5 数字；`source_raw` 标注 round5 时间窗口；round4 列作废 |
| `ai_last_work-B/docs/defect_ledger.md` | N05 状态「已修复·待独立验证」；N01–N06 全在案 |
| `ai_last_work-B/docs/evidence_index.md` | E10/E11 换 round5 数字与新 raw sha |
| `reports/day-04/README.md` | §1 的 4.4 行、§3.1 轮次表、§6.4 观察、§7 交给 Day 5 —— 全部改为 round5 |
| `reports/day-04/verification-report.md` | 顶部加更正声明；§5 数字改为 round5（保留 round4 作废说明） |
| `reports/day-05/handover-requirements.md` | §2.2 §8 的 P95 表改为 round5 |
| `reports/day-05/handover-writing-guide.md` | §A §8、§B 旁白、§D 的 P95 数字改为 round5 |
| `reports/day-05/README.md` | 汇总表改为 round5 |
| `reports/day-05/replay-commands.md` | E10 复算的期望数字改为 round5 |

## 5. 引用规则（给报告/PPT/视频）

1. 报告 §8（性能）**只写 round5 数字**，并注明「round5 与 round4 payload 完全一致（240/240），差异仅计时噪声」。
2. 视频旁白（镜头 8）说「8 并发端到端 P95 从 **42.72** 毫秒降到 **39.06** 毫秒」——用 round5。
3. 不要在 PPT/报告里出现两套 P95 数字；若必须提历史，写「round1–4 已作废（原因见缺陷台账 N02/N03/N04/N05）」。
4. c1 的 −2.8% **必须如实写**，并解释「单并发下每个请求都要完整计算，缓存只省重复请求；c4/c8 才体现收益」。

## 6. 复跑命令（验证本文数字）

```powershell
cd E:\pyproject\ai_last_work\ai_last_work-B
E:\pyproject\ai_last_work\.venv\Scripts\python.exe reports\day-04\app\recompute_p95.py
# 期望：与 reports/perf/p95.json 逐项一致（overall 0 mismatch）
# 原始：ai_last_work-A/reports/perf/raw/**（round5，18×240=4320 行）
```
