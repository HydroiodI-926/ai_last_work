# 校园社群推荐与内容审核平台 API 契约

**冻结版本 v1 / 2026-12-16** · Day 1 · 状态：基线审计冻结（待人工审核）

本文件是 Day 1 / 1.5 的 API 冻结稿。第 1 节逐端点记录**现有 `campus_llm_app/app/main.py` 的实际契约**（以源码为准），
第 2 节登记 F08/F09/F10 的现状与契约缺口，第 3 节是**契约冻结，待 Day 2/4 实现**的后续契约。

> 本轮 Web 依赖（fastapi、uvicorn）缺失：`python app/main.py` 退出 1（`reports/day-01/http-smoke.json`，status=blocked）。
> 下文全部端点描述来自静态读码，响应值来自 `reports/day-01/function-level-probe.json`（status=`function-level-only-not-http`，sys.modules 注入 fastapi 替身的函数级调用）。
> **没有做 HTTP 实测，不得把本文当作 HTTP 通过。** 行号格式 `文件:行`：源码路径相对 `campus_llm_app/`，`reports/...` 等外层路径相对工作区根 `E:\pyproject\ai_last_work\`。

**修改冻结接口的规则**：本文件是冻结公共接口（v1）。需要修改时，按 `AGENTS.md:6` 第 2 条，提交差异、受影响的调用方与兼容性验证方案，**由主 Agent 协调确认后再改**；任何人都不得擅自修改已冻结的公共接口。

---

## 1. 基线实际 API（现状，逐端点）

### 端点总览

| # | 方法 | 路径 | 处理函数（`app/main.py`） | 请求 | 成功响应 |
| --- | --- | --- | --- | --- | --- |
| 1 | GET | `/` | `index` 43–46 | 无 | HTML 文本（`app/static/index.html`） |
| 2 | POST | `/api/login` | `login` 49–54 | JSON `{"user_id": str}` | `{"user_id": str, "name": str}` |
| 3 | POST | `/api/publish` | `publish` 57–65 | JSON `{"text": str}` | `{"audit": {...}, "published": bool}` |
| 4 | GET | `/api/recommend` | `recommend` 68–89 | query `user_id=…&k=10` | JSON 数组（推荐项） |
| 5 | GET | `/api/audit` | `audit` 92–94 | query `limit=20` | JSON 数组（审核记录） |
| 6 | GET | `/api/stats` | `stats` 97–101 | 无 | JSON 对象（统计） |

通用：无鉴权、无 CORS 配置；请求/响应均为 UTF-8 JSON（`/` 为 HTML）。FastAPI 的处理器用 `dict`/查询参数直接取值为弱校验：显式抛出的业务错误是
`HTTPException(status_code, detail)`，FastAPI 默认响应体为 `{"detail": "<detail 字符串>"}`。参数类型不合法时 FastAPI 默认返回 HTTP 422
（`{"detail": [...]}`，源码未自定义，属框架默认，**未实测**）。

### 1.1 GET `/`

- 方法/路径：GET `/`；处理函数 `index()`，声明 `response_class=HTMLResponse`（`app/main.py:43-46`）。
- 请求：无参数。
- 响应：200，`with open(os.path.join(BASE, "app", "static", "index.html"))` 读出的整页 HTML 字符串（`app/main.py:45-46`）。
  函数级探针：str，length=5124，sha256 `60c21c5c5875e9d4b6664783cb60b5b8fbea3a010fa3e0e59cc89b77a32f76c9`，
  `<title>校园社群推荐与审核平台</title>`，含「身份 / 发布内容 / 推荐流 / 审核记录」四个区标题文本。
- 错误码：处理器内无显式错误分支。文件缺失会抛 OSError（未定义契约）。

### 1.2 POST `/api/login`

- 方法/路径：POST `/api/login`（`app/main.py:49-54`）。
- 请求：JSON body 必须是对象，字段 `user_id`（字符串）。源码写作 `uid = body.get("user_id", "")`（51）。
- 响应 200：`{"user_id": uid, "name": f"用户{uid[1:]}"}`（54）；例：`{"user_id":"u0001","name":"用户0001"}`。
- 错误：
  - 404 `{"detail": "user not found"}`：`uid not in {u["user_id"] for u in DATA["users"]}`（52–53）。
  - 422：FastAPI 默认的请求体校验错误（源码无自定义，未实测）。
- 无副作用，不写 `ENGINE`。

### 1.3 POST `/api/publish`

- 方法/路径：POST `/api/publish`（`app/main.py:57-65`）。
- 请求：JSON body 对象，字段 `text`（字符串）。`text = (body.get("text") or "").strip()`（60）。
- 校验：`len(text) < 4` → `HTTPException(400, "text too short")`（61–62）。
- 处理：`res = ENGINE["llm"].moderate(text)`（63）；`ENGINE["audit"].append({"text": text, **res})`（64）；
  `return {"audit": res, "published": res["label"] == "normal"}`（65）。
- 响应 200：`{"audit": {"label": str, "confidence": number, "evidence": str}, "published": bool}`。
  - 成功样例（探针实测）：`{"audit":{"label":"normal","confidence":0.62,"evidence":""},"published":true}`。
  - 拦截样例（探针实测）：`{"audit":{"label":"ad","confidence":0.62,"evidence":"校园代写作业加微信，一篇"},"published":false}`。
- 错误：400 `{"detail":"text too short"}`；422（FastAPI 默认）。
- 现状（F10，`app/main.py:57-65`）：`published:true` 只写审核记录，**不加入候选、不改评分矩阵、不清缓存**（见 §2）。
- 现状（F08，`ml/llm_client.py:89-102`）：`audit` 只有 `label/confidence/evidence` 三个 key，且无校验、无重试、无 `status/attempts/error/evidence_span`（见 §2、§3.1）。

### 1.4 GET `/api/recommend`

- 方法/路径：GET `/api/recommend`，查询参数 `user_id`（必填 str）、`k`（int，默认 10，`app/main.py:69`）。
- 用户校验：`user_id not in {u["user_id"] for u in DATA["users"]}` → `HTTPException(404, "user not found")`（71–72）。
- 缓存：`ck = f"{user_id}:{k}"`（73）；`if ck in ENGINE["cache"]: return JSONResponse(ENGINE["cache"][ck])`（74–75）；
  计算后 `ENGINE["cache"][ck] = out`（88）。**当前 key 不含内容版本**（§3.5）。
- 计算路径：
  - `i = int(user_id[1:]) - 1`（76）；`S = ENGINE["rec"].score(R)`（77，`ENGINE["rec"]` 由 `_warm` 用全量 `R` 的 `ItemKNN(topk=30)` 训练）。
  - **现状候选条件**（79）：`cand = [j for j in np.argsort(S[i])[::-1] if R[i, j] > 0][:k]`，注释却写「过滤掉该用户已经交互过的内容, 只保留未读候选」（78）——条件与注释相反，属性为 **F09**。
  - 每条：`{"item_id": it["item_id"], "title": it["title"], "category": it["category"], "score": round(float(S[i, j]), 4), "reason": ENGINE["llm"].explain(user_id, it["title"], reason)}`（85–87）；
    `reason` 的固定前缀是 `f"与你关注方向相近的《{it['category']}》内容"`（84），`explain()` 在 `ml/llm_client.py:104-111`。**无真实依据字段**（F09）。
- 响应 200：**JSON 数组**（`JSONResponse(out)`，89），元素字段固定为 `item_id, title, category, score, reason`（85–87）。
  实测 `recommend("u0001", 10)`（探针）：length=10、10 个 item_id 互不相同、**10 条全部 `R[0,j] == 1`（全是已交互内容，F09）**；第一条
  `{"item_id":"i0055","title":"内容55","category":"讲座信息","score":28.3208,"reason":"因为你关注与你关注方向相近的《讲座信息》内容，所以为你推荐。"}`。
  完整响应见 `docs/samples/recommend.response.json`。
- 错误：404 `{"detail":"user not found"}`（用户不存在）；422（缺 `user_id` 或 `k` 非整数，FastAPI 默认，未实测）。
- 副作用：首次计算后 `ENGINE["cache"]` 多 1 条（探针 `cache_size_after=1`；`stats()` 的 `cache_size=1`）。

### 1.5 GET `/api/audit`

- 方法/路径：GET `/api/audit`（`app/main.py:92-94`）；query 参数 `limit`（int，默认 20）。
- 响应 200：`ENGINE["audit"][-limit:]`（94）——JSON 数组，按插入顺序的最近 limit 条；每条是
  `{"text": str, "label": str, "confidence": number, "evidence": str}`（由 64 行的 `{"text": text, **res}` 形成）。
  实测 `audit(20)` 返回 2 条（探针实测，见 `docs/samples/audit.response.json`）。无 `id/时间戳` 字段。
- 错误：422（`limit` 非整数，FastAPI 默认，未实测）；无 404。

### 1.6 GET `/api/stats`

- 方法/路径：GET `/api/stats`（`app/main.py:97-101`），无参数。
- 响应 200：`{"users": N_U, "items": N_I, "interactions": len(DATA["inter"]), "llm_backend": ENGINE["llm"].backend,
  "llm_model": ENGINE["llm"].model, "warm_sec": ENGINE.get("warm_sec"), "cache_size": len(ENGINE["cache"])}`（99–101）。
  探针实测：`{"users":320,"items":60,"interactions":5290,"llm_backend":"mock","llm_model":"Qwen2.5-7B-Instruct","warm_sec":0.0,"cache_size":1}`。
  （`llm_model` 在 mock 下为 `Qwen2.5-7B-Instruct`，来自 `ml/llm_client.py:54` 的 PROFILES 回退取值。）
- `warm_sec`：`_warm` 尚未运行时为 null；`cache_size` 随调用变化。上述值取自一次探针。

### 1.7 启动钩子 `_warm`（非 HTTP 端点）

- `@app.on_event("startup")` 注册的 `_warm()`（`app/main.py:36-40`）：`ENGINE["rec"] = RC.ItemKNN(topk=30).fit(R)`，
  `ENGINE["warm_sec"] = round(time.time() - t0, 2)`。探针 `_warm()` 返回 None，`rec_type=ItemKNN`，`warm_sec=0.0`。
- `app.mount("/static", StaticFiles(directory=BASE/"app"/"static"), name="static")`（32）。初始化见 23–33：
  `DATA = D.load_all(...)`（24）、`N_U=320, N_I=60`（25）、`R = D.build_matrix(DATA["inter"], N_U, N_I)`（26）、`ENGINE`（33）。

### 1.8 错误码汇总（基线）

| HTTP | 出现位置 | 响应体 |
| --- | --- | --- |
| 200 | 全部端点成功 | 见各端点 |
| 400 | `/api/publish`，`len(text) < 4`（`app/main.py:61-62`） | `{"detail":"text too short"}` |
| 404 | `/api/login` 用户不存在（52–53）；`/api/recommend` 用户不存在（71–72） | `{"detail":"user not found"}` |
| 422 | FastAPI 默认请求校验（缺/错类型，源码无自定义） | FastAPI 默认结构（**未实测**） |

（错误码为源码 + FastAPI 默认行为推演；**没有 HTTP 实测**，见 `http-smoke.json` status=blocked。）

### 1.9 页面四区与 API 的对应（`app/static/index.html`）

| 区 | DOM | 触发 / 调用的 API | 行 |
| --- | --- | --- | --- |
| 身份 | `#uid` `#who` | `login()` → `POST /api/login` | `index.html:42-49,80` |
| 发布 | `#txt` `#auditBox` | `publish()` → `POST /api/publish`，显示 `label/confidence/evidence/published` | `index.html:51-58,81` |
| 推荐流 | `#k` `#recs` | `rec()` → `GET /api/recommend?user_id=…&k=…`，显示 `title/category/score/reason` | `index.html:60-68,82` |
| 审核记录 | `#logs` | `logs()` → `GET /api/audit?limit=15` | `index.html:70-74,83` |
| 顶栏统计 | `#stat` | `stats()` → `GET /api/stats`，15s 轮询 | `index.html:39,79,84` |

