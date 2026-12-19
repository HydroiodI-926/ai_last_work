# Day 3 · 3.5 推荐性能测量协议（固定请求集与测量输入交接）

日期：2026-12-18 · 任务：3.5 · 执行：Application Engineer
状态：**协议与输入已提交；本轮未跑任何计时**（性能数字 Day 4 才测）。

依据：`docs/api.md` §3.3–3.6（冻结语义，2026-12-16 v1）、`tasks/day-03.md` 3.5、`reports/day-03/task-assignment.md` 3.5。
配套：`reports/perf/requests.json`（固定请求集）、`single_response_sample.json`、`batch_response_sample.json`、`README.md`。

## 0. 本轮边界

- 本轮**只**写协议、固定请求集和单条/批量响应样例；**没有**运行 `bench_recommend.py`，没有 P95 或其他计时数字。
- 所有计时数字都必须在 Day 4 用 `scripts/bench_recommend.py` 按本协议重新产出；本文出现的只是设置值/定义，不是实验结果。
- 不得把「教师原版参考」当优化前基线；见 §2。

## 1. 冻结语义（必须一致，改则须主 Agent 协调）

以下逐条来自 `docs/api.md` §3.3–§3.6，是候选、排序、理由和缓存的唯一口径；违反任一即该次计时无效。

1. **候选过滤**：对用户 `i`（`u{i+1:04d}` 的 0 基下标）候选集合只允许 **`R[i,j] == 0`** 的 `j`（未交互），**`R[i,j] == 1` 必须排除**。不得用「把已交互排低」替代。与 `ml/recommend.py:108` 的离线 `precision_at_k` 一致（`R_train[i,j]==0`）。动态候选的 `R[i,new]` 视为 0（§3.5）。
2. **排序**：`score` 降序；同分按 `item_id` 升序（确定性 tie-break）。`k` 是返回条数上限；本协议 `k=10`。
3. **理由依据**：每个返回项必须带 `reason_basis`（数组，≥1 条），字段名按 §3.4：`type`（`itemknn_similarity` / `new_item_fallback`）、`source_item_id`（该用户 `R[i,source]==1` 的真实历史条目）、`similarity`（实际 `ENGINE["rec"].S_` 的值，4 位小数）、`contribution`（实际分值贡献，全部 basis 之和与未舍入 `score` 一致）；动态项另有 `fallback_score`、`fallback_rule`、`matched_history_item_ids`。`reason` 只能由 `reason_basis` 支撑，不得用类别通用句（基线 `app/main.py:84` 的「与你关注方向相近的《类别》内容」不算）。
4. **内容版本与缓存**：`ENGINE["content_version"]`（int，初值 0）；仅 `status=="ok" and label=="normal"` 的发布使版本 +1 并进入 `ENGINE["dynamic_items"]`；缓存 key 必须 **`f"{content_version}:{user_id}:{k}"`**，版本递增时 `ENGINE["cache"].clear()`；旧版本响应不得复用。`/api/stats` 增加 `content_version`，`/api/recommend` 每个元素带同一 `content_version`。发布被拦截/降级不 bump 版本、不 invalidate。
5. **来源行号**（基线读码）：`app/main.py:68-89`（recommend 基线，`79` 现状 `R[i,j] > 0` 是 F09、要改 `== 0`；`73` 缓存 key 无版本）、`app/main.py:57-65`（publish/F10）、`docs/api.md:176-221`（§3.3–3.6 冻结条文）。`app/main.py` 本轮未改；Day4 才接入。
6. **同一语义守卫**：Day4 计时前必须核对 G1（优化关闭）与 G2（优化开启）对同一请求返回的 `item_id`、`score`、`reason_basis` 逐项一致（`response_sha256` 除 `content_version` 外一致），否则该对照无效。

## 2. 三个比较组（不得混为一谈）

