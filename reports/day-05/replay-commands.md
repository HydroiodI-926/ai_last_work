# Day 5 · 两处现场复现命令（+ 两处备选）

日期：2026-12-20 · 编写：Application Engineer（B/APP） · 状态：**已在本次会话实测（exit 0）**
环境：`E:\pyproject\ai_last_work\.venv\Scripts\python.exe`（Python 3.9.9 / NumPy 2.0.2）· `LLM_BACKEND=mock` · 版本 `ai_last_work-B` `feat/app` @ `97201aa`（合并前）；`ai_last_work-A` `feat/ml` @ `6100f43`。

> 用法：答辩现场随机抽两处，按下面命令原样执行，对照「期望输出」与「证据路径」。
> **建议 `--out` 指向新目录**（如 `reports\day-05\replay-e04`），避免覆盖已归档的 `reports/rec`、`reports/llm/day-03`；数字是确定性的，与新目录/旧目录无关（只有 `generated_at`、`elapsed_sec`、路径等运行时字段会变）。

---

## 复现一（主）：推荐 P@10（E04）

```powershell
cd E:\pyproject\ai_last_work\ai_last_work-B
$env:LLM_BACKEND = "mock"
E:\pyproject\ai_last_work\.venv\Scripts\python.exe scripts\eval_recommend.py --data data --out reports\day-05\replay-e04
```

**期望输出**（本次实测 exit 0，6.4 s）：

```text
eval_recommend: split train=4320 test=970 users_with_test=317 cold=20 cold17=17
  baseline itemknn   p@10=0.215312 recall@10=0.7103 cold20=0.0450 cold17=0.0529
  baseline mf        p@10=0.178125 recall@10=0.5876 cold20=0.0200 cold17=0.0235
  baseline socialmf  p@10=0.142187 recall@10=0.4691 cold20=0.0100 cold17=0.0118
  variant original                   p@10=0.142187 cold20=0.0100 cold17=0.0118
  variant fix_social                 p@10=0.195000 cold20=0.0300 cold17=0.0353
  variant alpha0                     p@10=0.178125 cold20=0.0200 cold17=0.0235
  variant cold_neighbor_score_avg    p@10=0.195937 cold20=0.0450 cold17=0.0529
  variant cold_group_category_prior  p@10=0.196563 cold20=0.0550 cold17=0.0647
elapsed 6.x s -> reports\day-05\replay-e04
```

**证据路径**

| 用途 | 路径 |
| --- | --- |
| 归档指标（三列对照来源） | `reports/rec/comparison.md`、`reports/rec/eval_summary.json` → `baselines_original` / `variants` |
| 逐用户明细（可复算 P@10） | `reports/rec/per_user.csv`（列：`model,user_id,n_train,n_test,is_cold,is_cold_with_test,hits_at_10,p_at_10_user,top10_item_ids`） |
| 5 变体对照 | `reports/rec/variants/summary.md`、`variants/details.json`、`variants/per_user.csv` |
| 原版代码（只读） | `campus_llm_app/ml/recommend.py`（sha `e2a66acd…`）；归档副本 `reports/rec/original/recommend_original.py`（同 sha） |
| 协议/划分 | `reports/rec/protocol.md`、`configs/rec_protocol.json`、`reports/rec/split_check.json` |
| 数据快照 | `reports/rec/eval_summary.json → data.snapshot_id = b30d6627…` |

**要点**：`original` 变体 = 原版复现值（0.142187 / cold20 0.01）；`alpha0` 与 MF 逐值相等（0.178125），证明差异只来自社交项；修复后 `fix_social` 0.195。
**注意**：`--out` 指新目录时脚本回退加载 `campus_llm_app/ml/recommend.py` 作原版模块；指 `reports\rec` 时加载 `reports/rec/original/recommend_original.py`，两者 sha 相同（`e2a66acd23b5a5bd594184b508dc3808296358d14f810660e394154b2828191a`）。

---

## 复现二（主）：审核 200 条复测（E06）

```powershell
cd E:\pyproject\ai_last_work\ai_last_work-B
$env:LLM_BACKEND = "mock"
E:\pyproject\ai_last_work\.venv\Scripts\python.exe scripts\eval_audit.py --data data --sample ..\reports\day-01\d2-audit-sample-ids.json --out reports\day-05\replay-e06
```

**期望输出**（本次实测 exit 0，0.21 s；末行是核心结论）：

```text
wrote reports\day-05\replay-e06
{"accuracy": [0.825, 0.825], "macro_f1": [0.8091, 0.8091], "trigger_strict": [64, 96], "n": 200}
```

即：原版/Day2 的 Accuracy 都是 **0.825**、Macro-F1 都是 **0.8091**；非 normal 证据覆盖触发词 strict **64/96 → 96/96**。

**证据路径**

| 用途 | 路径 |
| --- | --- |
| 归档汇总（指标/逐类/混淆矩阵） | `reports/llm/day-03/summary.md`、`summary.json` |
| 逐样本明细（可复算全部指标） | `reports/llm/day-03/per_sample.csv`（含 `*_evidence_is_substring`、`*_evidence_class` 等中间布尔列）、`per_sample.json` |
| 固定样本（200 个 text_id，顺序照抄） | `reports/day-01/d2-audit-sample-ids.json`；ids sha256 `7ac53242ec97b47eb5aba3ddca9943b39d3a426448dfff8874c172c0a0761030` |
| 运行元数据 | `reports/llm/day-03/run-metadata.json`、`run-log.txt` |
| 七字段契约 | `reports/llm/day-02/README.md`、`samples.json`、`docs/api.md` §3.1–3.2 |

