# 基线架构与调用关系（Day 1 冻结）

版本：教师基线 `campus_llm_app/`（27 个文件，与 `campus_llm_app综合实验代码包.zip` 逐文件 SHA256 一致）
日期：2026-12-16 · 状态：**基线审计，待人工审核** · 证据：`reports/baseline-audit-run.json`、`reports/基线审计阶段报告.md`

路径均相对 `campus_llm_app/`。本文件只描述**现有源码**；未来接口以 `docs/schema.md`、`docs/api.md` 的冻结契约为准。

## 1. 三个实际入口

| 入口 | 命令（cwd = `campus_llm_app/`） | 读取 | 写出 | 源码定位 |
| --- | --- | --- | --- | --- |
| 数据生成 | `python scripts/gen_data.py --out data --seed 20260101` | 无（模板都在脚本里） | `data/{users,items,social,interactions,texts,context}.csv` | `scripts/gen_data.py:136-156` |
| 离线实验 | `python ml/train.py --all`（或 `--supervised` / `--cluster` / `--recommend` / `--llm`） | `data/*.csv` | `reports/{supervised,cluster,recommend,llm}.{json,md}` | `ml/train.py:163-181` |
| Web 应用 | `python app/main.py` → `http://127.0.0.1:8000` | `data/*.csv`、`app/static/index.html` | 内存状态（`ENGINE`），无持久化 | `app/main.py:104-106` |

**HTTP 四区进度（独立登记）**：`python app/main.py` 在当前环境退出 1：`ModuleNotFoundError: No module named 'fastapi'`（`reports/day-01/http-smoke.json`）。因此根页面、`/api/login`、`/api/publish`、`/api/recommend`、`/api/audit` 的 HTTP 实跑为**阻塞**，只有函数级探针（`reports/day-01/function-level-probe.json`）可用；未验证项不得写成通过。依赖见 `requirements.txt`（numpy>=1.24, fastapi>=0.110, uvicorn>=0.27）。

## 2. 离线实验链路（`ml/train.py`）

```mermaid
flowchart TD
  G["scripts/gen_data.py<br/>--seed 20260101"] -->|"写 data/*.csv"| D["data/{users,items,social,interactions,texts,context}.csv"]
  D --> L["ml/data.py: load_all()"]
  L --> TS["ml/train.py: run_supervised()"]
  L --> TC["ml/train.py: run_cluster()"]
  L --> TR["ml/train.py: run_recommend()"]
  L --> TL["ml/train.py: run_llm()"]
  TS --> S["ml/supervised.py: LogisticRegression / KNN / GaussianNB / DecisionTree"]
  TC --> C["ml/cluster.py: choose_k → kmeans / silhouette"]
  TR --> R["ml/recommend.py: Popularity / ItemKNN / MF / SocialMF"]
  TL --> LC["ml/llm_client.py: LLMClient.moderate()"]
  S --> O["reports/supervised.{json,md}"]
  C --> O2["reports/cluster.{json,md}"]
  R --> O3["reports/recommend.{json,md}"]
  LC --> O4["reports/llm.{json,md}"]
```

调用点（函数 → 被调，行号来自基线读取）：

- `ml/train.py:main` (163–181) 分派 `--supervised` → `run_supervised` (47–72) → `ml/supervised.py:MODELS` (153–158)。
- `--cluster` → `run_cluster` (84–94) → `ml/cluster.py:choose_k` (44–47) → `kmeans` (5–21) / `silhouette` (24–41)。
- `--recommend` → `run_recommend` (113–139) → `_leave_out` (97–110)、`ml/recommend.py` 的 `Popularity` (8–16) / `ItemKNN` (19–41) / `MF` (44–65) / `SocialMF` (68–100)、`precision_at_k` (103–110) / `recall_at_k` (113–118) / `cold_start_users` (121–130)。
- `--llm` → `run_llm` (142–160) → `ml/llm_client.py:LLMClient.moderate` (89–102) → `chat` (61–72) → `_mock` (74–86)；`explain` (104–111) 只被应用路径使用。
- 数据层：`ml/data.py:load_all` (14–22)、`build_matrix` (25–32)、`train_test_split` (35–39)、`build_text_matrix` (42–52)、`social_edges` (55–57)、`jaccard_matrix` (60–70)、`group_users_by_dept` (73–77)。

