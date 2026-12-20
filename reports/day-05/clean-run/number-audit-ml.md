# 5.2 数字核对（ML 侧）— 对照 `docs/evidence_index.md` E01–E11

日期：2026-12-20 · 执行：ML Engineer · 候选版本：`ai_last_work-A` @ `6100f430fb73e040d6f18a1ac62ea2f4cf8729c8`（`feat/ml`）
干净副本：`C:\Users\10556\AppData\Local\Temp\dsh-uWNAqB\day5clean\A`（198 文件，无 `.git` / `__pycache__` / `reports/perf/raw` / `reports/day-05`）
环境：Python 3.9.9 · NumPy 2.0.2 · `LLM_BACKEND=mock` · `OPENBLAS_NUM_THREADS=1` · `OMP_NUM_THREADS=1`

> 结论图例：**一致** = 复跑数字与索引记录逐位相同；**一致（跨副本）** = 数字一致但原始输出在另一副本；
> **无法核对** = 本轮缺少该输出或依赖外部条件；**偏差** = 数字不同（必写原因）。

## 1. 汇总

| ID | 报告数字 | 本轮核对 | 依据 |
| --- | --- | --- | --- |
| E01 | 六份 CSV == 随包；320/60/5290/971/900 | **一致** | 干净副本重生成后 6/6 sha 与 Day1 `data-snapshot.json` 相同，`snapshot_id` 仍 `b30d6627…c86b` |
| E02 | LR `lr02` val_macro_f1 0.917762、封存 test 0.899862、`evaluated_times=1` | **一致** | 干净副本 `search_lr.py` 重跑 → `selected lr02 (l2=0.0001 lr=0.1) val_macro_f1=0.917762 test_macro_f1=0.899862` |
| E03 | K-Means k=2，mean silhouette 0.143347 | **一致** | 干净副本 `search_kmeans.py` → `best_k_by_mean_silhouette=2 mean_silhouette=0.143347` |
| E04 | ItemKNN/MF/SocialMF P@10 0.215312/0.178125/0.142187；冷启 20×10 0.045/0.02/0.01 | **一致** | 干净副本 `eval_recommend.py` 两次跑均同值；`per_user.csv` 960 行与归档逐字节相同 |
| E05 | F07 双用户 0.203008→0.205452→修后 0.200580；5 变体 .142187/.195/.178125/.195937/.196563 | **一致** | 干净副本 `eval_recommend.py` 变体输出同值；`test_recommendation.py` 9 tests OK |
| E06 | 审核 200 条：Accuracy 0.825/0.825、Macro-F1 0.8091/0.8091、子串 96/200、trigger strict 64/96→96/96、union 77/96→96/96、空证据 104 | **一致** | 干净副本 `eval_audit.py` → `{"accuracy":[0.825,0.825],"macro_f1":[0.8091,0.8091],"trigger_strict":[64,96],"n":200}`，`summary.json` 明细同值 |
| E07 | F08 七字段 / 第 12 字后证据 / 有界重试 3 次 / 7 类 error | **一致** | 干净副本 `unittest discover` 含 `test_audit.py` 13 tests 全 OK（该文件在 A 侧为只读同步副本） |
| E08 | Day4 集成：F09/reason_basis/批量/缓存/F10/N04；**77 tests OK** | **一致（跨副本）** | 集成版在 B（`feat/app` @ `97201aa`）；本轮在 B 跑 `unittest discover` → **Ran 77 tests OK**；A 副本为 66 tests（A 无 `test_app_integration.py`） |
| E08b | 四区 HTTP：发布通过 items 61/cv 1/新项 i0061；拦截 published=false；batch==single；N04 reason 无「。，」「。所以」「关注你互动过」、恰好一个「。」、含 source/title/similarity | **一致** | 本轮在 **B** 起真实 uvicorn（8011）用 urllib 走完四区：`items 61`、`content_version 1`、`rec_after[0]=i0061`、拦截 `published=false`、`batch 200`、10 条 reason 全过 N04 检查（`09-http-smoke-B-integrated.json`） |
| E09 | 请求集 240 + warmup 20、k=10、block0 40 cold + block1-5 200 hot、并发 [1,4,8]、n_effective 240 | **一致** | `reports/perf/requests.json` sha `3c2a16dd…acc2d` 未变；`request_count=240`、`warmup=20`、`concurrency_levels=[1,4,8]`、`n_effective_per_level=240`、`measure_users=40` |
| E10 | **round5** P95：G1→G2 client **26.275/32.469/42.721 → 27.017/31.166/39.059**（−2.8% / +4.0% / +8.6%）；server **1.573/11.244/12.741 → 1.522/1.827/1.937** | **一致（跨副本）** | `p95.{json,md}` 在 **B**（`reports/perf/`，已按 round5 更新）；本轮核对：A 的 `reports/perf/raw/{day4-opt-off,day4-opt-on}/summary.json`（round5）p95 逐位等于上列数字；A 侧只有 raw（18 JSONL + server_logs），无 p95 文件——见 §3 偏差说明。**round4 数字（29.948/34.728/63.370 → 29.782/29.145/45.328）已作废，见 §3-7** |
| E11 | same-semantic 240/240 requests、2160/2160 paired；**round5 唯一有效** | **一致** | A `reports/perf/raw/same_semantic.json` → `n_match=240, n_mismatch=0`；`superseded_attempt.json` 含 **round1/2/3/4 四条 VOID**；B `p95.json.same_semantic` 同值。**round1–4 已作废（N02/N03/N04/N05），round5 唯一有效；round5 与 round4 的 240 个 `response_sha256` 相同（N05 只影响不在 measure 集合的 3 个用户 u0175/u0192/u0300）** |