---

## 2. 基线现状的缺陷与契约缺口（F08 / F09 / F10）

| 编号·定位 | 现状（已证实，见 `reports/baseline-audit-run.json` / 函数级探针） | 契约缺口 → 后续冻结要求 |
| --- | --- | --- |
| **F08** · `ml/llm_client.py:40-48, 89-102` | `extract_evidence` 对非 normal 一律 `return text[:12]`（48）：探针中原文第 20 字的「微信」被截掉，`evidence` 不含触发词。`moderate` 解析 `json.loads` 失败时回退 `{"label":"normal","confidence":0.0,"evidence":""}`（97–100），**不重试**（探针 chat_calls=1）；`label="spam"`、`confidence=9` 均被接受（探针）；且只返回 `label/confidence/evidence` 三个字段。 | 无 `status`/`attempts`/`error` 字段，无 `evidence_span`，无 label 枚举/置信度范围/证据子串校验，无有界重试/离线降级 → 按 **§3.1–3.2** 冻结。 |
| **F09** · `app/main.py:68-89` | 79 行 `if R[i, j] > 0` 与 78 行注释「过滤掉已经交互过的内容」相反：探针 `recommend("u0001",10)` 的 10 条全部 `R[0,j]==1`（`all_recommended_already_interacted=true`）。84 行的 `reason` 是类别通用句，无真实历史条目或分值依据。 | 候选过滤须为 `R[i,j] == 0`（**§3.3**）；每条理由须带可核验 `reason_basis`（`source_item_id` / `similarity` / `contribution` 等，**§3.4**）。 |
| **F10** · `app/main.py:57-65` | 审核通过只做 `ENGINE["audit"].append(...)` 并返回 `published:true`（64–65）；探针通过后 `items` 仍 60、`cache` 未失效、推荐不变。 | 无动态候选、无 `content_version`、缓存 key 只有 `f"{user_id}:{k}"`（73）→ 按 **§3.5**；拦截行为按 **§3.6**。 |