| 组 | 名称 | 代码/开关 | 能否用于汇报优化收益 |
| --- | --- | --- | --- |
| G0 | **教师原版参考** | 原 `campus_llm_app/app/main.py` 原状：`79` 的候选是 `R[i,j] > 0`（F09），`84` 的 reason 是类别通用句，`73` key=`f"{user_id}:{k}"`，无 `content_version` | **只作参考，不可直接比**；语义不同（候选是已交互不是未交互），不得计算「优化前→优化后」 |
| G1 | **Day 4 修正功能后但关闭优化的前测**（真对照基线） | §1 语义全部实现；优化开关 OFF：`cache_enabled=false`（每次重新 `rec.score(R)`）、`batch_enabled=false`（同 baseline 单条路径）、理由生成同 G2 | **是**；所有 Δ 都以 G1 为基线 |
| G2 | **Day 4 优化后版** | 与 G1 同语义；优化 ON：缓存 + 批处理（具体实现见 4.2，以 `--variant day4-opt-on` 标识） | 对 G1 报 Δ |

- 三组必须用同一 data 快照（`data/*.csv` sha 同）、同一 `requests.json`、同一机器/环境（§4）。
- 三组的 `LLM_BACKEND=mock` 必须一致（§6）。
- G0 的报告只能写「教师原版参考（语义不同，仅供参考）」；不得写「优化前 P95」。

## 3. 固定请求集（`reports/perf/requests.json`）

文件：`reports/perf/requests.json` · 41433 B · sha256 `3c2a16dd68dd3b93a3705c063a840a7faff6f1cc20ae04c4eb1a9c35103acc2d`；生成器 `reports/perf/make_requests.py`（确定性，不用随机数），`python reports/perf/make_requests.py` → exit 0。

- `schema`: `day-03-perf-requests/v1`；`k`: 10；`request_count`: **240**（每档计时段）；`unique_keys`: 40；`has_duplicate_requests`: **true**。
- **固定 user 列表的选法**（`user_selection`）：源 `data/users.csv`（320 个 user_id 全量），`sorted(user_id)[::8]` → **40 个 measure 用户**（`measure_users` 字段，原表行序每 8 行取 1）；`sorted(user_id)[1::32]` → **10 个 warmup 用户**（`warmup_users`，与 measure 不重叠）。不按交互数/性能挑选，不随机，不能用结果回改。
- **重复请求测缓存**：`requests` 按 block 排 240 条：`block=0` 40 条（`block_name:"cold"`，对每个 measure 用户一次 `(user,k=10)`）；`block=1..5` 每个 40 条（`block_name:"hot"`，与 block 0 的 40 个 `(user_id,k=10)` 完全原样重复）。`unique_keys=40 > request_count=240` → 有 200 条重复。缓存开启时 block 0 预期 miss、block 1..5 预期 hit；缓存关闭时全部重新计算。
- 每个条目：`{request_id:"m0001".. "m0240", block:0..5, block_name, seq:1..240, user_id, k:10}`。
- `warmup_requests`：20 条（10 个 warmup 用户 × 2 次 `k=10`，request_id `w0001`..`w0020`），**全部丢弃，不计入统计**。
- `concurrency_levels`: [1,4,8]；`warmup_requests_per_level`: 20；`n_effective_per_level`: **240**。
- 读取示例：`json.load(open("reports/perf/requests.json"))["requests"]` → len 240；`["warmup_requests"]` → len 20；`["measure_users"]` → 40。
- 完整 40 个 measure users（也完整存在 `measure_users` 字段）：
  `u0001, u0009, u0017, u0025, u0033, u0041, u0049, u0057, u0065, u0073, u0081, u0089, u0097, u0105, u0113, u0121, u0129, u0137, u0145, u0153, u0161, u0169, u0177, u0185, u0193, u0201, u0209, u0217, u0225, u0233, u0241, u0249, u0257, u0265, u0273, u0281, u0289, u0297, u0305, u0313`
- 预热 10 users：`u0002, u0034, u0066, u0098, u0130, u0162, u0194, u0226, u0258, u0290`。

