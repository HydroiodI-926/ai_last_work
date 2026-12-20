# Day 5 交接文档：剩余交付物的要求与做法

日期：2026-12-20 · 编制：主 Agent（浮浮酱）+ Application Engineer
状态：**四项交付物均未由 Agent 制作**。用户明确指示「交付任务做不了就不要做，写一份交接文档详细写明有哪些要求即可」；**答辩 PPT 由用户另外制作，本文只提供逐页内容**。
本文档面向**人类 A/B**，说明还剩什么、每项要求是什么、素材在哪、建议怎么做、怎么算合格。

> **配套文档（必读）**：`reports/day-05/handover-writing-guide.md`（Application Engineer 编写）——本文的**补充卷**，给出：
> - §A 报告 PDF **逐节写作指引**（页数预算 20–21 页、每节必配图/必含表、排版硬规则、**每节扣分点**、3 条最易丢分写法）
> - §B 视频**分镜脚本**（8 镜头 × 时长合计 4:00、**逐镜旁白草稿可直接照读**、录制参数、现场可控性提示）
> - §C **素材可用性核查**（E01–E11 的 61 条路径逐个实测：**61/61 存在可读、缺失 0**；14 个关键 JSON 14/14 可解析；另列 5 个「不是缺失但别用错」的点）
> - §D **5.2 数字核对实测**（E06–E11 逐条命令/耗时/结果；另含 E04 复跑与降级路径实测 `status=degraded, attempts=3, error=transport_error`）
>
> 本文给「要求 + 大纲 + 素材索引 + PPT 逐页内容」，补充卷给「怎么写 / 怎么录 / 素材是否可用 / 数字实测」。

---

## 0. 一句话总结

| 交付物 | 状态 | 谁来做 | 预估工作量 |
| --- | --- | --- | --- |
| ① 源码仓库地址（含历史） | 仓库已就绪，**PR #8/#9 待合并**；提交数 28/40 | 人工（GitHub 操作） | 10 分钟 |
| ② 实验报告 PDF（含分工与贡献占比） | **未制作** | 人工（Word/WPS/Typora） | 4–6 小时 |
| ③ 3–5 分钟演示视频 | **未制作**（沙箱无法录屏） | 人工（本机浏览器录屏） | 1–2 小时 |
| ④ 答辩 PPT | **用户自行制作**（本文只提供逐页内容） | 人工（PowerPoint/WPS） | 2–3 小时 |
| 附：两处现场复现命令 | **已整理**（见 §5） | 直接使用 | 0 |

> 配套：`reports/day-05/handover-writing-guide.md`（写作/分镜/素材核查/数字核对细化）

---

## 1. 交付物①：源码仓库地址（含历史）

### 1.1 要求

| 项 | 要求 | 来源 |
| --- | --- | --- |
| 仓库地址 | 可公开访问的 Git 仓库 | `tasks/day-05.md:31` |
| 历史 | 保留双方真实工作产生的分支、有效提交信息 | `tasks/README.md:87` |
| 提交数 | **至少 40 次两人账号交错提交** | `tasks/README.md:87`、`agent_team/提交与验收分工.md:11` |
| 账号 | 两个不同账号（`HydroiodI-926` / `CooperseaMeteor`） | 实际历史 |
| 分支 | 保留 feat 分支（不删） | `tasks/README.md:87` |

### 1.2 当前状态

- **仓库地址**：`https://github.com/HydroiodI-926/ai_last_work` ✅
- **分支**：`main`、`feat/ml`、`feat/app`、`chore/gitignore`、`revert-3-feat/app`、`revert-4-revert-3-feat/app` ✅
- **PR**：#1–#7 已合并；**#8（feat/ml）、#9（feat/app）待合并** ⚠️
- **提交数**：非 merge 真实提交 **28**；合并 PR #8/#9 后含 merge 总提交约 **37** → **差 3 次（含 merge）/ 12 次（非 merge）** ⚠️
- 详细统计见 `reports/day-05/commit-history.md`

### 1.3 待办

1. 在 GitHub 合并 PR #8、#9（都选 **Create a merge commit**，不要 Squash）
2. 合并后核对：`git log --format='%h %an %s' origin/main -20`、`git shortlog -sn origin/main`
3. **补齐到 40 次**：Day 5 的真实工作（干净复跑日志、数字核对表、交接文档、复现记录）可按小提交补 6–12 次，**不得空提交凑数**
4. 提交信息规范：`dayN(ml):` / `dayN(app):` 前缀 + 要点列表（已有 21/21 合规）

