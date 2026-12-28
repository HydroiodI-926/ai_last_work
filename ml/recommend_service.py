"""Day 4 / 4.1-4.2 — 推荐核心服务（候选过滤 + 可核验理由依据 + 缓存/批量）。

跨线接口契约见 `reports/day-04/task-assignment.md` 的「跨线接口契约」；
冻结语义来自 `docs/api.md` §3.3-§3.5。本模块不依赖 fastapi，可直接被 app/main.py 与测试使用。

公共入口:
    RecommendService(items, R, topk=30, llm_explain=None, cache_enabled=True, batch_enabled=True)
    .recommend(user_id, k=10, timing=None) -> list[dict]
    .recommend_batch(requests) -> {"content_version": int, "results": [...]}
    .add_item(title, category="用户投稿") -> item dict

关键点（4.1 F09）:
  * 候选只允许 R[i,j] == 0（未交互）；score 降序，同分按 item_id 升序；
  * 每个返回项带 reason_basis（>=1 条），来源为真实的 topk 掩码相似度 S2
    （与 ItemKNN.score() 同一掩码，见 reports/perf/make_samples.py:21-30）；
  * 动态新内容走 new_item_fallback —— 规则名 new_item_priority（见 FALLBACK_RULE 与报告）。

C01–C03 补充（交接文档「第三轮剩余代码问题」）：
  * C01 新投稿有界曝光：回退分随「越新」单调 +0.001，且单次返回里动态内容最多占
    MAX_DYNAMIC_SLOTS 个位置 —— 最新投稿必进前十，个性化候选不被挤空；
  * C02 有历史但无正相似贡献：不再误用「无历史用户」文案，改为可核验的 0 相似度 basis；
  * C03 解释器失败降级：llm_explain 抛错/返回空时保留规则理由，不让推荐整体 500。
"""
import copy
import time

import numpy as np

try:
    import recommend as RC          # app / tests put ml/ on sys.path
except ImportError:                  # imported as package: ml.recommend_service
    from . import recommend as RC

FALLBACK_RULE = "new_item_priority"
DEFAULT_K = 10

# C01：动态新内容的有界曝光。
# 第 t 条动态内容（0 基，越新 t 越大）的回退分 = 基准分 + DYNAMIC_SCORE_STEP * t，
# 保证最新投稿一定排在其它动态内容之前；t=0 时与旧实现逐位相同。
# 单次返回里动态内容最多占 MAX_DYNAMIC_SLOTS 个位置，避免连续投稿把个性化候选整段挤掉。
DYNAMIC_SCORE_STEP = 0.001
MAX_DYNAMIC_SLOTS = 2


def masked_similarity(rec):
    """与 ItemKNN.score() 相同的 topk 掩码相似度 S2（reports/perf/make_samples.py:21-30 同式）。"""
    S = rec.S_.copy()
    for j in range(S.shape[0]):
        if rec.topk < S.shape[0]:
            keep = np.argsort(S[j])[::-1][:rec.topk]
            mask = np.zeros(S.shape[0], dtype=bool)
            mask[keep] = True
            S[j, ~mask] = 0.0
    return S


def rank_candidates(score_row, r_row, item_ids, k=DEFAULT_K):
    """在 R[i,j]==0 的候选中，按 (round(score,4) 降序, item_id 升序) 取前 k 的列下标。

    与 `docs/api.md:181` 的冻结契约字面一致：返回的 score 是 `round(...,4)`，
    因此排序键也用 round 后的值；未舍入值只在 round 后相等时才退化为 item_id 比较。
    """
    idx = [j for j in range(len(item_ids)) if r_row[j] == 0]
    idx.sort(key=lambda j: (-round(float(score_row[j]), 4), item_ids[j]))
    return idx[:max(0, int(k))]


