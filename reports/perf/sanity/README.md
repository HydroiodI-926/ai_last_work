# bench_recommend.py sanity（非 4.4 正式采样）

本目录是 Day 4 4.3 阶段用真实 `app/main.py`（已接入同步的 `ml/recommend_service.py`）做的
**单并发 1 repeat** 连通性/语义 sanity，不是 4.4 的 P95 正式数据。

- `day4-opt-on/`：`REC_CACHE_ENABLED=1`、`REC_BATCH_ENABLED=1`（默认）。240/240 HTTP 200，cache_hit=true 200 条，error 0。
- `day4-opt-off/`：`REC_CACHE_ENABLED=0`、`REC_BATCH_ENABLED=0`。240/240 HTTP 200，cache_hit=true 0 条，error 0。
- G1/G2 逐请求 `response_sha256` 240/240 相同（同语义 sanity）；每请求 `content_version=0`。
- 命令见 `reports/day-04/app/bench-sanity.md`。正式 4.4 由 ML 在 `ai_last_work-A/reports/perf/raw/**` 采样后 APP 复算。

**不得引用本目录中的时延作为 4.4 P95 结论**（只有 concurrency=1、repeat=1，且非正式采样流程）。
