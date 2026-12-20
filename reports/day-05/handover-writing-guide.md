> 本文是 `handover-requirements.md` 的**补充卷**（写作/分镜/素材核查/数字核对细化），由 Application Engineer 编写。主文档给要求与大纲，本文给逐节写作指引与实测核对。

# Day 5 交接文档（Application Engineer 版）：写作细化 / 视频分镜 / 素材可用性核查 / 数字核对

日期：2026-12-20 · 编制：Application Engineer（B/APP） · 状态：**未产出 PDF / PPT / 视频（按用户指示改为交接）**
本文是 `reports/day-05/handover-requirements.md`（主 Agent 汇总版）的**补充卷**，只写主 Agent 那份里没有的四块，**不重复** 12 节大纲的数字、PPT 14 页内容表与 Q&A 预案：

| 本文包含 | 主 Agent 汇总版对应位置（避免冲突，请以那边为准） |
| --- | --- |
| §A 报告 PDF 的**逐节篇幅 / 配图 / 表格排法 / 扣分点** | 汇总版 §2.2 只有「素材 + 关键数字」 |
| §B 视频**分镜脚本、逐镜时长、旁白草稿、录制参数** | 汇总版 §3.2 只有 7 个步骤的顺序 |
| §C **E01–E11 素材逐个打开核查**（存在性 / 可解析 / 缺失项） | 汇总版 §2.3 只有文件清单，未验证可用性 |
| §D **5.2 数字核对 E06–E11**（本次实测命令与结论） | 汇总版无（在 `reports/day-05/app-receipt.md`） |