class RecommendService:
    """推荐核心服务。

    Args:
        items: 基础内容 dict 列表（顺序与 R 的列一致）
        R: (n_users, n_items) 0/1 ndarray（用 copy，不修改调用方的数组）
        topk: ItemKNN 的 topk（默认 30）
        llm_explain: callable(user_id, title, reason) -> str 或 None
        cache_enabled: 是否读写 self.cache（G2 True / G1 False）
        batch_enabled: 是否复用掩码相似度/按用户行缓存（G2 True / G1 False）
    """

    def __init__(self, items, R, topk=30, llm_explain=None,
                 cache_enabled=True, batch_enabled=True):
        self.items = [dict(it) for it in items]
        self._n_base = len(self.items)
        self.R = np.array(R, dtype=np.float32, copy=True)
        self.topk = int(topk)
        self.llm_explain = llm_explain
        self.cache_enabled = bool(cache_enabled)
        self.batch_enabled = bool(batch_enabled)
        self.content_version = 0
        self.dynamic_items = []
        self.cache = {}
        self.rec = RC.ItemKNN(topk=self.topk).fit(self.R)
        # internal caches for the "optimization on" path (never used when batch_enabled=False)
        self._s2 = None
        self._score_matrix_cache = None

    # ---------- internal scoring helpers ----------
    def _ensure_s2(self):
        # batch_enabled=False = 优化关（G1 基线路径）: 每次调用重新算掩码相似度，不跨请求缓存。
        if not self.batch_enabled:
            return masked_similarity(self.rec)
        if self._s2 is None:
            self._s2 = masked_similarity(self.rec)
        return self._s2

    def _score_matrix(self, S2):
        """float64 精确累加的评分矩阵 S = R64 @ S2_64（S2 仍是 float32 掩码相似度）。

        目的：让 `sum(reason_basis[].contribution)` 与未舍入 score 的差 ≤1e-12，
        严格满足 docs/api.md §3.4 的 1e-6 容差（原 float32 `rec.score(R)` 在
        3200 个 top-10 候选上最大差 2.593e-6、122 项 >1e-6、6 项 >2e-6，
        11/3079 项 4 位舍入差 0.0001 —— V1 验收失败点）。
        """
        return self.R.astype(np.float64) @ S2.astype(np.float64)

    def _score_and_s2(self, i):
        """返回 (float64 的 score 行, 该行对应的 S2)。

        batch_enabled=True : 按内容版本缓存整张 S 矩阵（与 `_s2` 一起，`add_item` 清）；
        batch_enabled=False: 每次请求重新算 masked_similarity + 全矩阵 R64 @ S2_64（G1 baseline 路径）。
        两路径同一算法 → 输出逐字节一致（same-semantic guard）。
        """
        if self.batch_enabled:
            if self._s2 is None:
                self._s2 = masked_similarity(self.rec)
                self._score_matrix_cache = None
            if self._score_matrix_cache is None:
                self._score_matrix_cache = self._score_matrix(self._s2)
            return self._score_matrix_cache[i], self._s2
        S2 = masked_similarity(self.rec)
        S = self._score_matrix(S2)
        return S[i], S2

    def _score_row(self, i):
        """兼容内部/测试入口：返回用户 i 的 float64 score 行。"""
        return self._score_and_s2(i)[0]

    def _fallback_base_score(self, i, Srow):
        """new_item_priority 的基准回退分 = round(max(基础候选未舍入 score) + 1.0, 4)。"""
        base = [j for j in range(self._n_base) if self.R[i, j] == 0]
        m = max(float(Srow[j]) for j in base) if base else 0.0
        return round(m + 1.0, 4)

    def _fallback_score(self, i, Srow, ordinal=0):
        """C01：第 ordinal 条动态内容（0 基，越新越大）的回退分 = 基准 + 0.001 * ordinal。

        ordinal=0 与旧实现逐位相同（round(max + 1.0, 4)），既有样例与断言不受影响；
        越新的内容分越高，避免「同分按 item_id 升序」把最新投稿挤到候选末尾。
        """
        return round(self._fallback_base_score(i, Srow) + DYNAMIC_SCORE_STEP * int(ordinal), 4)

    def _has_history(self, i):
        """该用户是否有任何历史交互（C02 用来区分「无历史」与「有历史但零贡献」）。"""
        return bool(float(self.R[i].sum()) > 0.0)

    @staticmethod
    def _pick_source(i, R, items):
        """new_item_fallback 的 source: 该用户 R[i,x]==1 的历史 item 中 item_id 最小者 (可 null)。"""
        hist = [x for x in np.where(R[i] > 0)[0].tolist()]
        if not hist:
            return None
        x = min(hist, key=lambda q: items[q]["item_id"])
        return x

    # ---------- basis / reason ----------
    def _itemknn_basis(self, i, j, S2):
        ks = np.where((self.R[i] > 0) & (S2[:, j] > 0))[0].tolist()
        ks.sort(key=lambda x: (-float(S2[x, j]), self.items[x]["item_id"]))
        return [{
            "type": "itemknn_similarity",
            "source_item_id": self.items[x]["item_id"],
            "source_title": self.items[x]["title"],
            "similarity": round(float(S2[x, j]), 4),
            "contribution": float(S2[x, j]),
        } for x in ks]

    def _no_history_basis(self):
        # u0320 无任何历史交互时的合法退化 basis（contract 允许 source_item_id = null）
        return [{"type": "itemknn_similarity", "source_item_id": None, "source_title": None,
                 "similarity": 0.0, "contribution": 0.0}]

    def _zero_contribution_basis(self, i):
        """C02：用户有历史，但目标内容与任何历史条目都没有正相似贡献（score == 0.0）。

        与「无历史用户」严格区分：source 必须是该用户真实交互过的条目（R[i,x]==1，
        取 item_id 最小者，确定性），similarity/contribution 都是真实的 0.0，
        理由不再复用「你还没有历史互动记录」这句（原实现把两种情形混为一谈）。
        """
        x = self._pick_source(i, self.R, self.items)
        return [{
            "type": "itemknn_similarity",
            "source_item_id": self.items[x]["item_id"],
            "source_title": self.items[x]["title"],
            "similarity": 0.0,
            "contribution": 0.0,
        }]

    def _fallback_basis(self, i, j, fs):
        x = self._pick_source(i, self.R, self.items)
        sid = self.items[x]["item_id"] if x is not None else None
        stitle = self.items[x]["title"] if x is not None else None
        matched = [sid] if sid is not None else []
        return [{
            "type": "new_item_fallback",
            "source_item_id": sid,
            "source_title": stitle,
            "similarity": 0.0,
            "contribution": fs,
            "fallback_score": fs,
            "fallback_rule": FALLBACK_RULE,
            "matched_history_item_ids": matched,
        }]

    @staticmethod
    def _reason_itemknn(basis, target_title):
        """N04 冻结文案：句末只有一个「。」，句内不出现第二个「。」。

        n >= 2: 你互动过的《{source}》等 {n} 条历史内容与《{target}》相似（最高相似度 {s:.4f}），因此为你推荐。
        n == 1: 你互动过的《{source}》与《{target}》相似（相似度 {s:.4f}），因此为你推荐。
        """
        top = basis[0]
        if len(basis) >= 2:
            return ("你互动过的《%s》等 %d 条历史内容与《%s》相似（最高相似度 %.4f），因此为你推荐。"
                    % (top["source_title"], len(basis), target_title, float(top["similarity"])))
        return ("你互动过的《%s》与《%s》相似（相似度 %.4f），因此为你推荐。"
                % (top["source_title"], target_title, float(top["similarity"])))

    @staticmethod
    def _reason_fallback(title, basis):
        b = basis[0]
        if b.get("source_title"):
            return ("新发布内容《%s》按 %s 规则优先展示（fallback_score %.4f），"
                    "参考你互动过的《%s》。" % (title, b["fallback_rule"], float(b["fallback_score"]),
                                                   b["source_title"]))
        return ("新发布内容《%s》按 %s 规则优先展示（fallback_score %.4f）。"
                % (title, b["fallback_rule"], float(b["fallback_score"])))

    @staticmethod
    def _reason_no_history():
        return "你还没有历史互动记录，暂按内容编号顺序推荐。"

    @staticmethod
    def _reason_zero_contribution(basis, target_title):
        """C02 文案：句末只有一个「。」，点明「有历史、但该内容无正向相似贡献」。"""
        top = basis[0]
        return ("你互动过的《%s》与《%s》暂无正向相似贡献（相似度 %.4f），按内容编号顺序展示。"
                % (top["source_title"], target_title, float(top["similarity"])))

    # ---------- public: recommend ----------
    def recommend(self, user_id, k=DEFAULT_K, timing=None):
        t_start = time.perf_counter()
        i = int(user_id[1:]) - 1
        if i < 0 or i >= self.R.shape[0]:
            raise ValueError("unknown user_id: %r" % (user_id,))
        k = int(k)
        # N06-1: k 必须 >= 0。原实现直接把 k 传给 cand[:k]，
        # k=-1 会被 Python 负数切片解释为「去掉末尾 1 个」而返回错误条数（实测 25 条）。
        if k < 0:
            raise ValueError("k must be >= 0")

        cache_hit = False
        cache_ms = 0.0
        if self.cache_enabled:
            tc = time.perf_counter()
            ckey = "%d:%s:%d" % (self.content_version, user_id, k)
            hit = self.cache.get(ckey)
            cache_ms += (time.perf_counter() - tc) * 1000.0
            if hit is not None:
                cache_hit = True
                if timing is not None:
                    timing.update({"cache_ms": round(cache_ms, 3), "score_ms": 0.0,
                                   "rank_ms": 0.0, "reason_ms": 0.0, "explain_calls": 0,
                                   "cache_hit": True, "content_version": self.content_version})
                # N06-2: 缓存里存的是可变的 list[dict]（reason_basis 还是嵌套结构），
                # 直接返回会让调用方改到缓存本体（实测把 score 改成 -999 会被持久化）。
                # 命中时返回深拷贝，保证「调用方改返回值不影响缓存」。
                return copy.deepcopy(hit)

        # score stage (float64 exact accumulation; also yields S2 used by reason_basis)
        ts = time.perf_counter()
        Srow, S2 = self._score_and_s2(i)
        score_ms = (time.perf_counter() - ts) * 1000.0

        # rank stage: candidate predicate R[i,j]==0, score desc, tie item_id asc
        tr = time.perf_counter()
        n_now = len(self.items)
        has_dynamic = n_now > self._n_base
        # C01：动态内容按「越新分越高」的回退分参与排序；第 0 条与旧实现逐位相同。
        fs_map = ({j: self._fallback_score(i, Srow, j - self._n_base)
                   for j in range(self._n_base, n_now)} if has_dynamic else {})
        # effective scores: base rows use raw score; dynamic items use fallback_score
        eff = [float(Srow[j]) if j < self._n_base else float(fs_map[j]) for j in range(n_now)]
        cand = [j for j in range(n_now) if self.R[i, j] == 0]
        # 排序键 = 返回给用户的 4 位 score（docs/api.md:181「同分按 item_id 升序」；
        # score 在同一契约里定义为 round(float(S[i,j]),4)）。若用未舍入 float64 排序，
        # 会出现「返回的 4 位 score 相同却没按 item_id 升序」（N05：u0175/u0192/u0300）。
        cand.sort(key=lambda j: (-round(eff[j], 4), self.items[j]["item_id"]))
        # C01：动态内容单次最多占 MAX_DYNAMIC_SLOTS 个位置。排序里最新投稿分最高，
        # 因此配额内一定包含它；个性化候选不会被连续投稿整段挤掉。
        top = []
        dyn_used = 0
        if k > 0:
            for j in cand:
                if j >= self._n_base:
                    if dyn_used >= MAX_DYNAMIC_SLOTS:
                        continue
                    dyn_used += 1
                top.append(j)
                if len(top) >= k:
                    break
        rank_ms = (time.perf_counter() - tr) * 1000.0

        # reason stage (basis + llm_explain)
        trs = time.perf_counter()
        explain_calls = 0
        out = []
        for j in top:
            if j >= self._n_base:
                basis = self._fallback_basis(i, j, fs_map[j])
                base_reason = self._reason_fallback(self.items[j]["title"], basis)
                sval = float(fs_map[j])
            else:
                basis = self._itemknn_basis(i, j, S2)
                if basis:
                    base_reason = self._reason_itemknn(basis, self.items[j]["title"])
                elif self._has_history(i):
                    # C02：有历史、但目标内容与任何历史条目都无正相似贡献。
                    # 原实现把它和「无历史用户」混为一谈，误报「你还没有历史互动记录」。
                    basis = self._zero_contribution_basis(i)
                    base_reason = self._reason_zero_contribution(basis, self.items[j]["title"])
                else:  # 无历史交互（u0320）：合法退化 basis，source_item_id=null
                    basis = self._no_history_basis()
                    base_reason = self._reason_no_history()
                sval = float(Srow[j])
            reason = base_reason
            if self.llm_explain is not None:
                # C03：解释器异常/空串不得让整条推荐失败，保留已生成的规则理由。
                try:
                    got = self.llm_explain(user_id, self.items[j]["title"], base_reason)
                except Exception:
                    got = None
                explain_calls += 1
                if isinstance(got, str) and got.strip():
                    reason = got
            out.append({
                "item_id": self.items[j]["item_id"],
                "title": self.items[j]["title"],
                "category": self.items[j]["category"],
                "score": round(sval, 4),
                "reason": reason,
                "reason_basis": basis,
                "content_version": self.content_version,
            })
        reason_ms = (time.perf_counter() - trs) * 1000.0

        if self.cache_enabled:
            tc = time.perf_counter()
            # N06-2: 存快照而不是 out 本身；否则 miss 时返回的 out 与缓存是同一对象，
            # 调用方改返回值仍会污染缓存（命中时的 deepcopy 只挡住了第二条路径）。
            self.cache[ckey] = copy.deepcopy(out)
            cache_ms += (time.perf_counter() - tc) * 1000.0

        if timing is not None:
            timing.update({"cache_ms": round(cache_ms, 3), "score_ms": round(score_ms, 3),
                           "rank_ms": round(rank_ms, 3), "reason_ms": round(reason_ms, 3),
                           "explain_calls": int(explain_calls), "cache_hit": bool(cache_hit),
                           "content_version": self.content_version})
        return out

    # ---------- public: recommend_batch ----------
    def recommend_batch(self, requests):
        """requests: [{"request_id","user_id","k"}, ...] -> {"content_version","results":[...]}"""
        reqs = list(requests)
        results = []
        if self.batch_enabled:
            # 唯一用户一次性矩阵评分复用：_score_matrix_cache 在 service 生命周期内复用
            seen = set()
            for q in reqs:
                u = q["user_id"]
                if u not in seen:
                    seen.add(u)
                    i = int(u[1:]) - 1
                    if i < 0 or i >= self.R.shape[0]:
                        raise ValueError("unknown user_id: %r" % (u,))
                    self._score_row(i)   # warm the score-matrix cache (reused below)
        for q in reqs:
            items = self.recommend(q["user_id"], int(q.get("k", DEFAULT_K)))
            results.append({"request_id": q.get("request_id"), "user_id": q["user_id"],
                            "k": int(q.get("k", DEFAULT_K)), "items": items})
        return {"content_version": self.content_version, "results": results}

    # ---------- public: add_item ----------
    def add_item(self, title, category="用户投稿"):
        """追加动态内容：新 item_id i{序号:04d}、R 零列、rec.S_ 零行列、version+1、cache.clear()。"""
        new_id = "i%04d" % (len(self.items) + 1)
        item = {"item_id": new_id, "title": title, "category": category,
                "owner_id": None, "created_ts": None}
        self.items.append(item)
        self.dynamic_items.append(item)

        n = self.R.shape[0]
        self.R = np.hstack([self.R, np.zeros((n, 1), dtype=self.R.dtype)])

        m = self.rec.S_.shape[0]
        newS = np.zeros((m + 1, m + 1), dtype=self.rec.S_.dtype)
        newS[:m, :m] = self.rec.S_
        self.rec.S_ = newS

        self.content_version += 1
        self.cache.clear()           # in-place, APP 持有同一 dict 引用
        self._s2 = None
        self._score_matrix_cache = None
        return item