### 1.4 验收要点

- 仓库可克隆、`main` 含全部代码
- 两个账号的提交在时间上交错（不是一边倒）
- 提交信息能看出做了什么（不是 `update`、`fix` 这类空泛描述）

---

## 2. 交付物②：实验报告 PDF（含分工与贡献占比）

### 2.1 要求

| 项 | 要求 | 来源 |
| --- | --- | --- |
| 格式 | PDF，可打开 | `tasks/day-05.md:31,37` |
| 必须覆盖 | 架构与接口、数据一致性、算法实验、审核与解释、P95、缺陷修正、**分工与贡献占比** | `tasks/day-05.md:25` |
| 数字 | 每个数字可追到实际输出；**三列分开**（任务书参考值 / 随包报告值 / 本轮实测） | `tasks/day-05.md:36`、`AGENTS.md` 第 4 条 |
| 未通过项 | 明确可定位 | `tasks/day-05.md:35` |
| 建议页数 | ≥ 12 页（无硬性规定，但要覆盖全部章节） | 主 Agent 建议 |

### 2.2 写作大纲（12 节，直接照写）

每节给出「素材路径 + 关键数字」。

#### §1 项目概述与目标
- 素材：`tasks/README.md` §1、`docs/architecture.md`
- 要点：M1 超参验证 / M2 推荐复现与改进 / M3 审核改造 / M4 性能优化 / M5 可解释性
- 五天节奏：Day1 基线审计 → Day2 搜索与审核 → Day3 选参与复测 → Day4 集成与 P95 → Day5 交付

#### §2 架构与接口
- 素材：`docs/architecture.md`、`docs/api.md`（§1 现状 + §3.1–3.6 冻结契约）、`ai_last_work-A/ml/recommend_service.py`
- 要点：
  - 6 个端点：`GET /`、`POST /api/login`、`POST /api/publish`、`GET /api/recommend`、`GET /api/audit`、`GET /api/stats`，加 **Day4 新增** `POST /api/recommend/batch`
  - `RecommendService` 契约：`recommend(user_id,k,timing)` / `recommend_batch(requests)` / `add_item(title)`
  - 缓存 key `f"{content_version}:{user_id}:{k}"`
  - 审核 audit-result v1 **七字段**：`label/confidence/evidence/evidence_span/status/attempts/error`
  - 可解释 `reason_basis` 字段（§3.4）

#### §3 数据说明与一致性
- 素材：`docs/data_sheet.md`、`reports/day-01/data-snapshot.json`
- 关键数字：
  - `snapshot_id = b30d662739767d54ac9ee397b3cb4128875516d361695f4a68c1570757fcc86b`
  - 320 用户 / 60 内容 / 5290 交互 / 971 社交边 / 900 文本 / 5290 context 行
  - D1–D4 对齐：context 与 interactions **5290/5290 逐行一致**
  - F01–F04 实测：冷启动原始 10/320、训练集 20/320；`label_source` groupB 76（8.44%）；`is_weekend` 实为 `hour>=18`（1333 vs 真实周末 1481）；文本特征是**字符计数**非词袋

#### §4 算法实验 M1：超参搜索
- 素材：`reports/hparam/selection.md`、`reports/hparam/lr/search_log.csv`、`reports/hparam/kmeans/summary_by_k.csv`、`reports/hparam/curves/**`
- 关键数字：
  - **LR 选 `lr02`**：`l2=0.0001, lr=0.1, epochs=400`；`val_macro_f1 = 0.917762`、`val_loss = 0.310311`、`val_accuracy = 0.925926`
  - 30 个组合全 ok；最高 `val_macro_f1` 有 **20 个并列** → tie-break 取 `val_loss` 最小 → lr02
  - **封存 test 只评 1 次**：`accuracy 0.911111 / macro_f1 0.899862 / loss 0.391781`（`evaluated_times=1`）
  - **K-Means `k=2`**：5 种子 mean silhouette **0.143347**，std 6.2e-05，mean_inertia 205.13，mean_n_iter 6.2
  - 跨种子稳定性（5 个 validation seed 20261217–21）：lr02 mean 0.920432 / std 0.009813，winner lr02×4/5；k=2 5/5