---

## 3. 后续冻结约定（契约冻结，待 Day 2/4 实现）

以下字段/语义自本文件（v1 / 2026-12-16）起冻结为公共契约，Day 2/4 实现必须满足；未实现前，基线按 §1 的现状输出，不得把缺口当作通过。

### 3.1 审核结果对象 `audit-result` v1 的必需字段

`LLMClient.moderate(text)` 的返回值、`/api/publish` 的 `audit` 对象、`/api/audit` 每条记录展开后必须**同时**含以下 7 个字段：

| 字段 | 类型 | 约束（冻结） |
| --- | --- | --- |
| `label` | string | 枚举：`normal` \| `ad` \| `abuse` \| `privacy`（仅这四个） |
| `confidence` | number | `0 <= confidence <= 1`（越界即非法） |
| `evidence` | string | 必须是**原文的连续子串**（`evidence in text`）；`label != "normal"` 时必须非空；`normal` 时可为 `""` |
| `evidence_span` | `[int, int]` 或 `null` | 0 基半开区间 `[start, end)`，`text[start:end] == evidence`（`evidence==""` 时必须 `null`；否则必须不是 null） |
| `status` | string | 枚举：`ok` \| `degraded` |
| `attempts` | int | 实际调用 LLM（`chat`）的次数，`1 <= attempts <= 3` |
| `error` | string 或 `null` | `status == "ok"` 时必须 `null`；`status == "degraded"` 时必须是非空错误码（枚举见 §3.2） |

