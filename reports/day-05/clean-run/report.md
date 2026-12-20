# Day 5 / 5.1 — 干净副本复跑报告

| 属性 | 内容 |
| --- | --- |
| 任务 | 5.1（干净检出复跑）+ 5.2 协助（数字核对、两处现场复跑） |
| 执行 | ML Engineer |
| 日期 | 2026-12-20 |
| 源仓库 | `E:\pyproject\ai_last_work\ai_last_work-A` · `feat/ml` · **`6100f430fb73e040d6f18a1ac62ea2f4cf8729c8`** |
| 起手 `git status --short` | **空（clean）** |
| 干净副本 | `C:\Users\10556\AppData\Local\Temp\dsh-uWNAqB\day5clean\A`（198 文件 / 2.32 MB） |
| 环境 | Python 3.9.9 · NumPy 2.0.2 · `LLM_BACKEND=mock` · `OPENBLAS_NUM_THREADS=1` · `OMP_NUM_THREADS=1` · `PYTHONDONTWRITEBYTECODE=1` |
| 结论 | **数据快照可复现、测试 66 OK、全部离线实验与 Day2/3/4 归档数字逐位一致**；四区 HTTP 在 A（基线）与 B（集成）各跑一次 |

## 0. 干净副本怎么建的

```powershell
robocopy "E:\pyproject\ai_last_work\ai_last_work-A" "<TEMP>\day5clean\A" /E `
  /XD .git __pycache__ "reports\perf\raw" "reports\day-05" /XF *.pyc