路径约定同汇总版：`docs/…`、`reports/…`、`scripts/…`、`tests/…` 相对 `E:\pyproject\ai_last_work\ai_last_work-B`（`feat/app` @ `97201aa`）；`reports/day-01…05/**` 指工作区根 `E:\pyproject\ai_last_work\reports\`；`ai_last_work-A/**` 为 `feat/ml` @ `6100f43`。

---

## A. 实验报告 PDF：逐节写作指引（篇幅 / 配图 / 表格 / 扣分点）

### A.0 页数与体量预算（下表合计约 20–21 页；**≥12 页是硬线**，超出不扣分，压到 12 页时优先砍 §12 与附录）

| 节 | 建议篇幅 | 是否必须配图 | 必须含表 |
| --- | ---: | --- | --- |
| 封面 + 目录 | 1 页 | — | — |
| §1 项目概述与目标 | 1 页 | 1 张五天节奏/任务归口示意（可用文字流程，不必画图） | 1 张 M1–M5 任务表（目标/产物/证据编号） |
| §2 架构与接口 | 2 页 | **必须**：模块图（数据→离线实验/应用→LLM） | 端点表（7 行）+ 七字段表 + reason_basis 字段表 |
| §3 数据说明与一致性 | 2 页 | 可选：D1–D4 关系图 | 六份 CSV 表（行数/字节/sha 前 12 位）+ F01–F04 表 |
| §4 M1 超参搜索 | 2 页 | **必须**：LR `lr02` 400 epoch 双轴曲线（train/val loss + val macro-F1）；K-Means k–silhouette 折线 | LR 30 组前 5 名表 + K-Means 6×5 汇总表 + 跨种子表 |
| §5 M2 推荐复现 | 2 页 | **建议**：三算法 P@10 柱状 + 5 变体冷启动柱状 | 三列 P@10 表 + 5 变体表（含 cold20/cold17 与 hits） |
| §6 审核 M3 | 2 页 | 可选：混淆矩阵热力图（4×4） | 七字段样例 JSON（代码块）+ 200 条指标表 + 逐类 P/R/F1 表 |
| §7 可解释性 M5 | 1.5 页 | **必须**：推荐卡片示意（文字框即可，勿伪造浏览器截图） | reason_basis 字段表 + u0025 首条完整示例 + N04 前后对照 |
| §8 性能 M4 | 2 页 | **必须**：G1/G2 P95 折线（3 个并发）；可选阶段堆叠柱 | P95 主表 + 冷热分层表 + 阶段 P95 表 |
| §9 缺陷修正 | 1.5 页 | — | F01–F10 状态表 + N01–N04 表 |
| §10 分工与贡献占比 | 1 页 | — | 分工表（模块×人）+ 贡献占比 + 提交数对照 |
| §11 复现指南 | 1 页 | — | 命令表（6 条）+ 种子表 |
| §12 局限与未验证 | 0.5–1 页 | — | 未验证/阻塞清单（8 条） |
| 附录 | 1 页 | — | E01–E11 索引摘要（编号/结论/证据路径） |

**排版硬规则**：正文小四/五号、行距 1.25–1.5；表格统一「三线表」；图必须有编号与图注（数据来源写 `E0x` + 文件路径）；每个数字右上角标脚注编号，脚注写「复跑命令 → 输出文件」。

### A.1 逐节细化（只补主 Agent 那份没写的部分）

#### §2 架构与接口（2 页）
- 图：`docs/architecture.md` §2 的 mermaid 可直接截图或重画；图上标出「离线实验链」与「Web 链」**两条独立路径**（关键得分点：说明应用不读 `reports/`）。
- 表 1（端点）：列 `方法/路径 | 入参 | 出参要点 | 契约来源`；7 行（含 Day4 `POST /api/recommend/batch`，标注「additive，未改既有契约」）。
- 表 2（audit-result v1）：7 字段 × `类型 | 约束 | 违反时行为`；`evidence_span` 要写「0 基半开区间 `[start,end)`，`text[start:end]==evidence`，空证据为 `null`」。
- 表 3（reason_basis）：`type` 两种取值（`itemknn_similarity` / `new_item_fallback`）× 字段；强调 `source_item_id` 必须是真实交互过的 item。
- 扣分点：只写「用了 FastAPI」不写契约；把 batch 写成「已冻结」；把 `content_version` 说成缓存 key 的一部分却说不出格式（应为 `f"{content_version}:{user_id}:{k}"`）。

#### §3 数据（2 页）
- 表：六份 CSV 一行一份，列 `文件 | 行数 | 字节 | 列数 | sha256（前 12 位）`；数据全部来自 `reports/day-01/data-snapshot.json`，别手抄。
- F01–F04 表：列 `编号 | 注释声称 | 实测 | 处理（不改数据，双口径） | 证据`；四条都要写，这是「与注释不一致」的必答项（任务书硬约束第 3 条）。
- 标注一致性：**必须**写「双人 κ 阻塞」——`reports/label_agreement/blocked.md`（无两份独立盲标）；可写的只有 `label_source=groupB 76 条` 的构成与来源注明的 κ 0.985677（非双人盲标）。**不要**把它写成双人一致性。
- 扣分点：把 `is_weekend` 当真实周末（实为 `hour>=18`）；把 `label_source` 当第二标注；写「κ=0.9857 是双人一致率」。

#### §4 M1（2 页）
- 图 1（LR）：横轴 epoch 1–400，左轴 loss（train/val 两条），右轴 `val_macro_f1`；数据 `reports/hparam/curves/lr/lr02.csv`（401 行 = 表头 + 400 epoch）。起点 `train_loss 1.32836 / val_loss 1.326803 / val_macro_f1 0.714378`，终点 `0.321104 / 0.310311 / 0.917762`。
- 图 2（K-Means）：横轴 k∈{2,3,4,5,6,8}，纵轴 mean silhouette（带 min–max 误差棒，数据 `selection_stability_kmeans.csv`）；k=2 明显领先（0.143347 vs 次优 0.109319）。
- 表 1（LR top5）：`排名 | combo | l2 | lr | val_macro_f1 | val_loss | val_accuracy | sec`；**必须**点出「最高 val_macro_f1 有 20 个并列」。
- 表 2（K-Means 6×5）：`k | mean | max | min | std | mean_inertia | mean_n_iter | seed42`。
- 表 3（跨种子）：`combo | day2 val_f1 | mean | std | min | max | val_loss_mean | rank`；lr02 mean 0.920432 / std 0.009813 / rank 1；winner `{lr02:4, lr01:1}`；K-Means 5/5 选 k=2。
- 必答段（约 250 字）：「为什么最终选的参数不一定是指标最高的一组」——① 20 组并列，最高分不唯一；② tie-break 用 val_loss 最小（0.310311）；③ 跨 5 个 validation seed 的 mean/rank 一致（4/5 直接胜出，20261221 差 0.006 属噪声级）；④ 成本秒级、与指标无单调关系，故不作为依据；⑤ 封存 test 只评一次（`evaluated_times=1`，accuracy 0.911111 / macro_f1 0.899862 / loss 0.391781），选参过程**没看** test。
- 扣分点：把 test 数字拿去参与选参；写「选最高分」自相矛盾；不给并列处理规则。

#### §5 M2（2 页）
- 表 1（三列）：任务书 / 随包 / 本轮，5 行（ItemKNN、MF、SocialMF、cold ItemKNN、cold SocialMF），**加一列「证据」**写 E04。
- 表 2（分母）：320×10 / 317×10 / 20×10 / 17×10 四个分母与 hits，明确「3 位用户无测试正例（u0286/u0307/u0320）」「冷启动 20 位中 17 位有正例」。
- 表 3（5 变体）：`variant | 做了什么 | P@10 | cold20 | cold hits | cold17`；结论写「修符号后整体 +0.0528、cold20 0.01→0.03；两个冷启动后处理再提到 0.045/0.055，且只改 cold 用户评分」。
- 图（建议）：三算法 P@10 柱状 + 5 变体 cold20 柱状（同一张图两个子图即可）。
- 必答段：「冷启动 0.01 复现 + 社交正则为何没改善」——原版 `P_i += lr*alpha*diff` 把用户表示推远（双用户 0.2030086831→0.2054520956），社交项方向反了，所以冷启动反而比 MF（0.02）更差；修符号后 0.03；`alpha0`=MF 0.178125 证明差异只来自社交项。
- 扣分点：把 `fix_social` 当原版；把 96/200 之类审核数字混进本节；冷启动只报 0.01 不解释。

#### §6 审核 M3（2 页）
- 代码块：一条完整七字段 JSON（用 `reports/llm/day-02/samples.json` 里的真实条目，别手写假数据）。
- 表 1（200 条）：`指标 | 原版 | Day2 | 分母`——Accuracy 0.825/0.825、Macro-F1 0.8091/0.8091、原文子串 96/200、strict 触发 64/96→96/96、union 77/96→96/96、空证据 104/200、无效证据 0/200、degraded NA→0/200。**原文子串与触发覆盖必须两行**，不能合成一个「证据回溯率」。
- 表 2（逐类）：normal/ad/abuse/privacy × support/tp/fp/fn/P/R/F1（`reports/llm/day-03/summary.md` 逐类表）。
- 图（可选）：4×4 混淆矩阵热力图（行 gold、列 pred，顺序 normal/ad/abuse/privacy）。
- 必答段（约 200 字）：F08 三处缺陷与修法——`text[:12]` 截断 → 从原文定位触发词/证据；解析失败静默返回 → 7 类 error + 最多 3 次 + 耗尽降级；无枚举/置信度校验 → 校验 label 枚举、confidence∈[0,1]、evidence 必须是原文连续子串、span 与 `text[start:end]` 一致。
- 扣分点：写「证据回溯 96/200→200/200」（**错**，改进在 strict 触发 64→96）；把原版 degraded 写成 0（应为 NA，无 status 字段）。

#### §7 可解释性 M5（1.5 页）
- 图：**不要伪造浏览器截图**。用「界面卡片结构示意」框（标题/分类/分数/reason/`↳ basis`）并注明「示意，真实渲染截图因沙箱阻塞未获取」；同时贴 `n04-http.json` 的真实 JSON 片段作证据。
- 表：`reason_basis` 字段表；`itemknn_similarity` 与 `new_item_fallback` 各一行示例。
- 示例段：u0025 首条完整贴出（item i0007 / 内容7 / score 13.5374 / reason 原文 / basis[0] i0002 内容2 / similarity 0.6466 / contribution 0.6466348767280579）。
- N04 段：旧文案（`因为你关注你互动过的《内容2》等 28 条历史内容与它相似（最高相似度 0.6466），支持这条推荐。，所以为你推荐。`）→ 病句三症状（重复标点 `。，`、语义重复「因为…关注你互动过的」、未点出被推荐目标）→ 5 类冻结文案 + mock `explain` 恒等 + 回归测试 + `n04-http.json` S04/S08 clean。
- 扣分点：只写「理由可解释」不给可核验字段；把 `contribution` 求和与舍入后 score 比（应比未舍入，容差 1e-6）。

#### §8 性能 M4（2 页）
- 表 1（P95 主表）：`并发 | G1 client P95 | G2 client P95 | speedup | G1 server P95 | G2 server P95`（**round5**：26.275/32.469/42.721 → 27.017/31.166/39.059；server 1.573/11.244/12.741 → 1.522/1.827/1.937；p50 4.085/13.337/24.847 → 4.524/10.680/23.015）。
- 表 2（冷热分层）：`并发 | G1 cold | G1 hot | G2 cold | G2 hot | G2 cache_hit`（cold=block0，hot=block1–5）。
- 表 3（阶段 P95，pooled）：score/rank/reason/serialize/cache/other，6 行 × 2 variant（数据 `reports/perf/p95.md` §阶段 P95）。
- 图：G1/G2 client P95 折线（横轴 1/4/8 对数或线性），两条线 + 数据点标注。
- 必答段（约 250 字）：协议（240/档、warmup 20 丢弃、3 并发 × 3 repeat、n=720 pooled、P95 用 `numpy.percentile(linear)`、端到端用 `client_total_ms`）；优化点（缓存 key 含 content_version、batch 复用整张评分矩阵 `_score_matrix_cache`、`_s2` lazy）；same-semantic 240/240（2160/2160）证明「优化不改输出」；**禁止**用教师原版 G0 算收益；**round1–4 全部作废、round5 唯一有效**；c1 是 **−2.8%（G2 反而略慢）**，如实写（p50 4.085→4.524）；G2 命中行的 `stage_other` 偏高（约 1.1 ms）是缓存 `deepcopy` 计入 other 所致，端到端不受影响，需如实说明。
- 扣分点：只给总耗时不给阶段分解；把 server P95 当端到端；拿 round3/round4 或 sanity 数字；跨轮比较绝对值。

#### §9 缺陷修正（1.5 页）
- 表 1（F01–F10）：`编号 | 位置 | 原版问题 | 状态 | 证据`；状态用台账原词（F05/F06/F07/F08 已修复·已独立验证；F09/F10 已修复·待独立验证；F01–F04 已核实·已说明）。
- 表 2（N01–N04）：同上四列 + 「修复前数字 / 修复后数字」（N02 234/240→240/240；N03 max diff 2.593e-6→0.0；N04 病句→5 类文案）。
- 扣分点：把 F01–F04 写成「已修复」（实际是核实并说明，原数据不改）；F09/F10 写成「已通过」（台账是待独立验证）。

#### §10 分工与贡献占比（1 页）
- 表 1：`模块/任务 | A（HydroiodI-926） | B（CooperseaMeteor） | 共同`，逐项打勾（数据/搜索/推荐核心/审核/应用/UI/性能/文档）。
- 表 2：`账号 | 非 merge 提交 | 主要范围`；事实：并集 28（A 16 / B 12）；含 merge 合并 #8/#9 后约 37；要求 ≥40 → 如实写差距。
- 表 3：`贡献占比 | 建议 | 依据`——建议 A 55% / B 45%，依据「提交数 16:12 + 模块数量 + 4.4 采样与 P95 复算的分工」，**必须由 A/B 确认**后才写定稿。
- 必答：写明「AI Agent 执行 + 人类审核/合并」的真实协作方式（不隐瞒，也不把 Agent 工作量算成人的）。
- 扣分点：只写百分比不写依据；把 40 次差距藏起来；把两人的模块写成一人全包。

#### §11 复现指南（1 页）
- 命令表 6 行：`gen_data` / `ml/train.py --all` / `search_lr` / `search_kmeans` / `eval_recommend` / `eval_audit` / `unittest`（7 条也行），每行给「命令 / cwd / 期望关键数字 / 证据路径」。
- 种子表：数据 20260101、split 7、validation 20261217（稳定性 20261218–21）、K-Means 42–46、推荐留出 42、MF 42；epochs 40 / k=16 / alpha 0.6 / topk 30。
- 环境：Python 3.9.9 / NumPy 2.0.2 / fastapi 0.115.6 / uvicorn 0.34.0 / `LLM_BACKEND=mock` / bench 时 `OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1`。
- 两处现场复现：见 `reports/day-05/replay-commands.md`（本文 §D 也给了实测结果）。

#### §12 局限与未验证（0.5–1 页）
- 清单 8 条（与汇总版 §6 一致，逐条给证据路径）：四区截图/录屏阻塞、真实 LLM 未验证、语义相关性未实现、提交数 28/40、PR #8/#9 未合并、无 LibreOffice + Word COM 失败、轮间 P95 绝对值逐轮下降未归因、分工占比待确认。
- 写法：每条「现状 → 影响 → 已做的替代证据 → 待办」，不要只写一句「有局限」。

### A.2 三个最容易丢分的写法（逐条自查）
1. **三列混写**：把随包 `MF 0.1659` 写成本轮结果，或把任务书 `0.9055/0.2712` 当实测。→ 每个数字后面跟 E 编号，三列同表不同列。
2. **把阻塞写成通过**：截图/录屏、真实 LLM、语义相关性。→ 报告里用「阻塞」「未验证」原词，并给证据文件路径。
3. **数字无出处**：任何数字若不能落到 `reports/**` 的文件，就别写。→ 交稿前用 §C 的核查脚本过一遍路径。

---

## B. 演示视频：分镜脚本、时长分配、旁白草稿、录制参数

### B.0 总时长 4:00（允许 3:30–4:30），镜头表

| # | 镜头 | 时长 | 画面（录什么） | 对应验收点 |
| ---: | --- | ---: | --- | --- |
| 1 | 启动与首页 | 0:20 | 终端 `LLM_BACKEND=mock python app/main.py` → 浏览器 `http://127.0.0.1:8000`；顶栏 stats 徽标 | 能离线跑通 |
| 2 | 身份区登录 | 0:20 | 输入 `u0025` → 「进入社群」→ 右侧出现「当前：用户0025」；推荐流自动刷新 | 登录 200、四区之一 |
| 3 | 发布（正常）+ 七字段 | 0:45 | 输入 `今晚七点图书馆自习，有人一起吗` → 「发布」→ 审核框展示 `label=normal`、置信度、证据、`evidence_span`、`status=ok`、`attempts=1`、`error=无`、**已发布** | M3 七字段 + F10 |
| 4 | 推荐流（新内容置顶） | 0:40 | 首条 = 刚发布内容，`↳ 回退 new_item_priority · fallback_score 14.5374`；放大其余卡片 `↳ i0002 内容2 · similarity 0.6466 · contribution 0.6466348767280579` | M5 reason_basis |
| 5 | 审核记录区 | 0:25 | 表格 9 列（内容/标签/置信度/证据/证据位置/状态/尝试/错误/发布），指出正常记录与拦截记录 | 四区之一 |
| 6 | 拦截（ad） | 0:30 | 输入 `校园代写作业加微信，一篇五十元` → `label=ad`、`evidence=校园代写作业加微信`、`evidence_span=[0,9]`、**已拦截**；stats items 不变 | 异常路径 1 |
| 7 | 降级（degraded） | 0:40 | 另开一个「坏后端」实例：`LLM_BACKEND=local LLM_BASE_URL=http://127.0.0.1:9/v1`，发布任意 ≥4 字 → 约 6 s 后 `status=degraded`、`attempts=3`、`error=transport_error`、**published:false** | 异常路径 2（M3 降级） |
| 8 | stats 收尾 | 0:20 | `/api/stats`：`items`、`content_version`、`cache_size`；一句话总结 P95/same-semantic | M4 收尾 |

合计约 **4:00**。若只能录 3:30，压缩镜头 5（0:15）与镜头 8（0:15）。

### B.1 旁白草稿（可直接照读，语速约 4.5 字/秒）

- 镜头 1（0:00–0:20）：「这是校园社群推荐与审核平台，离线模式启动，不需要网络和显卡。打开首页，顶栏显示用户数、内容数、交互数和当前内容版本。」
- 镜头 2（0:20–0:40）：「先以 u0025 登录。进入社群后，推荐流自动按这个用户的历史交互生成。」
- 镜头 3（0:40–1:25）：「发布一条内容。注意审核结果不是一句话，而是七个字段：标签 normal、置信度 0.62、证据为空、证据位置为空、状态 ok、尝试次数 1、错误无。只有状态 ok 且标签 normal 才会真正发布，这时内容池从 60 变成 61，内容版本加一，旧缓存全部失效。」
- 镜头 4（1:25–2:05）：「刷新推荐，刚发布的内容排在第一条，理由里写清了它按 new_item_priority 规则优先展示，回退分数 14.5374，并参考了你互动过的《内容1》。下面这些卡片每条都带可核验依据：来源内容 i0002、相似度 0.6466、贡献值 0.6466348767280579，这些贡献值加起来就等于未舍入的分数，误差在 1e-6 以内。」
- 镜头 5（2:05–2:30）：「审核记录区把每次发布的原文、标签、置信度、证据、证据位置、状态、尝试次数、错误和是否发布都留了下来，可以逐条追溯。」
- 镜头 6（2:30–3:00）：「再发一条广告。审核判定 ad，证据是原文里的『校园代写作业加微信』，证据位置 0 到 9，状态 ok，但发布被拦截，内容池和内容版本都不变——这是 F10 修复后的行为。」
- 镜头 7（3:00–3:40）：「现在把后端指向一个不可达地址，模拟大模型故障。发布后客户端重试三次，最后返回 status=degraded、error=transport_error、attempts=3，发布结果 false。这就是有界重试加离线降级，不会把失败当成功。」
- 镜头 8（3:40–4:00）：「最后看统计：内容版本、缓存条目数都对得上。性能上，缓存加批处理让 8 并发的端到端 P95 从 42.72 毫秒降到 39.06 毫秒，同时 240 个请求的响应逐字节一致。」

> 旁白里出现的每个数字都来自真实输出（`reports/day-04/app/n04-http.json`、`reports/perf/p95.md`）；**不要**在现场念没跑过的数字。

### B.2 录制参数与校验

| 项 | 建议值 |
| --- | --- |
| 工具 | OBS Studio / Xbox Game Bar（`Win+G`）/ ShareX |
| 分辨率 / 帧率 | 1920×1080 / 30 fps（≥ 1280×720 也可） |
| 编码 | H.264 + AAC（有旁白）；无旁白可只 H.264 |
| 码率 | 4–6 Mbps |
| 浏览器缩放 | 100%（保证卡片文字可读）；窗口宽 ≥1280 |
| 录前记录版本 | `git -C ai_last_work-B rev-parse HEAD` → 应含 `97201aa`（或合并后 main 的等价提交） |
| 录后校验 | `ffprobe -v error -show_entries format=duration,size:stream=codec_name,width,height,avg_frame_rate -of default=noprint_wrappers=1 演示视频.mp4` |
| 时长判定 | duration ∈ [180, 300] 秒 |
| 存档 | `reports/day-05/演示视频.mp4`；同时在 `reports/day-05/` 留一份 `演示视频-录制说明.md`（版本、环境、镜头时间点） |

### B.3 现场演示的可控性提示（避免录制翻车）
- 降级镜头需要**另一个进程**（`LLM_BASE_URL` 指向 `127.0.0.1:9`），不要和正常实例混在同一端口；建议先录 1–6，再重启服务录 7。
- 降级会等待约 6 秒（3 次 × 2 秒级连接失败），录制时留足时间，别剪掉等待过程（这是「有界重试」的证据）。
- 发布正常内容后 `items` 会 +1，若重复录制请重启服务，避免第二次录制时 `content_version` 从 1 开始而不是 0。
- 若现场降级不稳定，退路：只录拦截镜头，并在旁白说明降级由 `tests/test_audit.py` 的注入测试覆盖（给出测试名），**不要**声称「现场演示了降级」。

---

## C. 素材可用性核查（E01–E11 逐个打开）

核查方式（可复跑）：按 `docs/evidence_index.md` 每条的「原始输出位置」拼绝对路径，逐个 `os.path.isfile` + `os.path.getsize`；JSON 再 `json.load` 验证可解析。核查时间 2026-12-20，工作区 `E:\pyproject\ai_last_work`。

### C.1 结果总览

| 项 | 数量 |
| --- | ---: |
| 核查路径（E01–E11 主证据 + 关键辅证） | **61** |
| 存在且可读 | **61** |
| 缺失 | **0** |
| JSON 抽样解析（14 个关键 json） | **14/14 可解析** |

结论：**E01–E11 主证据链完整，无缺失文件**。以下逐条列已核路径（相对工作区根，`B/`=`ai_last_work-B/`，`A/`=`ai_last_work-A/`）：

| E | 已核路径（全部存在） |
| --- | --- |
| E01 | `B/docs/data_sheet.md` 13496 · `reports/day-01/data-snapshot.json` 8395 · `reports/baseline-audit-run.json` 6358 · `B/scripts/gen_data.py` 7110 |
| E02 | `B/reports/hparam/selection.md` 10579 · `lr/selection.json` 807 · `lr/search_log.csv` 3834 · `curves/lr/lr02.csv` 16263 · `selection_stability.json` 29525 · `selection_stability.csv` 2328 · `lr/split.json` 12870 · `B/configs/hparam.json` 1906 · `B/ml/supervised.py` 5671 |
| E03 | `B/reports/hparam/kmeans/selected.json` 2024 · `search_log.csv` 2274 · `summary_by_k.csv` 481 · `curves/kmeans/km00.csv` 60（共 30 个 km*.csv） · `B/ml/cluster.py` 2192 |
| E04 | `B/reports/rec/comparison.md` 1752 · `eval_summary.json` 5536 · `per_user.csv` 84798 · `original/recommend_original.py` 4800 · `B/configs/rec_protocol.json` 3842 · `B/ml/recommend.py` 5021 |
| E05 | `B/reports/rec/variants/summary.md` 4882 · `details.json` 2529 · `per_user.csv` 155242 · `B/reports/rec/logs/f07_prefix_fail.txt` 1904 · `f07_postfix_pass.txt` 482 · `B/tests/test_recommendation.py` 6743 |
| E06 | `B/reports/llm/day-03/summary.md` 3604 · `summary.json` 9125 · `per_sample.csv` 39322 · `per_sample.json` 184977 · `run-log.txt` 407 · `run-metadata.json` 2024 · `reports/day-01/d2-audit-sample-ids.json` 4111 |
| E07 | `B/reports/llm/day-02/README.md` 4296 · `samples.json` 6258 · `unittest.log` 1370 · `f08-evidence-check.json` 1106 |
| E08 | `B/tests/test_app_integration.py` 11628 · `reports/day-04/app/README.md` 2845 · `reports/day-04/app/unittest.log` 8808 |
| E08b | `reports/day-04/app/http-smoke.md` 5284 · `http-smoke.json` 14395 · `n04-http.json` 7045 · `server-log.jsonl` 1419 · `screenshot-blocked.md` 2200 |
| E09 | `B/reports/perf/protocol.md` 16890 · `requests.json` 41433 · `MANIFEST.json` 1954 · `single_response_sample.json` 42692 · `batch_response_sample.json` 100765 |
| E10 | `B/reports/perf/p95.md` 3958 · `p95.json` 53794 · `reports/day-04/app/p95-recompute-check.json` 3126 · `reports/day-04/app/recompute_p95.py` 19038 |
| E11 | `A/reports/perf/raw/same_semantic.json` 765 · `A/reports/perf/raw/self_check.json` 1712 · `A/reports/perf/raw/run-metadata.json` 24703 · `A/reports/perf/raw/{day4-opt-off,day4-opt-on}/c*_r*.jsonl`（各 9 个，合计 18 个 / 2,676,584 B） |

辅证也已核（全部存在）：`B/docs/{architecture,api,schema,baseline-audit,data_sheet,defect_ledger,evidence_index,实验任务书}.md`、`reports/day-01..04/verification-report.md`、`reports/day-04/{README.md,ml-core-contract.md,commit-plan.md,checks/day4_check_result.json}`、`B/reports/{rec/protocol.md,rec/split_check.json,rec/README.md,hparam/README.md,perf/README.md,llm/day-03/README.md}`、`B/reports/label_agreement/{blocked.md,label_agreement.json,data_quality_profile.json}`、`campus_llm_app/ml/recommend.py`、`B/data_variants/context_evening.csv`、`reports/day-05/{commit-history.md,precondition-check.json,task-assignment.md}`。

### C.2 需要注意的 5 个「不是缺失、但别用错」的点

| # | 现象 | 怎么处理 |
| ---: | --- | --- |
| 1 | `B/docs/screenshots/` **不存在**（任务书 M5 要求「界面截图存 `docs/screenshots/`」） | 截图阻塞（`reports/day-04/app/screenshot-blocked.md`）；报告写「未获取」，人工补拍后再建目录，别造假图 |
| 2 | `reports/llm/day-03/run-metadata.json` 记录的 `llm_client.py` sha 是 Day3 版 `7f4b68…`，当前 B 是 `de7bd19a…`（含 N01/N04） | 报告注明「复跑时代码版本更新，指标不变」（§D 已实测一致） |
| 3 | `reports/llm/day-02/unittest.log` 是 Day2 的 13 tests 日志；当前 `test_audit` 15 tests | 报告引用 Day2 证据时写「Day2 13 tests；Day4 扩到 15 tests」 |
| 4 | `B/reports/perf/sanity/**` 是**非正式** sanity（G1/G2 各 240 行），不是 4.4 数据 | 只在「连通性」处引用；4.4 一律用 `reports/perf/p95.*`（**round5**） |
| 5 | `ai_last_work-A/reports/` 下**没有** `day-04/` 目录（采样脚本在**根** `reports/day-04/sampling/run_sampling.py`） | 复现采样时 cwd 用工作区根，不是 A 目录 |

### C.3 一条命令自查（人工复核用）

```powershell
cd E:\pyproject\ai_last_work
# 逐个检查 E01–E11 证据是否存在（PowerShell）
$paths = @(
  'ai_last_work-B\docs\data_sheet.md','reports\day-01\data-snapshot.json',
  'ai_last_work-B\reports\hparam\selection.md','ai_last_work-B\reports\hparam\lr\search_log.csv',
  'ai_last_work-B\reports\hparam\kmeans\summary_by_k.csv','ai_last_work-B\reports\rec\eval_summary.json',
  'ai_last_work-B\reports\rec\variants\summary.md','ai_last_work-B\reports\llm\day-03\summary.json',
  'ai_last_work-B\reports\llm\day-02\samples.json','reports\day-04\app\unittest.log',
  'reports\day-04\app\n04-http.json','ai_last_work-B\reports\perf\requests.json',
  'ai_last_work-B\reports\perf\p95.json','ai_last_work-A\reports\perf\raw\same_semantic.json')
$paths | ForEach-Object { "{0}  {1}" -f (Test-Path $_), $_ }
```

---

## D. 5.2 数字核对（E06–E11 为主，本次实测）

环境：`E:\pyproject\ai_last_work\.venv\Scripts\python.exe`（Python 3.9.9 / NumPy 2.0.2）、`LLM_BACKEND=mock`、cwd=`ai_last_work-B`（`feat/app` @ `97201aa`，起手 clean；本次只写 `reports/day-05/**`，未改源码）。所有命令 exit 0。

| E | 核对对象 | 实测命令（cwd=B） | 实测结果 | 结论 |
| --- | --- | --- | --- | --- |
| E06 | 审核 200 条复测 | `python scripts\eval_audit.py --data data --sample ..\reports\day-01\d2-audit-sample-ids.json --out <TEMP>\replay-audit` | 0.21 s；末行 `{"accuracy":[0.825,0.825],"macro_f1":[0.8091,0.8091],"trigger_strict":[64,96],"n":200}`；`classification`/`original`/`comparison` 与归档 `reports/llm/day-03/summary.json` **逐项相等** | **一致**（差异仅 `elapsed_sec`、路径、`day2.source_sha256`） |
| E07 | 审核契约 7 字段/重试/降级 | `python -m unittest tests.test_audit -v` | `Ran 15 tests in 0.009s` → `OK` | **一致**（Day2 为 13，Day4 扩到 15） |
| E08 | 应用集成 + 全套 | `python -m unittest discover -s tests -v` | `Ran 77 tests in 0.398s` → `OK`（app_integration 9 / audit 15 / recommend_service 27 / hparam 17 / recommendation 9） | **一致**（归档 Day4 为 77 tests 0.495 s） |
| E08b | N04 后 HTTP 证据 | 读 `reports/day-04/app/n04-http.json` | `all_http_200_except_expected=true`；S04 `all_reason_clean_n04=true`；S08 `new_reason_clean_n04=true`；样例 sha single `a907fc79…` / batch `707e5d2a…` 与当前文件一致 | **一致** |
| E09 | 请求集与协议 | `Get-FileHash reports\perf\requests.json`；读字段 | sha `3c2a16dd68dd3b93a3705c063a840a7faff6f1cc20ae04c4eb1a9c35103acc2d`；`request_count=240`、`warmup_requests=20`、`measure_users=40`、`blocks=6`、`unique_keys=40` | **一致** |
| E10 | round5 P95 复算 | `python reports\day-04\app\recompute_p95.py` | exit 0；`validation.all_expected=true`（18 files / 4320 rows / error 0 / http200 4320）；`ml_summary_check.match=true`；P95 = 26.275/32.469/42.721 → 27.017/31.166/39.059（与 `p95.md` 一致） | **一致** |
| E11 | same-semantic | 同上复算输出 | `240/240` requests、`2160/2160` paired rows、`all_equal=true` | **一致** |

补充（本次额外实测，供答辩现场备用）：
- **E04 复跑**（`python scripts\eval_recommend.py --data data --out <TEMP>\replay-rec`）：exit 0、6.4 s；ItemKNN/MF/SocialMF `0.215312 / 0.178125 / 0.142187`，cold20 `0.045 / 0.02 / 0.01`，5 变体 `0.142187 / 0.195 / 0.178125 / 0.195937 / 0.196563` —— 与 `reports/rec/eval_summary.json` 一致（差异仅 `generated_at`、路径、`sec` 计时）。
- **降级路径实测**（`LLM_BACKEND=local LLM_BASE_URL=http://127.0.0.1:9/v1`）：`moderate()` 约 6.17 s 返回 `{"status":"degraded","attempts":3,"error":"transport_error","label":"normal","confidence":0.62,"evidence":"","evidence_span":null}`，`published` 判定为 false —— 可用于视频镜头 7 的真实演示。

**未由 APP 复跑**：E01（数据快照，A 的 5.1 clean-run 已复核 `snapshot_match=true`）、E02（LR 搜索，A 的 `11-replay-E02-search-lr.stdout.txt` 已复跑）、E03（K-Means 搜索）、E05（5 变体，已随 E04 复跑覆盖）。

---

## E. 本文对应的阻塞与待办（与汇总版 §6 一致，仅列与本文相关项）

| # | 项 | 状态 | 与本文的关系 |
| ---: | --- | --- | --- |
| 1 | 四区截图 / 录屏 | **阻塞**（沙箱） | §A §7 的截图、§B 全部镜头需人工录制 |
| 2 | 真实外部 LLM | **未验证** | §B 镜头 7 用不可达后端演示降级，不等于真实模型已验证 |
| 3 | docx→PDF | **环境限制**（无 LibreOffice；Word COM 在沙箱内失败/挂起） | §A 的 PDF 需人工在桌面导出 |
| 4 | 提交数 28/40 | **不足** | §A §10 必须如实写差距 |
| 5 | `docs/screenshots/` 不存在 | **待补** | §C.2 第 1 条 |

---

编制说明：本文由 Application Engineer 于 2026-12-20 编写；§C 的 61 条路径为逐个 `Test-Path`/`isfile` 实测，§D 的 7 条核对为本次真实复跑（命令、耗时、输出均取自实际执行）。未生成 PDF/PPT/视频，未伪造任何截图。