说明：`evidence_span` 是本契约拟定的证据定位字段名（与 `evidence` 配套：先 `text[start:end]` 切片，再 `== evidence`）。
`normal` 可返回非空证据（可留），但若非空则必须同样满足子串与 span。**证据必须真实滑动定位，不得编造或越界**。

### 3.2 有界重试与离线降级（`status` / `attempts` / `error`）

- **有界重试**：单次 `moderate(text)` 最多 `3` 次 `chat` 尝试（含首次），`attempts` 记录实际次数；**绝不无限重试**。
  触发重试的只能是：JSON 解析失败、缺必需字段、`label` 不在枚举、`confidence` 非数或越界、`evidence` 非原文子串 / `evidence_span` 不匹配、
  空响应、`urllib` 网络/超时异常（`ml/llm_client.py:61-72` 的现有 `chat` 目前捕获 `URLError` 直接回 `_mock`，需改为可计次）。
- **成功**：`status:"ok"`, `error:null`, `attempts`=实际次数（1..3）。
- **离线降级**：重试耗尽或不可用（网络/超时）→ 用确定性离线规则（`LLM_BACKEND=mock` 的规则，`ml/llm_client.py:74-86`）给出同字段对象，
  但 `status` 必须为 `"degraded"`，`error` 必须是非空错误码，`attempts` 为已执行次数（1..3）。
  `error` 允许的枚举：`invalid_json` / `missing_field` / `invalid_label` / `confidence_out_of_range` / `invalid_evidence` /
  `empty_response` / `transport_error`（按最后一次失败原因）。
