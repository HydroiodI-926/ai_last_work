# Day 3 · 3.5 推荐性能测量输入包（索引）

日期：2026-12-18 · 任务：3.5 · 状态：**协议与输入已交；本轮未跑计时，无性能数字**

主文档：[protocol.md](protocol.md)。本目录是 Day 4 `scripts/bench_recommend.py` 的输入与形状交接；所有计时数值要 Day 4 用协议复跑后才存在。

| 文件 | 说明 |
| --- | --- |
| `protocol.md` | 3.5 协议全文：冻结语义、三个比较组、固定请求集、并发/预热/样本数、阶段计时字段、后端/理由生成、bench CLI 建议 |
| `requests.json` | 固定请求集：40 measure 用户 ×（block0 冷 + block1-5 重复）= 240 条/档，k=10；20 条 warmup（丢弃）；concurrency 1/4/8 |
| `single_response_sample.json` | 单条响应样例（提案形状，按 `docs/api.md` §3.3–3.6；数值由 ItemKNN 实际矩阵算，非计时数字） |
| `batch_response_sample.json` | 批量响应样例（提案的 Day 4 批处理入口：`POST /api/recommend/batch`；以 Day 4 实现为准） |
| `make_requests.py` | 生成 requests.json（确定性，无随机数） |
| `make_samples.py` | 生成两个 response sample（从实际数据 ItemKNN 计算） |
| `MANIFEST.json` | 全部文件字节数/sha256、校验命令 |

快速核对（cwd = ai_last_work-B）：

```powershell
python reports/perf/make_requests.py   # exit 0 → requests.json 240 requests + 20 warmup
python reports/perf/make_samples.py    # exit 0 → single/batch 样例
```

- **未跑计时**：本目录不含任何 P95/P50 实测值；`protocol.md` 的 `240`/`20`/`[1,4,8]` 是设置而不是实验结果。
- **不能直接比**：`teacher-original-reference`（教师原版参考，候选是 F09 的 `R[i,j] > 0`、理由通用句）只能参考，语义不同；真基线是 `day4-opt-off`（Day 4 修正功能后关闭优化的前测），优化后是 `day4-opt-on`。详见 protocol.md §1–2。
- **冻结语义**：候选只许 `R[i,j]==0`；`score` 降序、同分 `item_id` 升序；`reason_basis` 字段见 `docs/api.md` §3.4；缓存 key `f"{content_version}:{user_id}:{k}"`。不得改 `docs/api.md`。