## 4. 并发、预热、有效样本数、环境

| 参数 | 值 | 说明 |
| --- | ---: | --- |
| `concurrency_levels` | [1, 4, 8] | 每档单独一次完整跑；三档不混池，按档分别报 P50/P95 |
| `warmup_requests_per_level` | 20 | 用 `requests.warmup_requests`；**全部丢弃**，不进任何统计；每档/每重复开始都先做 |
| `n_effective_per_level` | **240** | 用 `requests.requests` 全量（240）作为该档计时请求数，= 6 blocks×40 |
| `repetitions_per_level` | 3 | 每档独立新进程重复 3 次（cold reset），合并该档有效样本 3×240=720 |
| 总有效样本 | 3 levels × 3 reps × 240 = 2160 | 报告 n 必须写清 |
| `timeout_ms` | 30000 | 单请求超时；超时/非200 记 error，**不计入 P95**并报 count |
| `think_time_ms` | 0 | 没有人为间隔；用 N 个 worker 从 `requests.requests` 顺序取 |
| 并发实现 | ThreadPoolExecutor(N) / 每 worker HTTP 连接 | 1 个 uvicorn 进程 `python app/main.py`（127.0.0.1:8000），无其它负载 |
| 环境 | Python 3.9.9 · numpy 2.0.2 · `OPENBLAS_NUM_THREADS=1` · `OMP_NUM_THREADS=1` · `LLM_BACKEND=mock` · `PYTHONDONTWRITEBYTECODE=1` | 所有组同机同环境；记录进 run metadata |

流程（每档、每 repeat）：启动新 app 进程（cache/content_version=0）→ 发 20 个 warmup 请求（丢弃）→ 按 `requests.requests` 的 seq 发 240 个计时请求（按所选并发，完成顺序可能乱，用 request_id 回填）→ 进程退出。预热请求数 20 每档/重复。

## 5. 阶段计时（字段名与定义）

客户端与服务端**分开计时**；不得用 `client_total_ms` 当阶段分解。

| 字段 | 定义 | 在哪里量 |
| --- | --- | ---: |
| `client_total_ms` | `t1 - t0`：发 HTTP 前到读完响应 body 的墙钟（含排队/网络），单位 ms | `bench_recommend.py`（`time.perf_counter_ns`） |
| `server_total_ms` | 路由 handler 入口→返回前的服务端耗时 | app 内临时计时中间件/route timer |
| `stage_cache_ms` | 缓存 lookup + insert（含 key 计算） | 服务端 |
| `stage_score_ms` | `S = rec.score(R)` 的矩阵评分（不含排序） | 服务端 |
| `stage_rank_ms` | `argsort` + `R[i,j]==0` 过滤 + top-k slice（§3.3） | 服务端 |
| `stage_reason_ms` | 构造 `reason_basis` + 每条调用 `llm_client.explain` 的合计 | 服务端 |
| `stage_serialize_ms` | 响应对象 → JSON bytes 的编码（`JSONResponse`） | 服务端 |
| `stage_other_ms` | `server_total_ms - 上述各 stage`（记账剩余，应接近 0） | 派生 |

- 每请求原始字段（JSONL，一行一条）：`run_id, variant, concurrency, repeat, request_id, seq, block, block_name, user_id, k, start_ns, end_ns, client_total_ms, http_status, content_version, cache_hit(bool), response_sha256, server_total_ms, stage_cache_ms, stage_score_ms, stage_rank_ms, stage_reason_ms, stage_serialize_ms, stage_other_ms, explain_calls`。
- `cache_hit`：仅 G2 有；G1/off 为 `null`。cache hit 时 `stage_score_ms`、`stage_rank_ms`、`stage_reason_ms` 应为 0，只留 `stage_cache_ms`/`stage_serialize_ms`；若实现命中后仍有非零 stage 必须如实报。
- `response_sha256`：对响应 body 原字节（去掉计时头）的 sha256；G1/G2 same-semantic guard 用它（§1.6）。
- 端到端 P95 必须由 **`client_total_ms` 的请求总耗时**计算（另附 `server_total_ms` 的 P95 分列），阶段 P95 分列；`P95(x) = numpy.percentile(x, 95, method="linear")`（也可同报最近秩法并写明），并报 n/最小/最大。
- 计时聚合：按 `concurrency × variant` 分：n、mean、P50、P90、P95、P99、max；**冷缓存 / cache 命中**分列（block0 为冷、block1-5 为 hit；同时给全量）。任何剔除（超时/非200）必须报数不得静默。