**注意（必须说明的版本差异）**：归档 `summary.json → day2.source_sha256` 是 Day3 的 `ml/llm_client.py`（`7f4b68bd…`）；当前 B 已含 Day4 的 N01/N04 改动（`de7bd19ab66dcdbeeaebf244cec5a69db6935cbf9771ca50c491d29bba8a32ed`）。本次重跑指标**完全不变**（classification / original / comparison 与归档逐项相等），报告里应注明这一版本差异。

---

## 备选一：P95 从 raw 复算（E10 / E11）

```powershell
cd E:\pyproject\ai_last_work\ai_last_work-B
E:\pyproject\ai_last_work\.venv\Scripts\python.exe reports\day-04\app\recompute_p95.py
```

**期望**（本次实测 exit 0）：

```text
validation: 18 files / 4320 rows / http200 4320 / error 0 → all_expected=true
same_semantic: 240/240 requests, 2160/2160 paired rows, all_equal=true
ml_summary_check: match=true（mismatches=[]）
comparison: c1 26.275 → 27.017；c4 32.469 → 31.166；c8 42.721 → 39.059 ms（round5）
```

**证据路径**：`ai_last_work-A/reports/perf/raw/{day4-opt-off,day4-opt-on}/c<level>_r<rep>.jsonl`（18 个，各 240 行）、`run-metadata.json`、`self_check.json`、`same_semantic.json`；输出 `reports/perf/p95.{md,json}`、`reports/day-04/app/p95-recompute-check.json`。
**注意**：只认 **round4**；round1/2/3 的 raw 与 P95 已作废（`ai_last_work-A/reports/perf/raw/superseded_attempt.json`、`_prev_float32_snapshot.json`、`_prev_round3_snapshot.json`）。复算会重写 `p95.md/json`（内容确定，除 `generated_at` 类字段）；如需绝对干净，先 `git stash` 或复制到临时目录跑。

---

## 备选二：四区 HTTP 冒烟（E08b）

```powershell
# 终端 1：起服务
cd E:\pyproject\ai_last_work\ai_last_work-B
$env:LLM_BACKEND = "mock"
E:\pyproject\ai_last_work\.venv\Scripts\python.exe app\main.py

# 终端 2：跑冒烟（脚本自起进程，端口可改，避免与别的采样抢 8000）
cd E:\pyproject\ai_last_work
$env:LLM_BACKEND = "mock"; $env:HTTP_SMOKE_PORT = "8010"
E:\pyproject\ai_last_work\.venv\Scripts\python.exe reports\day-04\app\http_smoke.py
```

**期望**：15 个事件，除预期 404（`u9999`）与 400（短文本）外全 200；S04 推荐 10 条全未交互且 reason clean；S08 发布后首条为新内容 `i0061`、`content_version=1`；S10 拦截 ad `published=false`；S13 batch 与单条逐项一致。
**证据路径**：`reports/day-04/app/http-smoke.json`（pre-N04 记录，文件顶部已标注）、`n04-http.json`（N04 后 HTTP，端口 8010）、`server-log.jsonl`、`http_smoke.py`。

---

## 现场降级演示（视频镜头 7 用，本次已实测）

```powershell
cd E:\pyproject\ai_last_work\ai_last_work-B
$env:LLM_BACKEND = "local"; $env:LLM_BASE_URL = "http://127.0.0.1:9/v1"; $env:LLM_API_KEY = "x"
E:\pyproject\ai_last_work\.venv\Scripts\python.exe app\main.py
# 浏览器发布任意 ≥4 字文本 → 约 6 s 后：status=degraded, attempts=3, error=transport_error, published:false
```

**本次实测**（直接调 `LLMClient().moderate`，未起 HTTP）：6.17 s 返回
`{"label":"normal","confidence":0.62,"evidence":"","evidence_span":null,"status":"degraded","attempts":3,"error":"transport_error"}`，`published` 判定 false。
**注意**：这是「不可达后端 → 有界重试 3 次 → 离线降级」，**不等于**真实外部 LLM 已验证（真实后端仍未验证）。

---

## 一句话对照表（现场抽题时用）

| 抽到 | 命令 | 关键期望 | 证据 |
| --- | --- | --- | --- |
| E04 推荐 | `scripts\eval_recommend.py --data data --out <新目录>` | 0.215312 / 0.178125 / 0.142187；cold 0.045/0.02/0.01 | `reports/rec/eval_summary.json` |
| E06 审核 | `scripts\eval_audit.py --data data --sample ..\reports\day-01\d2-audit-sample-ids.json --out <新目录>` | 0.825 / 0.8091；strict [64,96] | `reports/llm/day-03/summary.json` |
| E10 性能 | `reports\day-04\app\recompute_p95.py` | same-semantic 240/240；**round5** P95 26.275→27.017 等 | `reports/perf/p95.json` |
| E08b 四区 | `reports\day-04\app\http_smoke.py`（`HTTP_SMOKE_PORT`） | 15 事件；S04/S08 clean | `reports/day-04/app/n04-http.json` |