- **禁止**：解析失败把 `label:"normal","confidence":0.0` 当 `status:"ok"` 返回（现 F08 行为）；degraded 结果不得写成 ok；
  任何 `status != "ok"` 的审计结果不得让 `/api/publish` 返回 `published:true`（见 §3.6）。
- 重试的取数/日志要能追溯到 `attempts` 和 `error`（见 `tasks/day-02.md` 的 2.4–2.5 验收）。

### 3.3 候选过滤语义（F09）

- 对用户 `i`（`u{i+1:04d}` 的零基下标）的候选集合**只允许** `R[i, j] == 0` 的 `j`（未交互）；**`R[i, j] == 1` 的已交互内容必须排除**。
  即 `cand = [j for j in np.argsort(S[i])[::-1] if R[i, j] == 0][:k]`（基线 `app/main.py:79` 的 `> 0` 必须改 `== 0`）。
- 与离线评估协议一致：`ml/recommend.py:108` 的 `precision_at_k` 也用 `R_train[i, j] == 0` 作为候选条件（`:116` 同）；线上必须与之一致。
- 排序：按 `score` 降序；同分时按 `item_id` 升序（确定性 tie-break，冻结）。`k` 为返回条数上限（不足则更少）。
- 动态候选（新增内容）的 `R[i,j]` 视为 0（见 §3.5）。排除已交互是**硬性谓词**，不允许用「把已交互排低」替代。

### 3.4 推荐理由的可核验依据字段（`reason_basis`）

每个 `/api/recommend` 的返回项除保留基线 `item_id/title/category/score/reason` 外，**必须新增 `reason_basis`**（数组，至少 1 条）。每条依据的字段名冻结如下：