**11/11 条可核对项全部一致；0 处数字偏差。** 唯一需要说明的是「文件所在副本」：E08/E08b/E10 的原始输出在 B，A 侧只保留 ML 采样 raw。

## 2. 两处现场复跑（要求项）

### 2.1 E04 推荐 P@10（`eval_recommend.py`）

```powershell
cd C:\Users\10556\AppData\Local\Temp\dsh-uWNAqB\day5clean\A
..\..\..\..\..\..\  # （实际用绝对路径的 venv python）
E:\pyproject\ai_last_work\.venv\Scripts\python.exe scripts\eval_recommend.py --data data --out reports/rec
```

- 退出码 **0**，耗时 **5.4 s**（第 2 次复跑；第 1 次 6.3 s）。原始输出：`clean-run/10-replay-E04-eval-recommend.stdout.txt`、`clean-run/06-eval-recommend.stdout.txt`。
- 结果：`itemknn 0.215312 / mf 0.178125 / socialmf 0.142187`；`cold20 0.0450 / 0.0200 / 0.0100`；`cold17 0.0529 / 0.0235 / 0.0118`；split `4320/970/317/20/17`。
- 与 `reports/rec/eval_summary.json` 的 `baselines_original` 逐位相同 → **一致**。两次跑（第 1 次与复跑）之间也逐位相同。

### 2.2 E02 LR 选参（`search_lr.py`）

```powershell
E:\pyproject\ai_last_work\.venv\Scripts\python.exe scripts\search_lr.py --data data --config configs/hparam.json --out reports/hparam
```

- 退出码 **0**，耗时 **5.17 s**（第 2 次复跑；第 1 次 6.86 s）。原始输出：`clean-run/11-replay-E02-search-lr.stdout.txt`、`clean-run/04-search-lr.stdout.txt`。
- 结果：`30 combos, 30 ok, selected lr02 (l2=0.0001 lr=0.1), val_macro_f1=0.917762, test_macro_f1=0.899862` → winner 仍 **lr02**，与 `reports/hparam/lr/selection.json` 一致（含 `sealed_test.evaluated_times=1`）。
- 额外：干净副本的 `lr/search_log.csv` 30 行 × 16 个数值列与归档**逐值相同**；30 条 `curves/lr/*.csv` **逐字节相同**；`kmeans/search_log.csv` 30 行数值列相同。

## 3. 偏差与需要说明的事项（如实）

1. **副本路径偏差**：任务书写 `C:\Users\10556\AppData\Local\Temp\day5clean\A`，实际建在
   `C:\Users\10556\AppData\Local\Temp\dsh-uWNAqB\day5clean\A`。原因：`Temp\day5clean` 被沙箱拒绝
   （`PermissionError`，`New-Item` 与 `robocopy` 均失败）；`dsh-uWNAqB` 是本会话可写的 TEMP 根，仍是系统临时目录，
   **不在任何 git 工作树内**，隔离性等价。记录见 `clean-run/00-clean-copy.json`。