- 三列对照：任务书 KNN k=3 0.9055 / 随包 LR 0.8999 / 本轮 GaussianNB 0.8999

#### §5 算法实验 M2：推荐复现与改进
- 素材：`reports/rec/comparison.md`、`reports/rec/eval_summary.json`、`reports/rec/variants/summary.md`
- 关键数字（**三列必须分开**）：

| 指标 | 任务书 | 随包报告 | 本轮实测 |
| --- | ---: | ---: | ---: |
| ItemKNN P@10 | 0.2153 | 0.2153 | **0.215312** |
| MF P@10 | 0.1709 | 0.1659 | **0.178125** |
| SocialMF P@10 | 0.1528 | 0.1569 | **0.142187** |
| ItemKNN 冷启动 (20×10) | 0.045 | 0.045 | **0.045** |
| SocialMF 冷启动 (20×10) | 0.01 | 0.01 | **0.01** |

- 分母必须列：320×10（整体）/ 317×10（有测试正例）/ 20×10（冷启动）/ 17×10（冷启有正例）
- **F07 修复**：SocialMF 社交项符号反了（`+=` → `-=`），双用户距离 `0.2030086831 → 原版 0.2054520956 → 修后 0.2005798872`
- 5 个变体：original .142187 / fix_social **.195** / alpha0 .178125（=MF）/ cold_neighbor_score_avg .195937 / cold_group_category_prior .196563
- 先红后绿：修复前 2 FAIL → 修复后 9 tests OK

#### §6 审核 M3：契约、重试与复测
- 素材：`reports/llm/day-02/README.md`、`reports/llm/day-03/summary.md`、`reports/llm/day-03/per_sample.csv`
- 关键数字（固定 200 条，`ids_sha256 = 7ac53242…`）：
  - Accuracy **0.825**、Macro-F1 **0.8091**（原版与 Day2 相同）
  - 证据原文子串 **96/200**（两版相同）
  - **触发相关 strict：64/96 → 96/96**（union 77/96 → 96/96）
  - 空证据 104/200（= 预测 normal 数）；无效证据 0/200
  - degraded：Day2 **0/200**；**原版无 `status` 字段 → NA**（不能写 0）
- F08 修复：证据覆盖触发词、有界重试 3 次、7 类 error 码、离线降级

#### §7 可解释性 M5：reason_basis 与 N04
- 素材：`ai_last_work-A/ml/recommend_service.py`、`reports/perf/single_response_sample.json`、`reports/day-04/ml-core-contract.md`
- 要点：
  - 每项带 `reason_basis`（≥1 条），字段：`type/source_item_id/source_title/similarity/contribution`
  - `source_item_id` 必须是该用户真实交互过的（`R[i,source]==1`）
  - `contribution` 求和 == 未舍入 `score`（**float64 精确累加，max diff 0.0**）
  - 动态项走 `new_item_fallback`：`fallback_rule="new_item_priority"`、`fallback_score=round(max base score+1.0,4)`
- **可核验示例**（u0025 首条）：
  ```
  内容7 / 社团活动 / 分数 13.5374
  你互动过的《内容2》等 28 条历史内容与《内容7》相似（最高相似度 0.6466），因此为你推荐。
  ↳ i0002 内容2 · similarity 0.6466 · contribution 0.6466348767280579
  ```
- **N04 修复**：原 `因为你关注…支持这条推荐。，所以为你推荐。` 病句 → 5 种冻结文案 + `explain` 恒等

#### §8 性能 M4：P95 对照
- 素材：`reports/perf/p95.md`、`reports/perf/p95.json`、`ai_last_work-A/reports/perf/raw/**`、`reports/perf/protocol.md`
- 协议：240 请求/档（40 measure users × k=10，block0 冷 + block1–5 重复）、warmup 20 丢弃、并发 [1,4,8]、每档 repeat 3、18 run × 240 = **4320 行**
- **round5 P95（唯一有效；round4 已作废，见 `reports/day-05/p95-round-correction.md`）**：

| 并发 | G1 优化关 | G2 优化开 | speedup |
| ---: | ---: | ---: | ---: |
| 1 | 26.275 | 27.017 | **−2.8%** |
| 4 | 32.469 | 31.166 | **+4.0%** |
| 8 | 42.721 | 39.059 | **+8.6%** |