| 字段 | 类型 | 约束 |
| --- | --- | --- |
| `reason_basis[].type` | string | `"itemknn_similarity"`（现有 60 个内容）或 `"new_item_fallback"`（动态新内容） |
| `reason_basis[].source_item_id` | string | 必须是 `items` 中**真实存在**的历史条目 id，且 `R[i, source_item_id] == 1`（该用户实际交互过） |
| `reason_basis[].similarity` | number | 实际的 ItemKNN 相似度（`ENGINE["rec"].S_` 的 `[source_item_id, 目标 item_id]` 值，4 位小数），不得编造 |
| `reason_basis[].contribution` | number | 实际分值贡献 = `similarity`（R 为 0/1）；全部 basis 的 `contribution` 之和与未舍入的 `score` 一致（容差 1e-6） |
| `reason_basis[].fallback_score` | number | 仅 `new_item_fallback`：实际回退分（`score` 同值） |
| `reason_basis[].fallback_rule` | string | 仅 `new_item_fallback`：确定性规则名（如「分类先验」），并须在实现中可复算 |
| `reason_basis[].matched_history_item_ids` | string[] | 仅 `new_item_fallback`：可为空；非空时每个 id 都是真实历史条目（`R[i,*]==1`） |

约束与核验：
- `source_item_id` 必须是**该用户真实交互过的历史条目**（`R[i, source_item_id] == 1`）——不是类别通用句。`similarity` 必须等于同一 ItemKNN 的 `S_` 实际值；
  `score` 是该候选的实际分值（`round(float(S[i, j]), 4)`，`app/main.py:86`）。`reason` 中出现的数字/条目标题必须来自 `reason_basis`（例如模板含 `source_item_id` 对应 `title` 与 `similarity`）。
- **禁止**`app/main.py:84` 现状中的无依据「与你关注方向相近的《{category}》内容」式理由；不得把未出现在 `reason_basis` 的数值/事实写进 `reason`。
- `new_item_fallback` 只用于无历史交互的新内容，必须写明 `fallback_score` 与 `fallback_rule`，其 `reason` 也必须引用该实际分值/规则，不能编造相似度。

### 3.5 发布通过后的动态候选、内容版本与缓存失效（F10）

当 `POST /api/publish` 的审计结果满足 `status == "ok" and label == "normal"`（`published=true`）：

1. **进入动态候选**：为 `text` 新建一条内容（`item_id` 取原 60 条后续编号，如 `i0061`；`title=text`，`category="用户投稿"`），追加到动态候选池 `ENGINE["dynamic_items"]`；
   对所有用户它 `R[i,new] == 0`，满足 §3.3 的候选谓词（可被推荐选中）；无交互时只能走 `new_item_fallback` 的 `reason_basis`。
2. **内容版本递增**：`ENGINE["content_version"]`（int，初值 0）`+1`；`/api/stats` 响应新增 `content_version` 字段；`/api/recommend` 每个元素也带同一 `content_version`。
3. **缓存失效（cache key 需带内容版本）**：缓存 key 必须是 **`f"{content_version}:{user_id}:{k}"`**（基线 `app/main.py:73` 的 `f"{user_id}:{k}"` 必须带上内容版本）；
   版本递增时清空旧缓存（`ENGINE["cache"].clear()`）。仅把 key 换成带版本不够时，还要旧 key 不可命中。`content_version` 在每次成功发布后变，旧版本响应不得复用。
4. 已验证/观测要求（Day 4 回归）：通过发布后 `items` 不再是 60（新增 1 条）、`content_version` 0→1、`cache_size` 0→...；再次 `recommend` 能看到新候选；未发布前的结果不能再返回。

### 3.6 发布被拦截时的行为

- `status != "ok"`（audit 降级）或 `label != "normal"`：`/api/publish` 返回 200，`{"audit": <audit-result>, "published": false}`（仍把 `{"text": text, **audit}` 追加 `ENGINE["audit"]`）。
  **不进入动态候选、不增加 `content_version`、不清缓存、推荐结果不变**；不得让被拦截文本出现在任何推荐中。