```

- **排除**：`.git`、`__pycache__`、`*.pyc`、`reports/perf/raw`（4.4 采样，4.5 MB）、`reports/day-05`（本轮产物）。
- **核对**：`has_git=False`、`__pycache__` 0 个、`reports/perf/raw` 不存在、198 文件。
- **路径偏差（如实）**：任务书要求 `Temp\day5clean\A`，实际沙箱拒写该目录（`PermissionError`），
  改到本会话可写的 TEMP 根 `Temp\dsh-uWNAqB\day5clean\A`。仍是系统临时目录、不在任何 git 工作树内。
  详见 `00-clean-copy.json`。
- 副本内跑实验，**未写回 A 的 `reports/rec`、`reports/hparam`、`reports/llm`**；只把 stdout/对照表拷到本目录。

## 1. 数据重建（E01）

```powershell
cd <TEMP>\day5clean\A
E:\pyproject\ai_last_work\.venv\Scripts\python.exe scripts\gen_data.py --out data --seed 20260101
```

- 退出码 **0**，耗时 **3.23 s**，stdout `users=320 items=60 social=971 interactions=5290 texts=900`。
- 六份 CSV 的 sha256 **6/6 与 Day1 `data-snapshot.json` 完全相同**，重算 `snapshot_id` 仍为
  **`b30d662739767d54ac9ee397b3cb4128875516d361695f4a68c1570757fcc86b`**。
- 覆盖 `data/` 后 sha 未变 → 生成器在 seed 20260101 下**确定性**（无「生成器不确定」的偏差）。
- 原始输出：`01-gen-data.stdout.txt`、`01-gen-data.sha256.json`。

| 文件 | 行数 | sha256（与 Day1 比对） |
| --- | ---: | --- |
| users.csv | 320 | `993e92ec…d5341` ✓ |
| items.csv | 60 | `63cf5fab…0bc0` ✓ |
| social.csv | 971 | `86d9cfbc…8392` ✓ |
| interactions.csv | 5290 | `86c6c97d…a360` ✓ |
| texts.csv | 900 | `850f763e…1815` ✓ |
| context.csv | 5290 | `67708ff7…4196` ✓ |

## 2. 命令表（干净副本内，全部实跑）

| # | 命令 | 退出码 | 耗时 | 关键数字 | 原始输出 |
| --- | --- | ---: | ---: | --- | --- |
| 1 | `python scripts/gen_data.py --out data --seed 20260101` | **0** | 3.23 s | 320/60/971/5290/900；sha 6/6 一致 | `01-gen-data.stdout.txt` / `.sha256.json` |
| 2 | `python ml/train.py --all` | **0** | 4.7 s | 见 §3 | `02-train-all.stdout.txt` |
| 3 | `python -m unittest discover -s tests -v` | **0** | 0.67 s | **Ran 66 tests … OK** | `03-unittest.stdout.txt` |
| 4 | `python scripts/search_lr.py --data data --config configs/hparam.json --out reports/hparam` | **0** | 6.86 s | 30 combos 全 ok；**lr02**，val_f1 0.917762，test 0.899862 | `04-search-lr.stdout.txt` |
| 5 | `python scripts/search_kmeans.py --data data --config configs/hparam.json --out reports/hparam` | **0** | 1.92 s | 30 combos；**k=2**，mean silhouette **0.143347** | `05-search-kmeans.stdout.txt` |
| 6 | `python scripts/eval_recommend.py --data data --out reports/rec` | **0** | 6.3 s | 见 §3 | `06-eval-recommend.stdout.txt` |
| 7 | `python scripts/eval_audit.py --data data --sample <root>\reports\day-01\d2-audit-sample-ids.json --out reports/llm/day-03 --original <root>\campus_llm_app\ml\llm_client.py` | **0** | 0.2 s | Acc .825/.825，F1 .8091/.8091，trigger strict 64→96（n=200） | `07-eval-audit.stdout.txt` |
| 8 | `python <clean-run>\http_smoke.py --repo <clean A> --port 8010 --out 08-http-smoke-A.json` | **0** | 2.3 s | A 为基线 app：四区基本通路 OK，但无 reason_basis/content_version/batch | `08-http-smoke-A.json`(+app.log) |
| 9 | 同上 `--repo ai_last_work-B --port 8011` | **0** | 2.3 s | B 集成版：全绿（见 §4） | `09-http-smoke-B-integrated.json`(+app.log) |
| 10 | **复跑 E04** `eval_recommend.py`（第 2 次） | **0** | 5.4 s | 与第 1 次逐位相同 | `10-replay-E04-eval-recommend.stdout.txt` |
| 11 | **复跑 E02** `search_lr.py`（第 2 次） | **0** | 5.17 s | winner 仍 lr02、0.917762 / 0.899862 | `11-replay-E02-search-lr.stdout.txt` |

> 第 7 步需要两个显式路径：干净副本内没有同级 `campus_llm_app/` 与 `reports/day-01/`，
> 脚本默认值会 `FileNotFoundError`。**这是脚本可移植性限制**，已在 `number-audit-ml.md` §3-4 记明；
> 未修改脚本（不在写入范围）。

## 3. 数字对照（本轮实测 vs 归档报告）

| 实验 | 归档（Day2/3/4） | 本轮干净副本 | 一致 |
| --- | --- | --- | --- |
| 分类最优 Macro-F1（`train.py --all`） | LR/NB 0.8999 | logreg lr0.2/l2 0.001→0.1 等 6 组并列 0.8999 | ✓ |
| 分类划分 | 675 / 225 | 675 / 225 | ✓ |
| K-Means（train.py） | k=2，0.1432 | k=2，0.1432（6 个 k 全同） | ✓ |
| K-Means（搜索 5 seeds） | 0.143347 | 0.143347 | ✓ |
| 推荐 ItemKNN/MF/SocialMF | 0.215312 / 0.178125 / 0.142187 | 同 | ✓ |
| 冷启动 20×10 | 0.045 / 0.02 / 0.01 | 同 | ✓ |
| 冷启动 17×10 | 0.052941 / 0.023529 / 0.011765 | 同 | ✓ |
| F07 变体 5 个 | .142187/.195/.178125/.195937/.196563 | 同 | ✓ |
| 审核 Acc / F1（200 条） | 0.825 / 0.8091（原版与 Day2 同） | 同 | ✓ |
| 审核 trigger strict | 原版 64/96 → Day2 96/96 | 同 | ✓ |
| 审核 union(evidence pat) | 77/96 → 96/96 | 同 | ✓ |
| 空证据 / 子串 | 104/200 空、96/200 子串 | 同 | ✓ |
| `train.py` 的 socialmf | 0.195（F07 修后） | **0.195** | ✓（注：非原版 0.142187） |

**`train.py --all` 的 socialmf 是 0.195 而非原版 0.142187** —— 这是 Day3 F07 修复后的**预期**变化；
原版复现值只在 `eval_recommend.py` 的 `baselines_original`（用 `reports/rec/original/recommend_original.py`）。

## 4. 四区 HTTP 回执

### 4.1 A 副本（基线 app，`08-http-smoke-A.json`）

| 步骤 | 状态 | 说明 |
| --- | ---: | --- |
| `POST /api/login`（u0025） | 200 | 返回 `user_id/name` |
| `POST /api/login`（u9999） | 404 | 未知用户 |
| `GET /api/stats` | 200 | 无 `content_version` 字段 |
| `GET /api/recommend?user_id=u0025&k=10` | 200 | 10 条；**无 `reason_basis`、无 `content_version`**；reason 为类别通用句 `因为你关注与你关注方向相近的《讲座信息》内容，所以为你推荐。` |
| `POST /api/publish`（正常文本） | 200 | `published: true`（但**不进候选**，F10） |
| `POST /api/publish`（广告文本） | 200 | `published: false`，evidence `校园代写作业加微信` span `[0,9]` |
| `POST /api/publish`（3 字） | 400 | `text too short` |
| `GET /api/recommend`（发布后） | 200 | **与发布前完全相同**（`recommend_after_equals_before=true`）→ F10 症状 |
| `GET /api/audit?limit=20` | 200 | 2 条记录（正常 + 广告各一条，短文本未写） |
| `GET /api/stats` | 200 | `items` 仍 60、`cache_size` 1、无 `content_version` |
| `POST /api/recommend/batch` | **404** | 基线无该端点 |

→ A 侧四区**通路可用**，但 F09/F10/理由/批量均未实现。**这是分支分工**：A 从未改 `app/main.py`（归 B）。

### 4.2 B 副本（集成版，`09-http-smoke-B-integrated.json`）— 全部通过

| 检查 | 结果 |
| --- | --- |
| 登录 200 / 未知 404 / 发布正常 200 / 拦截 200 / 过短 400 | ✓ 全对 |
| `publish` 正常 → `published: true` | ✓ |
| 拦截（ad）→ `published: false`，evidence `校园代写作业加微信` span `[0,9]` | ✓ |
| 推荐 10 条，全部含 `reason_basis` + `content_version` | ✓ |
| **N04 reason**：无 `。，` / `。所以` / `关注你互动过`；**恰好 1 个「。」**；含被推荐项 title | ✓ 10/10 |
| 发布后 `items 61`、`content_version 1`、新项 `i0061` 进 top10 第 1 位 | ✓ |
| 新项 reason = `新发布内容《今晚图书馆三楼自习，有人一起吗》按 new_item_priority 规则优先展示（fallback_score 14.5374），参考你互动过的《内容1》。` | ✓ |
| `POST /api/recommend/batch` → 200，返回 `{content_version, results}` | ✓ |
| `/api/audit` 2 条（正常+广告） | ✓ |

样例（B，u0025 第一条）：
```
item_id i0007  score 13.5374
reason 你互动过的《内容2》等 28 条历史内容与《内容7》相似（最高相似度 0.6466），因此为你推荐。
```

## 5. 测试

| 副本 | 命令 | 退出码 | 结果 |
| --- | --- | ---: | --- |
| 干净 A | `python -m unittest discover -s tests -v` | **0** | **Ran 66 tests … OK** |
| B（集成） | `python -m unittest discover -s tests -v` | **0** | **Ran 77 tests … OK** |

66 = 27 `test_recommend_service` + 17 `test_hparam` + 9 `test_recommendation` + 13 `test_audit`。
77 = 66 + 9 `test_app_integration` + 2（B 侧 audit 增补）。

## 6. 偏差 / 阻塞（如实）

1. **副本路径**：`Temp\day5clean` 被沙箱拒写 → 用 `Temp\dsh-uWNAqB\day5clean`（系统临时目录，等价隔离）。
2. **A 副本 app 是基线**：四区对 A 只验证基线行为；集成四区在 B 验证（见 §4.2）。属分支分工，不是缺陷。
3. **`eval_audit.py` 需显式 `--sample` / `--original`**：干净副本无同级 `campus_llm_app/`、无 `reports/day-01/`。
   已在 `number-audit-ml.md` 记录并建议补文档；未改脚本。
4. **E10 的 `p95.*` 只在 B**：A 只有 raw。本轮用 B 的 `p95.json.comparison` 与本轮 ML `summary.json` 交叉核对，逐位相同；
   **未独立从 raw 重算**（该步分工归 APP）。
   **轮次**：本节写作时为 round4，当日 17:59 已重采样为 **round5**（服务 sha `f00ee836…`），
   round1–4 全部作废（N02/N03/N04/N05）。有效 P95 = round5 的
   **G1→G2 client 26.275/32.469/42.721 → 27.017/31.166/39.059**；round4 数字不得引用。
   依据：`reports/day-05/p95-round-correction.md`。
5. **浏览器 UI 截图 / 真实外部 LLM**：未做（沙箱无浏览器、无 API key），与 Day4 状态一致，不写成通过。
6. **A 副本里没有 `reports/day-01`**：E01 的基准读根目录 `reports/day-01/data-snapshot.json`（只读）。

## 7. 产物清单（本目录）

| 文件 | 内容 |
| --- | --- |
| `00-clean-copy.json` | 副本路径/排除项/文件数/源 HEAD/环境 |
| `01-gen-data.stdout.txt`、`01-gen-data.sha256.json` | 数据重建日志 + 六份 sha 与 Day1 比对 |
| `02-train-all.stdout.txt` | `ml/train.py --all` 输出 |
| `03-unittest.stdout.txt` | 66 tests 完整输出 |
| `04-search-lr.stdout.txt`、`05-search-kmeans.stdout.txt` | 两个搜索入口输出 |
| `06-eval-recommend.stdout.txt`、`07-eval-audit.stdout.txt` | 推荐/审核评估输出 |
| `08-http-smoke-A.json`(+`.app.log`) | A 基线四区回执 |
| `09-http-smoke-B-integrated.json`(+`.app.log`) | B 集成四区回执 |
| `10-replay-E04-eval-recommend.stdout.txt`、`11-replay-E02-search-lr.stdout.txt` | 两处现场复跑 |
| `http_smoke.py` | 四区 HTTP 冒烟脚本（urllib，自动起停 app，可指定端口） |
| `number-audit-ml.md` | 5.2 的 E01–E11 逐条核对 |
| `report.md` | 本文件 |