- server P95：**1.573/11.244/12.741 → 1.522/1.827/1.937** ms
- p50（client）：**4.085/13.337/24.847 → 4.524/10.680/23.015** ms
- **same-semantic 240/240（2160/2160 paired）**
- 阶段分解（c8，G1 → G2）：score **12.200 → 0.006**、rank 0.083 → 0.086、reason **0.461 → 0.373**、serialize 0.520 → **0.653**、other **0.080 → 1.127**
  - 注：G2 命中行的 `stage_other` 明显偏高（c1 0.880 / c4 1.117 / c8 1.127 ms vs G1 0.08–0.11），因为缓存命中时的 `deepcopy`（约 0.5 ms/次）计入了 other 而非 cache；**端到端 P95 不受影响**，但「命中几乎零成本」的说法不成立，需在报告里如实说明
- **禁止**：用教师原版 G0 算优化收益（语义不同）；**round1–4 的 P95 已作废不得引用**，唯一有效为 round5

#### §9 缺陷修正
- 素材：`ai_last_work-B/docs/defect_ledger.md`
- F01–F10 状态表 + N01–N04：
  - F05/F06/F07/F08 **已修复·已独立验证**
  - F09/F10 **已修复·待人工审核**
  - F01–F04 **已核实·已说明**（原数据不改，双口径写清）
  - N01 顶层 JSON 数组 → `invalid_json`
  - N02 float32 row-dot 1ulp → G2 缓存整张矩阵
  - N03 float32 累加超 1e-6 → float64（max diff 0.0）
  - N04 推荐理由病句 → 5 种冻结文案 + explain 恒等

#### §10 分工与贡献占比
- 素材：`reports/day-05/commit-history.md`、各日 receipt
- 建议按**实际提交数 + 工作量**给：
  - A（`HydroiodI-926`）：数据、LR/K-Means 搜索、推荐算法、F05/F06/F07、RecommendService、4.4 采样 —— 非 merge 提交 16
  - B（`CooperseaMeteor`）：审核契约、F08、UI、F10、bench、台账/索引、文档 —— 非 merge 提交 12
  - 建议比例 **A 55% / B 45%**（可按实际调整，需说明依据）
- **必须写清**：AI 辅助的范围（Agent 执行 + 人工审核提交）

#### §11 复现指南
- 见本文 §5「两处现场复现命令」+ `reports/day-05/replay-commands.md`
- 环境：Python 3.9.9、NumPy 2.0.2、`LLM_BACKEND=mock`、`OPENBLAS_NUM_THREADS=1`
- 种子：数据 20260101 / 分类 split 7 / validation 20261217 / 稳定性 20261218–21 / K-Means 42–46 / 推荐留出 42 / MF 42

#### §12 局限与未验证
- 四区浏览器截图/录屏：**沙箱阻塞**（`reports/day-04/app/screenshot-blocked.md`）
- 真实外部 LLM 后端：**未验证**（全程 mock）
- 语义相关性（发布文本→相关内容）：**未实现**（`items.csv` 无正文是数据限制）
- 提交数 28/40
- 轮间绝对值逐轮下降（round3 126.343 → round4 63.370 → round5 42.721，G1 c8）：未归因，不跨轮比较

### 2.3 可复用素材索引