- `len(text) < 4`：仍走基线 `HTTPException(400, "text too short")`（§1.3），失败在 `moderate` 之前，不写 `ENGINE["audit"]`。
- 审核降级（`status:"degraded"`）一律 `published:false`（即使降级 label 为 normal），并在 audit 对象上保留 `error` 与 `attempts` 供查。
- 对比：拦截不 bump 版本、不 invalidate；只有通过且 `status=="ok"` 的发布才执行 §3.5。

### 3.7 Day 6 修复项 C01–C04（交接文档「第三轮剩余代码问题」）

本节记录 `3119d93` 之上按 `项目问题修改交接.md` §5 完成的四项代码修复。**全部为纯内存态行为，不改 `data/*.csv`，`snapshot_id` 不变；基础 60 条内容的 top-10 逐项不变（320/320 用户复算 0 偏差）。**

#### C01 新投稿有界曝光（`ml/recommend_service.py`）

- **问题**：连续投稿时所有动态内容回退分相同（`round(max+1.0, 4)`），排序退化为 `item_id` 升序，因此**最新一条排在最后**，11 条投稿后第 11 条进不了前十（实测动态占 10/10、个性化 0/10）。
- **修复**：回退分按「越新越高」加步长——第 `t` 条动态内容（`t` 从 0 起，越大越新）为
  `fallback_score = round(基准分 + DYNAMIC_SCORE_STEP * t, 4)`，`DYNAMIC_SCORE_STEP = 0.001`。
  同时单次返回里动态内容最多占 `MAX_DYNAMIC_SLOTS = 2` 个位置，保证个性化候选不被连续投稿挤空。
- **性质**：`t = 0`（只有 1 条动态内容）时与旧口径**逐位相同**，既有样例与断言不受影响。
- **验收**：u0025 追加 11 条投稿 → top-10 为 `i0071, i0070, i0007, i0017, i0022, i0019, i0032, i0042, i0012, i0052`；最新 `i0071` 第 1 位、动态占 2 位、个性化 8 位。320 用户全量：`missing_latest = []`、`dynamic_slots_over_limit = []`。回退分序列 `14.5374 → 14.5474` 严格单调，`t=0` 等于旧实现。

#### C02 有历史但零贡献的解释（`ml/recommend_service.py`）

- **问题**：`_itemknn_basis` 只保留 `S2[:, j] > 0` 的历史项。用户**有历史**、但目标内容与任何历史条目都没有正相似贡献时，`basis` 为空，代码误走「无历史用户」分支，输出 `你还没有历史互动记录，暂按内容编号顺序推荐。`（实测 `u0066`、`k=25` 的第 25 条）。
- **修复**：新增 `_has_history(i)` 判别，把两种情形分开：
  - 真的无历史（`R[i].sum() == 0`，如 `u0320`）→ 维持原 `_no_history_basis()` 与原文案；
  - 有历史但零贡献 → `_zero_contribution_basis(i)`：`source_item_id` 取该用户真实交互过的条目（`R[i,x]==1`，`item_id` 最小者，确定性），`similarity = contribution = 0.0`，理由为
    `你互动过的《{source}》与《{target}》暂无正向相似贡献（相似度 0.0000），按内容编号顺序展示。`
- **验收**：`u0066` k=25 第 25 条 → `i0004 / score 0.0 / source i0005`，`misreports_no_history = false`；`u0320` 三条仍为原文案且 `source_item_id = null`；320 用户 × k=25 全量扫描：**有历史却误报「没有历史互动记录」的用户 0 个**，零贡献分支命中 1 条（即 u0066）。

#### C03 推理服务故障不拖垮推荐（`ml/recommend_service.py`）