## 6. 后端与理由生成方式

- 全部三组：`LLM_BACKEND=mock`（无网络、CPU 规则；设于 app 进程与 bench 进程环境），记录 `/api/stats` 的 `llm_backend=="mock"`、`llm_model`（当前 mock 默认回退 `Qwen2.5-7B-Instruct`）。同一轮所有组同一值；不得中途切换。
- **每项是否调 `llm_client.explain`**：**是**，每个返回 item 调用 1 次 `LLMClient.explain(user_id, title, reason)`（当前 `app/main.py:87`），一次 k=10 响应预期 10 次；原始字段记 `explain_calls`（应为 len(items)）。理由文本和 `reason_basis` 由 4.1/4.3 实现；G1 与 G2 的 reason 生产必须相同，只允许优化计算/缓存，不允许换文案。
- 理由生成成本包含在 `stage_reason_ms`（无单独 LLM 网络时延）。不得把 `LLM_BACKEND` 改成非 mock 后与 mock 混报。

## 7. `scripts/bench_recommend.py` 的调用接口与输出建议（Day 4 实现）

```powershell
# 例：Day4 修正功能后但关闭优化（G1）的一档；逐档重复
python scripts/bench_recommend.py --requests reports/perf/requests.json --base-url http://127.0.0.1:8000 \
  --concurrency 1 --warmup 20 --n 240 --repeat 3 --variant day4-opt-off \
  --out reports/perf/raw/day4-opt-off

# Day4 优化后（G2） / 教师原版参考（G0）同形
python scripts/bench_recommend.py ... --variant day4-opt-on  --out reports/perf/raw/day4-opt-on
python scripts/bench_recommend.py ... --variant teacher-original-reference --out reports/perf/raw/teacher-original-reference
```

| 参数 | 说明 |
| --- | --- |
| `--requests PATH` | `reports/perf/requests.json`，脚本读取 `requests`(240)/`warmup_requests`(20)/`measure_users`；并校验 count/sha |
| `--concurrency N` | 1、4、8 分档单跑（也可是逗号列表；报告必须按 level 分开） |
| `--warmup N` | 20（`warmup_requests` 条数；丢弃） |
| `--n N` | 240（`requests` 条数；有效样本/档） |
| `--repeat N` | 3（每档独立新进程重复） |
| `--variant {day4-opt-off,day4-opt-on,teacher-original-reference}` | 对照分组；不可混合报告 |
| `--base-url http://127.0.0.1:8000` | app 地址 |
| `--out DIR` | 原始 JSONL 与 summary 目录：`reports/perf/raw/<variant>/c<level>_r<rep>.jsonl`、`.../summary.json` |
| `--server-log PATH` | app 端 stage timer 写出的 JSONL（按 request_id 关联） |

**需要保存的逐请求字段**：见 §5 的完整列表（`client_total_ms` 必填；服务端 stage 可空但必须说明）。
**汇总**：`reports/perf/raw/<variant>/summary.json` 要含：每 level/每 repeat 的 n、错误数、P50/P95（client_total_ms）、server_total_ms P95、各 stage P95、cold vs hit 分层、`cache_hit_count`、`explain_calls` 合计、`content_version`、`response_sha256` 一致性、环境、命令、时间。**Day 4 才填数补表**。

## 8. 单条 / 批量响应样例（提案，非实测）