| 文件 | 内容 | 用在报告哪节 |
| --- | --- | --- |
| `docs/architecture.md` | 模块与依赖 | §2 |
| `docs/api.md` | 端点 + 冻结契约 §3.1–3.6 | §2、§6、§7 |
| `docs/data_sheet.md` | 数据说明、F01–F04 | §3 |
| `docs/schema.md` | 字段与主键 | §3 |
| `reports/day-01/data-snapshot.json` | snapshot_id、六份 CSV sha | §3 |
| `reports/hparam/selection.md` | 选参依据、跨种子 | §4 |
| `reports/hparam/curves/lr/*.csv` | 400 epoch 收敛曲线 | §4（图） |
| `reports/hparam/curves/kmeans/*.csv` | K-Means 迭代 | §4（图） |
| `reports/rec/comparison.md` | 三列 P@10 对照 | §5 |
| `reports/rec/eval_summary.json` | 逐用户、分母、冷启动 | §5 |
| `reports/rec/variants/summary.md` | 5 变体对照 | §5 |
| `reports/llm/day-02/README.md` | 七字段契约与重试 | §6 |
| `reports/llm/day-03/summary.md` | 200 条复测指标 | §6 |
| `reports/llm/day-03/per_sample.csv` | 逐样本明细 | §6（附表） |
| `reports/day-04/ml-core-contract.md` | RecommendService 契约、float64、N04 | §2、§7 |
| `reports/perf/protocol.md` | 测量协议 | §8 |
| `reports/perf/p95.md` | **round5** P95 表 | §8 |
| `reports/perf/p95.json` | 全量分位数 | §8 |
| `ai_last_work-A/reports/perf/raw/**` | 4320 行原始时延 | §8（复算） |
| `ai_last_work-B/docs/defect_ledger.md` | F01–F10 + N01–N04 | §9 |
| `ai_last_work-B/docs/evidence_index.md` | E01–E11 六要素 | 全文引用 |
| `reports/day-05/commit-history.md` | 提交统计 | §10 |
| `reports/day-0{1..4}/*.md` | 各日验收报告 | 全文引用 |

### 2.4 建议做法

1. 用 **Typora / VS Code + Markdown** 写（比 Word 快），或直接 Word/WPS
2. 图片：`reports/hparam/curves/**` 的 CSV 用 Excel 画折线；P95 表直接贴 Markdown 表格
3. 导出 PDF：Word/WPS「另存为 PDF」；Markdown 用 Typora「导出 PDF」或 VS Code + Markdown PDF 插件
4. **本机没有 LibreOffice**，不要指望命令行转 PDF

### 2.5 验收要点

- PDF 可打开、≥12 页
- 12 节齐全（尤其 §10 分工与贡献占比）
- 每个数字能追到 §2.3 的文件
- 三列数字不混写
- 未验证项明确标注

---

## 3. 交付物③：3–5 分钟演示视频

### 3.1 要求

| 项 | 要求 | 来源 |
| --- | --- | --- |
| 时长 | **3–5 分钟** | `tasks/day-05.md:31,37` |
| 内容 | 四区演示 + **异常降级** | `tasks/day-05.md:26` |
| 版本 | 对应最终交付版本 | `tasks/day-05.md:37` |

### 3.2 必须展示的内容（按顺序）

1. **启动**：`LLM_BACKEND=mock python app/main.py` → 打开 `http://127.0.0.1:8000`
2. **身份区**：输入 `u0025` → 点「进入社群」→ 显示「当前：用户0025」
3. **发布区（正常）**：输入「今晚七点图书馆自习，有人一起吗」→ 显示审核七字段（`normal` / 置信度 / 证据 / `evidence_span` / `status:ok` / `attempts:1` / `error:无`）+ **已发布**
4. **推荐流**：自动刷新 → 第一条是刚发布的内容（真实文字），带 `↳ 回退 new_item_priority · fallback_score 14.5374`；其余卡片显示 `↳ i0002 内容2 · similarity 0.6466 · contribution …`
5. **审核记录区**：表格含内容/标签/置信度/证据/证据位置/状态/尝试/错误/发布
6. **异常降级**：发布一条触发拦截的文本（如「校园代写作业加微信，一篇80」）→ 显示 `ad` / 已拦截；**或**用 `LLM_BACKEND` 指向不可达后端演示 `status=degraded → published:false`
7. **收尾**：`/api/stats` 显示 `content_version`、`cache_size`

### 3.3 阻塞说明（重要）

**Agent 无法录制**：本会话 Windows 沙箱拒绝 BrowserSkill daemon（Job Object breakaway）与 Chrome headless（`platform_channel.cc:112 ... 拒绝访问 (0x5)`），APP 与 V 各自独立尝试均失败，详见 `reports/day-04/app/screenshot-blocked.md`。

**人工录制建议**：
- Windows 自带 **Xbox Game Bar**（`Win+G`）录屏，或用 **OBS Studio**、**ShareX**
- 分辨率 1920×1080，帧率 30fps，格式 MP4
- 讲解词可后期配音或现场解说
- 录完用 `ffprobe` 校验时长：`ffprobe -v error -show_entries format=duration -of csv=p=0 video.mp4`

### 3.4 验收要点