- **问题**：`reason = self.llm_explain(...)` 无保护，解释器抛异常会让整条 `/api/recommend` 500；返回 `None`/空串则把空理由写进响应。
- **修复**：`llm_explain` 调用包 try/except，异常或非字符串/空白结果一律**保留已生成的规则理由**（`base_reason`）；`explain_calls` 仍按实际调用计次。
- **验收**：解释器 `raise OSError` / 返回 `None` / 返回 `"   "` 三种情形，u0025 top-5 的 `reason` 与无解释器时**逐字相同**，`reason_basis` 完整，句末仍只有一个「。」。审核侧故障路径：`_post_json` 全程抛 `OSError`（不发出外网请求）→ `post_json_calls = 3`（最多三次含首次）、`status = degraded`、`attempts = 3`、`error = transport_error`、`published = false`，`content_version` 与 `items` 均不变。

#### C04 后端披露与证据可核对（`ml/llm_client.py`、`app/main.py`、`app/static/index.html`）

- **问题一（后端冒充）**：`PROFILES` 里没有 `mock` 键，`LLMClient.__init__` 回退到 `PROFILES["local"]`，于是 `/api/stats` 在 `LLM_BACKEND=mock` 下返回 `llm_model = "Qwen2.5-7B-Instruct"`，页头也照此显示，容易让人误认为真的调用了在线模型。
  - **修复**：`PROFILES` 新增 `"mock": ("", "mock-rules(离线规则, 非真实大模型)")`，回退目标改为 `PROFILES["mock"]`；新增 `LLMClient.is_mock` 属性；`/api/stats` 新增 `llm_is_mock` 布尔字段；页面按该字段显示「后端 mock（离线规则，非真实大模型）」，非 mock 时显示 `后端 {backend} · 模型 {model}`。
- **问题二（证据位置不可核对）**：审核记录表只显示 `text.slice(0,26)` 截断内容，长文本无法人工比对 `evidence_span`。
  - **修复**：`app/static/index.html` 新增 `auditFullText(text, span)`，完整显示原文并按 `evidence_span` 高亮切片，标注 `证据位置 [a, b) · 长度 n / 原文 m`；span 缺失或越界时明确提示，不做静默拼接。
- **验收**：`/api/stats` → `{llm_backend: "mock", llm_model: "mock-rules(离线规则, 非真实大模型)", llm_is_mock: true}`；900 条 `texts.csv` 全量审核：有证据 422 条、带 span 422 条，**`span` 越界/形状非法 0 条、`text[span[0]:span[1]] != evidence` 0 条**。

#### 回归边界（以上四项的共同约束）

| 检查 | 结果 |
| --- | --- |
| 320 用户基础 top-10 与 `round(S,4)` + `item_id` 排序逐项比对 | **0 偏差** |
| `cache_enabled × batch_enabled` 四组合输出 | **逐项一致** |
| `data/*.csv` | **未修改**，`snapshot_id` 不变 |
| 测试 | A **112 OK** / B **112 OK**（原 98 → +14：`test_recommend_service` +8、`test_app_integration` +6） |

---

## 4. 样例与证据（均可追溯）

- 最小请求/响应样例：`docs/samples/`（`login.*` / `publish.*` / `recommend.*` / `audit.*` / `stats.*`，含 `.404.`/`.blocked.`/`.too-short.` 错误样例，索引 `docs/samples/_index.json`）。
  全部来自 `reports/day-01/function-level-probe.json` 的**函数级实际返回值**；错误状态（404/400 的 `detail` 体）按源码 + FastAPI 默认推演（已在该索引注明）。
- 函数级探针：`reports/day-01/function-level-probe.json`（`status: function-level-only-not-http`）、脚本 `reports/day-01/function-level-probe.py`。
- HTTP 冒烟：`reports/day-01/http-smoke.json` / `.md`，状态 **blocked**：`python app/main.py` 退出 1（`ModuleNotFoundError: No module named 'fastapi'`），pip 安装 ProxyError 失败。
- 基线源码 SHA256 与退出码：`reports/baseline-audit-run.json`；缺陷清单：`tasks/day-01.md:63-77`、`docs/baseline-audit.md`（主 Agent 汇总时引用）。