| 模块 | 主要符号 | 被谁调用 | 输出 |
| --- | --- | --- | --- |
| `scripts/gen_data.py` | `gen_users` 30–34、`gen_items` 37–41、`gen_social` 44–51、`gen_interactions` 54–90、`gen_texts` 93–125、`main` 136–156 | 命令行 | 6 份 CSV |
| `ml/data.py` | `load_all`、`build_matrix`、`train_test_split`、`build_text_matrix`、`social_edges` | `ml/train.py`、`app/main.py` | 字典 / 320×60 矩阵 / 文本矩阵 |
| `ml/supervised.py` | `LogisticRegression` 21–49、`KNN` 51–71、`GaussianNB` 74–96、`DecisionTree` 99–150、`MODELS` 153–158 | `run_supervised` | `reports/supervised.*` |
| `ml/cluster.py` | `kmeans` 5–21、`silhouette` 24–41、`choose_k` 44–47 | `run_cluster` | `reports/cluster.*` |
| `ml/recommend.py` | `Popularity`、`ItemKNN`、`MF`、`SocialMF`、`precision_at_k`、`recall_at_k`、`cold_start_users` | `run_recommend`、`app/main.py` | `reports/recommend.*` |
| `ml/llm_client.py` | `LLMClient` 51–111（`chat` 61–72、`_mock` 74–86、`moderate` 89–102、`explain` 104–111）、`extract_evidence` 40–48 | `run_llm`、`app/main.py` | `reports/llm.*` |
| `ml/train.py` | `metrics` 36–44、`_grid` 75–81、`_leave_out` 97–110、四个 run_* | 命令行 | 4 组 JSON / MD |

## 3. 应用路径（`app/main.py` → `app/static/index.html`）

- 导入期（`app/main.py:23-33`）：`BASE` → `DATA = D.load_all(BASE/data)` → `N_U=320, N_I=60` → `R = D.build_matrix(...)` → `W` 由 `social_edges` 填充 → `app = FastAPI(...)`，`/static` 挂 `app/static` → `ENGINE = {"rec": None, "llm": LLMClient(), "cache": {}, "audit": []}`。
- `@app.on_event("startup")` `_warm` (36–40)：`ENGINE["rec"] = RC.ItemKNN(topk=30).fit(R)`，`ENGINE["warm_sec"]`。
- 路由：`GET /` (43–46) 返回 `index.html`；`POST /api/login` (49–54)；`POST /api/publish` (57–65)；`GET /api/recommend` (68–89)；`GET /api/audit` (92–94)；`GET /api/stats` (97–101)。
- 运行期只 import `data`、`llm_client`、`recommend`（`app/main.py:19-21`），**不读** `reports/`，**不调用** `supervised` / `cluster` / `train`。离线实验与应用是两条独立路径。
- 页面 `app/static/index.html` 四区（HTML+JS）：① 身份（`#uid`/`#who`，`login()`，调 `/api/login`）② 发布（`#txt`/`#auditBox`，`publish()`，调 `/api/publish`）③ 推荐流（`#k`/`#recs`，`rec()`，调 `/api/recommend`）④ 审核记录（`#logs`，`logs()`，调 `/api/audit?limit=15`）；`stats()` 调 `/api/stats`。脚本位于 `index.html:77-85`。
- 现状缺陷（详见 `docs/baseline-audit.md`）：F09 候选过滤条件为 `R[i,j] > 0`（本应排除已交互，`app/main.py:79`）；F10 发布通过只写 `ENGINE["audit"]`，不更新候选/缓存（57–65）；F08 证据与解析缺陷在 `ml/llm_client.py`。

## 4. 外部依赖与后端

- `requirements.txt`：`numpy>=1.24`、`fastapi>=0.110`、`uvicorn>=0.27`。当前环境：Python 3.9.9、NumPy 2.0.2；fastapi/uvicorn **缺失**（`reports/day-01/http-smoke.json`）。
- LLM 后端由 `LLM_BACKEND` 选择，默认 `mock`（离线规则替身，无网络）；`local/ollama/dashscope/deepseek/zhipu` 走 OpenAI 兼容协议，`LLM_BASE_URL`、`LLM_MODEL`、`LLM_API_KEY`（`ml/llm_client.py:20-26`、`README.md:14-31`）。
- 无 Git 元数据（`git rev-parse` 退出 128）；分支与提交由人类 A/B 负责，不在本轮范围。

## 5. 文件归属（分工冻结）

| 归属 | 文件 |
| --- | --- |
| A / ML Engineer | `scripts/gen_data.py`、`ml/data.py`、`ml/supervised.py`、`ml/cluster.py`、`ml/recommend.py`、`ml/train.py` 及指定实验/测试 |
| B / Application Engineer | `ml/llm_client.py`、`app/main.py`、`app/static/index.html`、`requirements.txt` 及指定评测/测试 |
| 共享、指定负责人 | `ml/train.py` 的 `metrics()` 与入口：A 持有；`app/main.py`：B 持有；`ml/llm_client.py` 与 `app/static/index.html`：B 持有 |
| 冻结公共输入 | `data/*.csv`、`reports/*.json|md`（随包报告，保持原样，变体另存） |

修改冻结接口或共享文件前，按 `AGENTS.md` 第 2 条由主 Agent 协调确认。