- 时长 3–5 分钟（`ffprobe` 可查）
- 四区 + 异常降级都出现
- 推荐理由的 `reason_basis` 清晰可读
- 视频内容与最终代码版本一致

---

## 4. 交付物④：答辩 PPT（**用户自行制作；本文只提供内容**）

> 用户明确指示：PPT 由本人另外制作。本节只给**每页要写什么内容**，不涉及排版、模板、生成方式。

### 4.1 要求

| 项 | 要求 | 来源 |
| --- | --- | --- |
| 内容 | 架构、数据、算法实验、审核与解释、P95、缺陷修正、分工 | `tasks/day-05.md:26` |
| 两处复现 | 给出可现场复现的**命令**及**证据路径** | `tasks/day-05.md:26` |
| 技术校验 | A 校验技术内容 | `tasks/day-05.md:26` |
| 建议页数 | ≥ 12 页 | 主 Agent 建议 |
| 评分关联 | 「报告与答辩」共 20 分，含分工贡献、现场复现、答辩表现 | 任务书 table 3 |

### 4.2 逐页内容（14 页，每页给「标题 + 要放的要点 + 数据来源」）

| 页 | 标题 | 要点（直接写进页面） | 数据来源 |
| ---: | --- | --- | --- |
| 1 | 封面 | 校园社群推荐与内容审核平台；组员 A/B 姓名；日期 2026-12-20 | — |
| 2 | 目标与范围 | M1 超参验证 / M2 推荐复现与改进 / M3 审核改造 / M4 性能优化 / M5 可解释性；五天节奏 Day1 基线→Day5 交付 | `tasks/README.md` §1、§2 |
| 3 | 系统架构 | 模块：`scripts/gen_data.py` → `ml/data.py` → `ml/{supervised,cluster,recommend,train}.py` → `app/main.py` → `app/static/index.html`；`ml/llm_client.py` 被审核与解释共用 | `docs/architecture.md` |
| 4 | 接口契约 | 6 个基线端点 + Day4 新增 `POST /api/recommend/batch`；审核 `audit-result` **七字段**（label/confidence/evidence/evidence_span/status/attempts/error）；推荐 `reason_basis` 字段表；缓存 key `content_version:user_id:k` | `docs/api.md` §3.1–3.6 |
| 5 | 数据与一致性 | 320 用户 / 60 内容 / 5290 交互 / 971 社交边 / 900 文本 / 5290 context；`snapshot_id = b30d6627…c86b`；D1–D4 逐行对齐 5290/5290；F01–F04 四个实测差异 | `docs/data_sheet.md`、`reports/day-01/data-snapshot.json` |
| 6 | M1 超参搜索 | LR 选 `lr02`（l2=1e-4, lr=0.1, epochs=400）val_macro_f1 **0.917762**、val_loss 0.310311；30 组合全 ok，最高分 20 个并列→tie-break 取最小 loss；封存 test **只评 1 次** 0.899862；K-Means **k=2** silhouette **0.143347**（5 种子 std 6.2e-05）；跨种子 lr02 mean 0.920432 winner 4/5 | `reports/hparam/selection.md`、`reports/hparam/curves/**` |
| 7 | M2 推荐复现 | 三列对照表（任务书/随包/实测）：ItemKNN 0.2153/0.2153/**0.215312**；MF 0.1709/0.1659/**0.178125**；SocialMF 0.1528/0.1569/**0.142187**；冷启 0.045/0.02/0.01；分母四列（320×10 / 317×10 / 20×10 / 17×10）；**F07** 社交项符号反了，双用户距离 0.20301→原版 0.20545→修后 0.20058；5 变体：.142187/.195/.178125/.195937/.196563 | `reports/rec/comparison.md`、`reports/rec/variants/summary.md` |
| 8 | M3 审核改造 | 七字段契约；有界重试最多 3 次；7 类 error 码；离线降级 `status=degraded`；200 条固定样本（`ids_sha256 7ac53242…`）：Accuracy **0.825**、Macro-F1 **0.8091**、证据原文子串 96/200、**触发相关 strict 64/96 → 96/96**、空证据 104/200、无效 0、degraded Day2 0/200（原版无 status → NA） | `reports/llm/day-02/README.md`、`reports/llm/day-03/summary.md` |
| 9 | M5 可解释性 | 每条推荐带 `reason_basis`（type/source_item_id/source_title/similarity/contribution）；source 必须是真实交互过的；contribution 求和 == 未舍入 score（float64，max diff **0.0**）；示例：`内容7 13.5374 ← 你互动过的《内容2》等 28 条…（最高相似度 0.6466）`；**N04** 修复病句（原 `…支持这条推荐。，所以为你推荐。`） | `reports/day-04/ml-core-contract.md`、`reports/perf/single_response_sample.json` |
| 10 | M4 性能 | 协议：240 请求/档、warmup 20 丢弃、并发 [1,4,8]、repeat 3、18 run×240=**4320 行**；**round5** client P95：G1 **26.275/32.469/42.721** → G2 **27.017/31.166/39.059** ms（**−2.8%/+4.0%/+8.6%**）；server P95 1.573/11.244/12.741→1.522/1.827/1.937；p50 4.085/13.337/24.847→4.524/10.680/23.015；**same-semantic 240/240** | `reports/perf/p95.md`、`reports/perf/protocol.md` |
| 11 | 缺陷修正 | F01–F04 已核实已说明；F05/F06/F07/F08 已修复已独立验证；F09/F10 已修复待人工审核；N01 JSON 数组→invalid_json；N02 float32 1ulp→缓存整张矩阵；N03 float32 累加超 1e-6→float64；N04 理由病句→5 种冻结文案 | `docs/defect_ledger.md` |
| 12 | 分工与贡献 | A（HydroiodI-926）：数据、LR/K-Means、推荐算法、F05–F07、RecommendService、4.4 采样，非 merge 提交 **16**；B（CooperseaMeteor）：审核契约、F08、UI、F10、bench、台账/索引，非 merge 提交 **12**；建议 A 55% / B 45%（可按实际调，需说明依据）；AI 辅助范围如实写 | `reports/day-05/commit-history.md` |
| 13 | 现场复现 | 两处命令 + 证据路径（见本文 §5）：① `eval_recommend.py` 复跑 P@10 ② `eval_audit.py` 复算 200 条；备选 ③ `recompute_p95.py` 从 raw 复算 ④ `http_smoke.py` 四区 | 本文 §5 |
| 14 | 局限与 Q&A | 截图/录屏沙箱阻塞；真实 LLM 未验证；语义相关性未实现；提交数 28/40；轮间绝对值下降未归因（只做轮内比较） | 本文 §2.2 §12、§6 |

### 4.3 Q&A 预案（每问给「一句话答 + 证据位置」）

| 可能的提问 | 建议回答 | 证据 |
| --- | --- | --- |
| MF/SocialMF 为什么和任务书不一致？ | 三列分开列；差异来自原版实现（F07 符号错误等），已用 5 个受控变体隔离；不把推测写成结论 | `reports/rec/variants/summary.md` |
| 为什么全程 mock？ | 环境无 GPU/外网，mock 是课程允许的离线后端；真实后端未验证已在报告明写 | `reports/day-04/README.md` §6.2 |
| 冷启动 0.01 怎么复现？ | `eval_summary.baselines_original.socialmf.cold_p_at_10_20 = 0.01`（hits 2 / 20×10） | `reports/rec/eval_summary.json` |
| P95 为什么 c1 只提升 0.6%？ | 单并发下每个请求都要完整计算，缓存只能省重复请求；c4/c8 才体现收益；只做轮内 G1 vs G2 比较 | `reports/perf/p95.md` |
| 为什么每轮 P95 都在降？ | 不归因（采样时机器负载不同）；只报 round5 实测，round1–4 已作废 | `reports/day-05/p95-round-correction.md` |
| 提交数够 40 吗？ | 如实：非 merge 28，合并 PR #8/#9 后含 merge 约 37，仍在补 | `reports/day-05/commit-history.md` |
| 推荐是「语义相关」吗？ | 不是。ItemKNN 是**协同过滤**（用户共同交互），不是文本语义；`items.csv` 无正文是数据限制 | 本文 §6 #3 |
| 为什么改 float64？ | float32 累加使 contribution 求和与 score 差 2.6e-6，超出 §3.4 的 1e-6 容差；改 float64 后 max diff 0.0 | `reports/day-04/ml-core-contract.md` |

---

## 5. 两处现场复现命令（可直接执行）

### 复现一：推荐 P@10（E04）

```powershell
cd E:\pyproject\ai_last_work\ai_last_work-A
E:\pyproject\ai_last_work\.venv\Scripts\python.exe scripts\eval_recommend.py --data data --out reports\rec
# 期望：ItemKNN 0.215312 / MF 0.178125 / SocialMF 0.142187；冷启动 0.045/0.02/0.01
# 证据：reports/rec/eval_summary.json → baselines_original
# 耗时：约 2 秒（ItemKNN 0.0s、MF 1.06s、SocialMF 1.2s）
```

### 复现二：审核 200 条复测（E06）

```powershell
cd E:\pyproject\ai_last_work\ai_last_work-B
E:\pyproject\ai_last_work\.venv\Scripts\python.exe scripts\eval_audit.py --data data --sample ..\reports\day-01\d2-audit-sample-ids.json --out reports\llm\day-03
# 期望：Accuracy 0.825 / Macro-F1 0.8091 / strict 触发 96/96 / 空证据 104/200
# 证据：reports/llm/day-03/summary.json
# 耗时：约 1 秒
```

### 备选：P95 从 raw 复算（E10）

```powershell
cd E:\pyproject\ai_last_work\ai_last_work-B
E:\pyproject\ai_last_work\.venv\Scripts\python.exe reports\day-04\app\recompute_p95.py
# 期望：与 reports/perf/p95.json 逐项一致（0 mismatch）
# 证据：ai_last_work-A/reports/perf/raw/**（18×240=4320 行）
```

### 备选：四区 HTTP 冒烟

```powershell
cd E:\pyproject\ai_last_work\ai_last_work-B
$env:LLM_BACKEND="mock"; E:\pyproject\ai_last_work\.venv\Scripts\python.exe app\main.py
# 另开终端：
E:\pyproject\ai_last_work\.venv\Scripts\python.exe reports\day-04\app\http_smoke.py
# 期望：15 事件全通过（预期 400/404 除外）
```

---

## 6. 阻塞与风险清单

| # | 项 | 状态 | 影响 | 处理建议 |
| ---: | --- | --- | --- | --- |
| 1 | 四区浏览器截图 / 录屏 | **阻塞** | 视频、截图证据缺失 | 人工在本机浏览器录屏（§3.3） |
| 2 | 真实外部 LLM 后端 | **未验证** | 只能用 mock 演示 | 报告明写；若有 API key 可补测 |
| 3 | 语义相关性（发布文本→相关内容） | **未实现** | 推荐依据是协同过滤非语义 | 报告 §12 说明；`items.csv` 无正文是数据限制 |
| 4 | 提交数 28 / 40 | **不足** | 课程要求 | Day5 真实工作补 6–12 次 |
| 5 | PR #8/#9 未合并 | **待办** | `main` 不含 Day4 | 人工合并（merge commit） |
| 6 | 无 LibreOffice/Word | 环境限制 | docx→pdf 需另找工具 | 用 Typora/Word/WPS 导出 |
| 7 | 轮间 P95 绝对值逐轮下降 | 观察 | 未归因 | 只做轮内 G1 vs G2 比较，不跨轮 |

---

## 7. 最终测试日志与证据索引

| 项 | 路径 |
| --- | --- |
| 全套测试（77 tests） | `reports/day-04/app/unittest.log` |
| 推荐核心测试（27 tests） | `ai_last_work-A/reports/perf/raw/day4-core/test_recommend_service_stdout.txt` |
| 证据索引 E01–E11 | `ai_last_work-B/docs/evidence_index.md` |
| 缺陷台账 F01–F10 + N01–N04 | `ai_last_work-B/docs/defect_ledger.md` |
| Day1–4 验收报告 | `reports/day-0{1..4}/verification-report.md` |
| 主 Agent 自检（PASS 99） | `reports/day-04/checks/day4_check_result.json` |

---

## 8. 附：本文档的素材核对方式

每个数字都能这样核：

```powershell
cd E:\pyproject\ai_last_work
# 1. 看证据索引，找到 E 编号
Get-Content ai_last_work-B\docs\evidence_index.md
# 2. 按 E 编号的「运行命令」列复跑
# 3. 按「原始输出位置」列打开文件比对
```

三列数字的定义见 `ai_last_work-B/docs/evidence_index.md` §0 与 `reports/day-01/README.md`。