2. **A 副本的 `app/main.py` 是基线原版**（`R[i,j] > 0`、无 `reason_basis`/`content_version`、无 `/api/recommend/batch`）。
   所以四区对 A 只能验证「登录/发布/推荐/审核记录」的基线行为（`08-http-smoke-A.json`：
   `reason_basis=false`、`content_version=null`、`batch=404`、`recommend_after_equals_before=true`）。
   集成版（F09/F10/N04/batch/缓存）在 **B**，因此另外在 B 跑了一次（`09-http-smoke-B-integrated.json`，全绿）。
   **这不是缺陷，是分支分工**：A 从未修改 `app/main.py`（写入范围归 B）。
3. **E10 的 p95 文件不在 A**：`reports/perf/p95.{json,md}` 由 APP 在 B 生成（4.4 分工：ML 采 raw、APP 复算）。
   A 侧只有 `reports/perf/raw/**`（18 JSONL + server_logs + run-metadata + self_check + same_semantic）。
   本轮核对方式：读 A 的 round5 `summary.json`（`reports/perf/raw/day4-opt-{off,on}/summary.json`）
   与 B 的 `p95.json.comparison` 逐位比对 → 相同（round5 数字）。
4. **`eval_audit.py` 需要两个显式路径**（干净副本里没有同级 `campus_llm_app/` 与 `reports/day-01/`）：
   `--sample E:\pyproject\ai_last_work\reports\day-01\d2-audit-sample-ids.json`
   `--original E:\pyproject\ai_last_work\campus_llm_app\ml\llm_client.py`
   不传会 `FileNotFoundError`（脚本默认路径按「A 与 campus 同级」推算）。**这是脚本的可移植性限制，不是数据问题**；
   建议在 `docs/evidence_index.md` 的 E06 命令里补上这两个参数（属 B/主 Agent 的文档范围，我未改）。
5. **`reports/day-01` 不在候选副本内**：Day 1 产物在根 `reports/day-01`，A/B 副本里没有。E01 的 snapshot 基准因此读根目录文件（只读）。
6. **A 副本 66 tests vs B 副本 77 tests**：差异是 `tests/test_app_integration.py`（9 tests，B 独占）。
   两个数字都与各自分支的索引记录一致。
7. **P95 轮次（重要）**：4.4 的采样轮次经 Day 5 修复后已推进到 **round5**（2026-12-20 17:58–17:59，
   服务 sha `f00ee836…`）。`round1/2/3/4 全部作废`（N02 float32 行点积 / N03 float32 精度 / N04 旧 reason /
   N05 排序键）。**round4 的 P95（29.948/34.728/63.370 → 29.782/29.145/45.328）只作历史对照，不得当结论引用**；
   唯一有效的是 round5 的 **26.275/32.469/42.721 → 27.017/31.166/39.059**。
   依据：`reports/day-05/p95-round-correction.md`、`reports/perf/raw/superseded_attempt.json`（round1–4 VOID）。
   round5 与 round4 的 240 个 `response_sha256` **完全相同**（N05 只重排不在 measure 集合的 3 个用户）。

## 4. 未核对 / 阻塞

| 项 | 状态 | 原因 |
| --- | --- | --- |
| 浏览器 UI 截图 | 未做 | 沙箱无浏览器；四区只用 urllib 走 HTTP（与 `reports/day-04/app/screenshot-blocked.md` 一致） |
| 真实外部 LLM 后端 | 未验证 | 本轮 `LLM_BACKEND=mock`；无 API key / 无网络 |
| 教师原版 G0 对照 | 未复跑 | 协议 §2 明确 G0 语义不同、不得用于收益计算；本轮未重跑 |
| E10 从 raw 独立重算 P95 | 未做（只做交叉核对） | 任务书把复算归 APP；ML 侧只核对 `p95.json` 与本轮 `summary.json` 一致。若需我独立复算可补 |

## 5. 复算入口（供 V 复核）

```powershell
# 干净副本
cd C:\Users\10556\AppData\Local\Temp\dsh-uWNAqB\day5clean\A
E:\pyproject\ai_last_work\.venv\Scripts\python.exe -m unittest discover -s tests -v     # 66 tests OK
E:\pyproject\ai_last_work\.venv\Scripts\python.exe scripts\eval_recommend.py --data data --out reports/rec
E:\pyproject\ai_last_work\.venv\Scripts\python.exe scripts\search_lr.py --data data --config configs/hparam.json --out reports/hparam
# 四区（集成版在 B）
E:\pyproject\ai_last_work\.venv\Scripts\python.exe <clean-run>\http_smoke.py --repo E:\pyproject\ai_last_work\ai_last_work-B --port 8011 --out <out>.json
```