- `reports/perf/single_response_sample.json`：以 `requests.json` 的一个 measure 请求（`user_id=u0025, k=10, content_version=0`）为形的 10 条响应提案，字段 = 基线字段 + `reason_basis` + `content_version`。
  数值由 `data` 的 ItemKNN(topk=30) 实际矩阵算（含 `reason_basis.similarity`/`contribution`，contribution 求和与 score 一致，float32 误差 ≤2e-6），**不是计时数字、不是 HTTP 实测**。
- `reports/perf/batch_response_sample.json`：**提案** 的 Day 4 批处理入口形状：
  - 请求：`POST /api/recommend/batch`，body `{"requests":[{"request_id":"b001","user_id":"u0025","k":10},{"request_id":"b002","user_id":"u0033","k":10}]}`（`request_id` 必需，用于回配；同 `user_id` 可重复）
  - 响应：`{"content_version":0,"results":[{"request_id":"b001","user_id":"u0025","k":10,"items":[<同 single item>]}, ...]}`。
  - **提案，不是 docs/api.md 的既有冻结端点；以 Day 4 实现为准**。不得据此改 `docs/api.md`；加端点需主 Agent 按 AGENTS.md #2 协调。
- 两个样例的 `note` 已写明「提案形状、以 Day4 实现为准、非实测时延」；不要当性能结果引用。单条样例字段可作 4.1 的 `reason_basis` 构造参考。
- `reports/perf/README.md` 是交接索引；`make_samples.py` 是上述样例的生成脚本（确定性）。

## 9. 向 ML 和 V 的交接

- **ML（4.1/4.2）**：按 §1 的 §3.4 字段产出 `reason_basis`（`source_item_id`/`similarity`/`contribution` 等）；批处理入口按 `batch_response_sample.json` 的 `results[].items` 形状返回，并保证与单条逐项一致（same-semantic guard）。
- **V**：用 `requests.json`（240 条，k=10，含 block0 冷 + block1-5 重复）与 §7 CLI 复跑；从 `reports/perf/raw/**/*.jsonl` 逐请求行复算 n/错误数/P50/P95；从 `per_sample` 不需要（这是 3.4 的）。不采信未落盘到 raw 的汇总。
- **不应做**：1) 用 G0 教师原版算优化收益；2) 把 warmup 的 20 条计入；3) 计入超时/非200 又不报数；4) 把 client_total 当 stage 成绩；5) 对不同请求集/不同 `LLM_BACKEND` 的 P95 对比。

## 10. 文件清单（本目录）

| 文件 | 字节 | sha256 | 说明 |
| --- | ---: | --- | --- |
| `protocol.md` | （本文件） | — | 本协议 |
| `requests.json` | 41433 | `3c2a16dd68dd3b93a3705c063a840a7faff6f1cc20ae04c4eb1a9c35103acc2d` | 固定请求集，可被脚本读 |
| `single_response_sample.json` | 42692 | `a907fc7980895a39b32b503674c3fa7bbae8b3ba57b613647a19912770449cfb` | 单条响应提案样例（N04 重生成 2026-12-19） |
| `batch_response_sample.json` | 100765 | `707e5d2a99d74c0758dc9890914ae9b04860e188cd5dc6f61baede4b0b490691` | 批量响应提案样例（N04 重生成 2026-12-19） |
| `make_requests.py` | 3812 | `f8f02fa23da3410429e213d092ecd40aabcd3071c6ccacf042456c539e2211b0` | 请求集生成器（确定性） |
| `make_samples.py` | 5528 | `9d163984068a74adee5820c6ea75b9aed293adb75468c1db9943526fd875abdf` | 响应样例生成器（N04 冻结文案；float64 评分） |
| `README.md` | 2152 | `605c91b4acd3a1757d8bfc56cf73ac1bb97a606312185aac095ce99d5c4255bc` | 交接索引 |

（表中 sha256 为缩写；完整值见 `reports/perf/MANIFEST.json`。）
