"""Day 4 / 4.1-4.2 — 推荐核心服务 RecommendService 的测试。

覆盖：候选过滤（F09 对照）、排序与 tie-break、reason_basis 逐项复算、动态 new_item_fallback、
单条 vs 批量、缓存命中/失效、cache_enabled × batch_enabled 四组合语义一致、explain 调用次数。

运行（cwd = ai_last_work-A）:
    python -m unittest tests.test_recommend_service -v
"""
import copy
import json
import os
import sys
import unittest

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ML_DIR = os.path.join(ROOT, "ml")
if ML_DIR not in sys.path:
    sys.path.insert(0, ML_DIR)

import data as D  # noqa: E402
import recommend as RC  # noqa: E402
from recommend_service import RecommendService, masked_similarity, rank_candidates  # noqa: E402

_CACHE = {}


def _base():
    """Load data once: d, R, rec, S(float64 exact), S32(legacy float32 rec.score), S2."""
    if "d" not in _CACHE:
        d = D.load_all(os.path.join(ROOT, "data"))
        R = D.build_matrix(d["inter"], len(d["users"]), len(d["items"]))
        rec = RC.ItemKNN(topk=30).fit(R)
        S2 = masked_similarity(rec)
        S = R.astype(np.float64) @ S2.astype(np.float64)   # 服务实际口径：float64 精确累加
        S32 = rec.score(R)                                  # 旧 float32 口径，仅用于对照
        _CACHE.update({"d": d, "R": R, "rec": rec, "S": S, "S32": S32, "S2": S2})
    return _CACHE["d"], _CACHE["R"], _CACHE["rec"], _CACHE["S"], _CACHE["S2"]


def _S32():
    _base()
    return _CACHE["S32"]


def _new_service(**kw):
    d, R, _, _, _ = _base()
    return RecommendService([dict(it) for it in d["items"]], R, topk=30, **kw)


def _jid(item_id):
    return int(item_id[1:]) - 1


class F09CandidateFilterTest(unittest.TestCase):

    def test_candidates_are_uninteracted(self):
        d, R, _, S, _ = _base()
        svc = _new_service()
        for uid in ("u0025", "u0033", "u0010", "u0217"):
            out = svc.recommend(uid, 10)
            i = int(uid[1:]) - 1
            self.assertTrue(len(out) > 0)
            for x in out:
                self.assertEqual(R[i, _jid(x["item_id"])], 0,
                                 "%s recommends interacted item %s" % (uid, x["item_id"]))
            self.assertEqual(len(out), min(10, int((R[i] == 0).sum())))

    def test_u0001_fully_interacted_has_no_candidate(self):
        """u0001 的 R 行 60/60 全交互 -> F09 修好后候选空 []（原版 F09 会给 10 条已交互）。"""
        d, R, _, S, _ = _base()
        i = 0
        self.assertEqual(int(R[i].sum()), 60)
        self.assertEqual(_new_service().recommend("u0001", 10), [])

    def test_original_f09_predicate_would_return_all_interacted(self):
        """对照原版 app/main.py:79 的 `R[i,j] > 0`：u0001 的 10 条全是已交互（F09 症状）。"""
        d, R, _, S, _ = _base()
        i = 0
        old = [int(j) for j in np.argsort(S[i])[::-1] if R[i, j] > 0][:10]
        self.assertEqual(len(old), 10)
        self.assertTrue(all(R[i, j] == 1 for j in old))
        # 修好的候选谓词 R[i,j]==0：u0001 一个候选都没有
        new = rank_candidates(S[i], R[i], [it["item_id"] for it in d["items"]], 10)
        self.assertEqual(new, [])

    def test_rank_helper_tie_break_item_id_asc(self):
        score = np.array([2.0, 1.0, 1.0, 1.0, 0.5])
        r = np.zeros(5, dtype=np.float32)
        ids = ["i0005", "i0004", "i0002", "i0003", "i0001"]
        got = [ids[j] for j in rank_candidates(score, r, ids, 3)]
        # 2.0 的 i0005 第一；1.0 三个并列按 item_id 升序 i0002,i0003,i0004
        self.assertEqual(got, ["i0005", "i0002", "i0003"])

    def test_returned_order_is_score_desc_then_item_id(self):
        d, R, _, _, _ = _base()
        svc = _new_service()
        for uid in ("u0025", "u0033"):
            out = svc.recommend(uid, 10)
            keys = [(-x["score"], x["item_id"]) for x in out]
            self.assertEqual(keys, sorted(keys))
            # 相邻同分必须 item_id 升序
            for a, b in zip(out, out[1:]):
                if a["score"] == b["score"]:
                    self.assertLess(a["item_id"], b["item_id"])

    def test_all_users_no_interacted_candidate(self):
        d, R, _, S, _ = _base()
        ids = [it["item_id"] for it in d["items"]]
        for i in range(R.shape[0]):
            for j in rank_candidates(S[i], R[i], ids, 10):
                self.assertEqual(R[i, j], 0)

    def test_order_uses_rounded_score_then_item_id(self):
        """N05：排序键必须是「返回给用户的 4 位 score」再 tie-break item_id。

        `docs/api.md:181` 冻结「按 score 降序，同分按 item_id 升序」，而同文档把 score 定义为
        `round(float(S[i,j]),4)`。若用未舍入 float64 排序，会出现「4 位 score 相同却没按 item_id 升序」。
        修复前有 3 个用户违规：u0175 / u0192 / u0300。
        """
        d, R, _, _, _ = _base()
        svc = _new_service()
        bad = []
        for i in range(R.shape[0]):
            uid = "u%04d" % (i + 1)
            out = svc.recommend(uid, 10)
            keys = [(-x["score"], x["item_id"]) for x in out]
            if keys != sorted(keys):
                bad.append((uid, [k for k in keys]))
        self.assertEqual(bad, [], "320 用户 top10 中排序违规：%r" % (bad[:5],))

    def test_order_regression_u0175_u0192_u0300(self):
        """N05 回归：修复前这三个用户的 4 位同分项未按 item_id 升序。

        修复前（未舍入 float64 排序）：
          u0175: i0029(7.350748→7.3507) 在 i0018(7.350733→7.3507) 之前
          u0192: i0059(6.065322→6.0653) 在 i0049(6.065318→6.0653) 之前
          u0300: i0028(2.652633→2.6526) 在 i0013(2.652594→2.6526) 之前
        修复后：同分项按 item_id 升序（i0018 在 i0029 前、i0049 在 i0059 前、i0013 在 i0028 前）。
        """
        svc = _new_service()
        expect_before = {
            "u0175": ("i0029", "i0018"),
            "u0192": ("i0059", "i0049"),
            "u0300": ("i0028", "i0013"),
        }
        for uid, (first, second) in expect_before.items():
            out = svc.recommend(uid, 10)
            ids = [x["item_id"] for x in out]
            self.assertIn(first, ids)
            self.assertIn(second, ids)
            # 两者 score 的 4 位值相同
            s = {x["item_id"]: x["score"] for x in out}
            self.assertEqual(s[first], s[second])
            # 修复后：item_id 小的在前
            self.assertLess(ids.index(second), ids.index(first),
                            "%s: %s 应在 %s 前（N05）" % (uid, second, first))
            keys = [(-x["score"], x["item_id"]) for x in out]
            self.assertEqual(keys, sorted(keys))

    def test_order_membership_unchanged_for_three_users(self):
        """N05 说明：只改顺序，top10 成员不变（第 10 名附近没有新的同分替换）。"""
        d, R, _, S, _ = _base()
        ids = [it["item_id"] for it in d["items"]]
        for uid in ("u0175", "u0192", "u0300"):
            i = int(uid[1:]) - 1
            cand = [j for j in range(len(ids)) if R[i, j] == 0]
            old = [ids[j] for j in sorted(cand, key=lambda j: (-float(S[i, j]), ids[j]))[:10]]
            new = [x["item_id"] for x in _new_service().recommend(uid, 10)]
            self.assertEqual(set(old), set(new), "%s: 成员发生变化" % uid)

    def test_rank_helper_uses_rounded_score(self):
        """N06-4：rank_candidates 与对外语义一致 —— 按 round(score,4) 排序。"""
        ids = ["i0001", "i0002"]
        # 未舍入 1.00004 > 1.00003，但 round(...,4) 都是 1.0 -> 必须按 item_id 升序
        score = np.array([1.00004, 1.00003])
        r = np.zeros(2, dtype=np.float32)
        got = [ids[j] for j in rank_candidates(score, r, ids, 2)]
        self.assertEqual(got, ["i0001", "i0002"])


class KArgumentTest(unittest.TestCase):
    """N06-1：k 的边界。原实现 k=-1 会因 Python 负数切片返回错误条数（实测 25 条）。"""

    def test_negative_k_raises(self):
        svc = _new_service()
        with self.assertRaises(ValueError):
            svc.recommend("u0025", -1)

    def test_zero_k_returns_empty(self):
        self.assertEqual(_new_service().recommend("u0025", 0), [])

    def test_huge_k_returns_all_candidates(self):
        d, R, _, _, _ = _base()
        i = 24  # u0025
        n_cand = int((R[i] == 0).sum())
        out = _new_service().recommend("u0025", 1000)
        self.assertEqual(len(out), n_cand)
        self.assertGreater(len(out), 10)

    def test_k_upper_bound_is_candidate_count(self):
        d, R, _, _, _ = _base()
        i = 24
        n_cand = int((R[i] == 0).sum())
        self.assertEqual(len(_new_service().recommend("u0025", n_cand)), n_cand)


class CacheIsolationTest(unittest.TestCase):
    """N06-2：缓存不能把可变对象直接交给调用方（改返回值不能污染缓存）。"""

    def test_mutating_miss_result_does_not_pollute_cache(self):
        svc = _new_service()
        out = svc.recommend("u0025", 5)          # miss，返回新构造的 list
        baseline_score = out[0]["score"]
        out[0]["score"] = -999
        out[0]["item_id"] = "HACK"
        out[0]["reason_basis"][0]["contribution"] = -1
        again = svc.recommend("u0025", 5)        # hit
        self.assertEqual(again[0]["score"], baseline_score)
        self.assertNotEqual(again[0]["item_id"], "HACK")
        self.assertGreater(again[0]["reason_basis"][0]["contribution"], 0)

    def test_mutating_hit_result_does_not_pollute_cache(self):
        svc = _new_service()
        svc.recommend("u0025", 5)
        hit = svc.recommend("u0025", 5)
        baseline = hit[0]["score"]
        hit[0]["score"] = -777
        self.assertEqual(svc.recommend("u0025", 5)[0]["score"], baseline)

    def test_returned_objects_are_not_shared(self):
        svc = _new_service()
        a = svc.recommend("u0033", 5)
        b = svc.recommend("u0033", 5)
        self.assertIsNot(a, b)
        self.assertIsNot(a[0], b[0])
        self.assertEqual(a, b)                   # 内容仍相等


class ReasonBasisTest(unittest.TestCase):

    def test_u0025_matches_single_response_sample_except_reason_redaction(self):
        """N04: 与 sample 的 item_id/score/reason_basis 一致；reason 必须等于冻结的 N04 新格式。

        样例由 reports/perf/make_samples.py 生成。另按首条历史来源独立核查理由。
        """
        d, R, _, _, _ = _base()
        with open(os.path.join(ROOT, "reports", "perf", "single_response_sample.json"),
                  encoding="utf-8") as f:
            sample = json.load(f)["response"]
        out = _new_service().recommend("u0025", 10)
        self.assertEqual([x["item_id"] for x in out], [x["item_id"] for x in sample])
        self.assertEqual([x["score"] for x in out], [x["score"] for x in sample])
        self.assertEqual([x["reason_basis"] for x in out], [x["reason_basis"] for x in sample])
        for x in out:
            b = x["reason_basis"]; top = b[0]
            exp = ("你互动过的《%s》等 %d 条历史内容与《%s》相似（最高相似度 %.4f），因此为你推荐。"
                   % (top["source_title"], len(b), x["title"], float(top["similarity"])))
            self.assertEqual(x["reason"], exp)

    def test_reason_basis_recompute(self):
        d, R, rec, S, S2 = _base()
        svc = _new_service()
        for uid in ("u0025", "u0033", "u0010"):
            i = int(uid[1:]) - 1
            out = svc.recommend(uid, 10)
            for x in out:
                j = _jid(x["item_id"])
                self.assertEqual(x["score"], round(float(S[i, j]), 4))
                self.assertEqual(x["content_version"], 0)
                self.assertGreaterEqual(len(x["reason_basis"]), 1)
                b = x["reason_basis"]
                self.assertTrue(all(z["type"] == "itemknn_similarity" for z in b))
                total = 0.0
                for z in b:
                    xidx = _jid(z["source_item_id"])
                    self.assertEqual(R[i, xidx], 1)             # source 真实且该用户交互过
                    self.assertGreater(float(S2[xidx, j]), 0.0)
                    self.assertEqual(z["similarity"], round(float(S2[xidx, j]), 4))
                    self.assertEqual(z["contribution"], float(S2[xidx, j]))
                    self.assertEqual(z["source_title"], d["items"][xidx]["title"])
                    total += z["contribution"]
                # 精确的“未舍入 score”是 float64 的 R@S2 行点积 == sum(contribution)。
                # 服务（G1/G2 同式）用 float64 精确累加 S = R64 @ S2_64，故与 sum(contribution)
                # 的差应为 0（实测 3069 项 max diff 0.0），严格满足 docs/api.md §3.4 的 1e-6。
                f64 = float(np.dot(R[i].astype(np.float64), S2[:, j].astype(np.float64)))
                self.assertLessEqual(abs(total - f64), 1e-12)
                self.assertLessEqual(abs(total - float(S[i, j])), 1e-6)
                # basis 排序：按未舍入的 (-S2[x,j], item_id)（不是按 4 位舍入值）
                exp = sorted([int(x) for x in np.where((R[i] > 0) & (S2[:, j] > 0))[0]],
                             key=lambda x: (-float(S2[x, j]), d["items"][x]["item_id"]))
                self.assertEqual([z["source_item_id"] for z in b],
                                 [d["items"][x]["item_id"] for x in exp])
                # 理由引用 basis 的最高相似度与标题
                self.assertIn(b[0]["source_title"], x["reason"])
                self.assertIn("%.4f" % float(b[0]["similarity"]), x["reason"])
                self.assertIn(x["title"], x["reason"])          # N04: 点出被推荐目标
                self.assertNotIn("与你关注方向相近", x["reason"])
                self.assertNotIn("。，", x["reason"])
                self.assertNotIn("。所以", x["reason"])
                self.assertNotIn("关注你互动过", x["reason"])
                self.assertEqual(x["reason"].count("。"), 1)     # 句末只有一个「。」
                if len(b) == 1:
                    self.assertNotIn("等 1 条", x["reason"])
                    self.assertIn("》与《", x["reason"])
                else:
                    self.assertIn("》等 %d 条历史内容与《" % len(b), x["reason"])

    def test_no_history_user_u0320_basis_is_null_source(self):
        d, R, _, S, _ = _base()
        out = _new_service().recommend("u0320", 10)
        self.assertEqual([x["item_id"] for x in out], ["i%04d" % (j + 1) for j in range(10)])
        for x in out:
            self.assertEqual(x["score"], 0.0)
            self.assertEqual(len(x["reason_basis"]), 1)
            z = x["reason_basis"][0]
            self.assertEqual(z["type"], "itemknn_similarity")
            self.assertIsNone(z["source_item_id"])   # contract: 无历史交互时允许 null
            self.assertEqual(z["similarity"], 0.0)
            self.assertEqual(z["contribution"], 0.0)
            self.assertEqual(x["reason"], "你还没有历史互动记录，暂按内容编号顺序推荐。")
            self.assertEqual(x["reason"].count("。"), 1)

    def test_reason_has_no_duplicated_punctuation_or_template(self):
        """N04: itemknn(多/单) / fallback(有源/无源) / no-history 五类 reason 都是冻结格式且只有一个「。」。"""
        svc = _new_service()
        seen = {"multi": 0, "single": 0, "no_hist": 0}
        for uid in ("u0025", "u0033", "u0010", "u0277", "u0002", "u0320"):
            for x in svc.recommend(uid, 10):
                r = x["reason"]; b = x["reason_basis"]; top = b[0]
                self.assertEqual(r.count("。"), 1, r)
                for bad in ("。，", "。所以", "关注你互动过", "与你关注方向相近"):
                    self.assertNotIn(bad, r)
                if top["type"] == "itemknn_similarity":
                    if top["source_item_id"] is None:
                        self.assertEqual(r, "你还没有历史互动记录，暂按内容编号顺序推荐。")
                        seen["no_hist"] += 1
                        continue
                    self.assertIn(x["title"], r)
                    self.assertIn(top["source_title"], r)
                    self.assertIn("%.4f" % float(top["similarity"]), r)
                    if len(b) == 1:
                        self.assertEqual(
                            r, "你互动过的《%s》与《%s》相似（相似度 %.4f），因此为你推荐。"
                               % (top["source_title"], x["title"], float(top["similarity"])))
                        self.assertNotIn("等 1 条", r)
                        seen["single"] += 1
                    else:
                        self.assertEqual(
                            r, "你互动过的《%s》等 %d 条历史内容与《%s》相似（最高相似度 %.4f），因此为你推荐。"
                               % (top["source_title"], len(b), x["title"], float(top["similarity"])))
                        seen["multi"] += 1
        self.assertGreater(seen["multi"], 0)
        self.assertGreater(seen["single"], 0)
        self.assertGreater(seen["no_hist"], 0)

        # fallback(有源 u0025 / 无源 u0320)
        svc.add_item("测试新内容")
        fb = {"with_src": 0, "without_src": 0}
        for uid in ("u0025", "u0320"):
            out = svc.recommend(uid, 10)
            x = next(y for y in out if y["item_id"] == "i0061")
            r = x["reason"]; top = x["reason_basis"][0]
            self.assertEqual(r.count("。"), 1, r)
            for bad in ("。，", "。所以", "关注你互动过"):
                self.assertNotIn(bad, r)
            if top["source_title"] is None:
                self.assertEqual(
                    r, "新发布内容《%s》按 %s 规则优先展示（fallback_score %.4f）。"
                       % (x["title"], top["fallback_rule"], float(top["fallback_score"])))
                fb["without_src"] += 1
            else:
                self.assertEqual(
                    r, "新发布内容《%s》按 %s 规则优先展示（fallback_score %.4f），参考你互动过的《%s》。"
                       % (x["title"], top["fallback_rule"], float(top["fallback_score"]), top["source_title"]))
                fb["with_src"] += 1
        self.assertEqual(fb, {"with_src": 1, "without_src": 1})

    def test_all_users_top10_contribution_sum_within_1e6(self):
        """V1 验收：全部用户 top-10（3079 项）的 sum(contribution) 与 float(score) 差 ≤1e-6，0 违规。

        服务用 float64 精确累加 S = R64 @ S2_64；旧 float32 `rec.score(R)` 口径下曾有
        122/3079 >1e-6、6/3079 >2e-6（max 2.593e-6）、11/3079 的 4 位舍入差 0.0001。
        """
        d, R, rec, S, S2 = _base()
        svc = _new_service()
        n = 0
        worst = 0.0
        violations = []
        for i in range(R.shape[0]):
            out = svc.recommend("u%04d" % (i + 1), 10)
            for x in out:
                j = _jid(x["item_id"])
                total = sum(float(z["contribution"]) for z in x["reason_basis"])
                diff = abs(total - float(S[i, j]))
                n += 1
                worst = max(worst, diff)
                if diff > 1e-6:
                    violations.append((i + 1, x["item_id"], total, float(S[i, j]), diff))
                # score 必须是 float64 口径的 4 位舍入
                self.assertEqual(x["score"], round(float(S[i, j]), 4))
        self.assertEqual(violations, [])
        self.assertEqual(n, 3079)               # 320 用户 top-10 合计（u0001 等全交互用户为 0 条）
        self.assertLessEqual(worst, 1e-6)
        self.assertLessEqual(worst, 1e-12)      # 实测为 0.0（同一 float64 累加）

    def test_g1_g2_paths_byte_identical_for_all_requests(self):
        """same-semantic：cache/batch 四组合对同一请求的输出逐项（含 score/reason_basis）完全一致。"""
        d, R, _, _, _ = _base()
        reqs = [{"request_id": "r%03d" % i, "user_id": "u%04d" % u, "k": 10}
                for i, u in enumerate((1, 25, 33, 217, 225, 320, 100, 55, 289, 9))]
        ref = None
        for ce in (False, True):
            for be in (False, True):
                svc = _new_service(cache_enabled=ce, batch_enabled=be)
                got = [svc.recommend(q["user_id"], q["k"]) for q in reqs]
                if ref is None:
                    ref = got
                self.assertEqual(got, ref, "ce=%s be=%s" % (ce, be))
        # 批量入口也一致
        svc = _new_service(cache_enabled=True, batch_enabled=True)
        b = svc.recommend_batch(reqs)
        self.assertEqual([r["items"] for r in b["results"]], ref)


class DynamicFallbackTest(unittest.TestCase):

    def _svc(self, **kw):
        return _new_service(**kw)

    def test_add_item_state_and_extension(self):
        d, R, _, _, _ = _base()
        svc = self._svc()
        svc.recommend("u0025", 10)
        self.assertGreater(len(svc.cache), 0)
        it = svc.add_item("图书馆三楼读书会招新")
        self.assertEqual(it["item_id"], "i0061")
        self.assertEqual(it["title"], "图书馆三楼读书会招新")
        self.assertEqual(it["category"], "用户投稿")
        self.assertEqual(svc.content_version, 1)
        self.assertEqual(len(svc.items), 61)
        self.assertEqual(len(svc.dynamic_items), 1)
        self.assertEqual(svc.R.shape, (320, 61))
        self.assertEqual(int(svc.R[:, -1].sum()), 0)
        self.assertEqual(svc.rec.S_.shape, (61, 61))
        self.assertEqual(float(svc.rec.S_[-1].sum()), 0.0)
        self.assertEqual(float(svc.rec.S_[:, -1].sum()), 0.0)
        self.assertEqual(len(svc.cache), 0)          # but in-place clear (same dict object)
        self.assertIs(svc.cache, svc.cache)

    def test_new_item_visible_in_top10_for_all_users(self):
        svc = self._svc()
        svc.add_item("图书馆三楼读书会招新")
        missing = []
        for i in range(320):
            out = svc.recommend("u%04d" % (i + 1), 10)
            ids = [x["item_id"] for x in out]
            if "i0061" not in ids:
                missing.append(i)
        self.assertEqual(missing, [])

    def test_new_posts_preserve_base_rank_scores_and_reasons_for_all_users(self):
        """零互动投稿只占用优先位，所有可见旧帖应与原列表等长前缀完全相同。"""
        d, _, rec, _, _ = _base()
        svc = self._svc()
        requests = [{"user_id": u["user_id"], "k": 10} for u in d["users"]]
        before = [svc.recommend(q["user_id"]) for q in requests]
        # 单位矩阵左乘取出 ItemKNN 的原始 Top30 掩码，防止静态并列规则一同改变。
        mask = rec.score(np.eye(len(d["items"]), dtype=np.float32))
        np.testing.assert_array_equal(svc._ensure_s2(), mask)
        for count in (1, 2, 11):
            while len(svc.dynamic_items) < count:
                svc.add_item("新帖%d" % (len(svc.dynamic_items) + 1))
            batch = svc.recommend_batch(requests)
            self.assertEqual(batch["content_version"], count)
            newest = [item["item_id"] for item in svc.dynamic_items[-2:][::-1]]
            self.assertEqual(len(batch["results"]), len(before))
            for old, result in zip(before, batch["results"]):
                got = result["items"]
                self.assertEqual([x["item_id"] for x in got[:len(newest)]], newest)
                expected = [dict(x, content_version=count) for x in old[:10 - len(newest)]]
                self.assertEqual(got[len(newest):], expected, (count, result["user_id"]))

    def test_replay_after_deletion_uses_only_active_base_columns(self):
        """模拟 _warm 去掉已删基础列，再按原编号回放尚未删除的投稿。"""
        d, R, _, _, _ = _base()
        active = [j for j, item in enumerate(d["items"]) if item["item_id"] != "i0024"]
        items = [d["items"][j] for j in active]
        n = len(items)
        replay = ("i0061", "i0062", "i0064", "i0065")
        mask = RC.ItemKNN(topk=30).fit(R[:, active]).score(np.eye(n, dtype=np.float32))
        scores = R[:, active].astype(np.float64) @ mask.astype(np.float64)
        reqs = [{"user_id": uid} for uid in ("u0001", "u0025", "u0225", "u0320")]
        for ce in (False, True):
            for be in (False, True):
                with self.subTest(cache=ce, batch=be):
                    svc = RecommendService(items, R[:, active], cache_enabled=ce, batch_enabled=be)
                    np.testing.assert_array_equal(svc._ensure_s2(), mask)
                    for iid in replay:
                        svc.add_item("回放投稿")["item_id"] = iid
                    batch = svc.recommend_batch(reqs)
                    np.testing.assert_array_equal(svc._ensure_s2(), np.pad(mask, (0, len(replay))))
                    for row in batch["results"]:
                        uid = row["user_id"]
                        self.assertEqual([x["item_id"] for x in row["items"][:2]], ["i0065", "i0064"])
                        self.assertEqual(svc.recommend(uid), row["items"])
                        i = int(uid[1:]) - 1
                        np.testing.assert_array_equal(svc._score_row(i), np.pad(scores[i], (0, len(replay))))

    def test_new_item_fallback_fields_and_recompute(self):
        d, R, _, S, _ = _base()
        svc = self._svc()
        i = 24  # u0025
        before = svc.recommend("u0025", 10)
        self.assertNotIn("i0061", [x["item_id"] for x in before])
        svc.add_item("图书馆三楼读书会招新")
        out = svc.recommend("u0025", 10)
        x = next(y for y in out if y["item_id"] == "i0061")
        self.assertEqual(out[0]["item_id"], "i0061")   # 前 10 可见（通常第 1）
        z = x["reason_basis"][0]
        self.assertEqual(z["type"], "new_item_fallback")
        self.assertEqual(z["fallback_rule"], "new_item_priority")
        expected_fs = round(max(float(S[i, j]) for j in range(60) if R[i, j] == 0) + 1.0, 4)
        self.assertEqual(z["fallback_score"], expected_fs)
        self.assertEqual(z["fallback_score"], x["score"])
        self.assertEqual(z["contribution"], expected_fs)
        self.assertEqual(z["similarity"], 0.0)
        self.assertEqual(x["score"], expected_fs)
        self.assertEqual(x["content_version"], 1)
        # source 真实历史、R==1；matched 非空且每个都在历史内
        self.assertEqual(R[i, _jid(z["source_item_id"])], 1)
        self.assertEqual(z["source_title"], d["items"][_jid(z["source_item_id"])]["title"])
        self.assertTrue(len(z["matched_history_item_ids"]) >= 1)
        self.assertTrue(all(R[i, _jid(m)] == 1 for m in z["matched_history_item_ids"]))
        exp_reason = ("新发布内容《%s》按 new_item_priority 规则优先展示（fallback_score %.4f），"
                      "参考你互动过的《%s》。" % (x["title"], expected_fs, z["source_title"]))
        self.assertEqual(x["reason"], exp_reason)
        self.assertIn(x["title"], x["reason"])
        self.assertIn("new_item_priority", x["reason"])
        self.assertIn("%.4f" % expected_fs, x["reason"])
        self.assertEqual(x["reason"].count("。"), 1)

    def test_u0320_new_item_source_null(self):
        svc = self._svc()
        svc.add_item("图书馆三楼读书会招新")
        out = svc.recommend("u0320", 10)
        self.assertEqual(out[0]["item_id"], "i0061")
        z = out[0]["reason_basis"][0]
        self.assertEqual(z["type"], "new_item_fallback")
        self.assertIsNone(z["source_item_id"])
        self.assertIsNone(z["source_title"])
        self.assertEqual(z["matched_history_item_ids"], [])
        self.assertEqual(out[0]["score"], 1.0)
        self.assertEqual(out[0]["reason"],
                         "新发布内容《图书馆三楼读书会招新》按 new_item_priority 规则优先展示（fallback_score 1.0000）。")
        self.assertEqual(out[0]["reason"].count("。"), 1)

    def test_multiple_add_and_cache_invalidation(self):
        svc = self._svc()
        svc.recommend("u0025", 10)
        self.assertIn("0:u0025:10", svc.cache)
        it1 = svc.add_item("新内容一")
        self.assertEqual(it1["item_id"], "i0061")
        self.assertEqual(svc.content_version, 1)
        self.assertEqual(len(svc.cache), 0)
        out1 = svc.recommend("u0025", 10)
        self.assertEqual(out1[0]["content_version"], 1)
        self.assertIn("1:u0025:10", svc.cache)
        it2 = svc.add_item("新内容二")
        self.assertEqual(it2["item_id"], "i0062")
        self.assertEqual(svc.content_version, 2)
        self.assertEqual(len(svc.cache), 0)
        out2 = svc.recommend("u0025", 10)
        ids2 = [x["item_id"] for x in out2]
        self.assertIn("i0061", ids2)
        self.assertIn("i0062", ids2)
        self.assertEqual(out2[0]["content_version"], 2)


class BatchCacheExplainTest(unittest.TestCase):

    def test_single_vs_batch_same_user_same_k(self):
        svc = _new_service(cache_enabled=False)
        one = svc.recommend("u0025", 10)
        b = svc.recommend_batch([{"request_id": "b001", "user_id": "u0025", "k": 10}])
        self.assertEqual(set(b.keys()), {"content_version", "results"})
        self.assertEqual(b["content_version"], 0)
        self.assertEqual(b["results"][0]["request_id"], "b001")
        self.assertEqual(b["results"][0]["user_id"], "u0025")
        self.assertEqual(b["results"][0]["k"], 10)
        self.assertEqual(b["results"][0]["items"], one)

    def test_batch_mixed_users_and_k(self):
        svc = _new_service()
        reqs = [
            {"request_id": "b001", "user_id": "u0025", "k": 10},
            {"request_id": "b002", "user_id": "u0033", "k": 5},
            {"request_id": "b003", "user_id": "u0025", "k": 3},
            {"request_id": "b004", "user_id": "u0025", "k": 10},
            {"request_id": "b005", "user_id": "u0217", "k": 10},
        ]
        b = svc.recommend_batch(reqs)
        self.assertEqual([r["request_id"] for r in b["results"]], [q["request_id"] for q in reqs])
        for r in b["results"]:
            ref = _new_service().recommend(r["user_id"], r["k"])
            self.assertEqual(r["items"], ref)
        # 重复 request 的 items 相同
        self.assertEqual(b["results"][0]["items"], b["results"][3]["items"])

    def test_cache_hit_does_not_recompute(self):
        svc = _new_service()
        # recommend() 现在走 _score_and_s2（float64 评分 + 同一 S2）；patch 它统计"评分被调用"次数
        orig = svc._score_and_s2
        calls = {"n": 0}

        def w(i):
            calls["n"] += 1
            return orig(i)

        svc._score_and_s2 = w
        t1 = {}
        out1 = svc.recommend("u0025", 10, timing=t1)
        self.assertFalse(t1["cache_hit"])
        self.assertEqual(t1["explain_calls"], 0)   # llm_explain None -> 0
        t2 = {}
        out2 = svc.recommend("u0025", 10, timing=t2)
        self.assertTrue(t2["cache_hit"])
        self.assertEqual(t2["score_ms"], 0.0)
        self.assertEqual(t2["rank_ms"], 0.0)
        self.assertEqual(t2["reason_ms"], 0.0)
        self.assertEqual(t2["explain_calls"], 0)
        self.assertEqual(out1, out2)
        self.assertEqual(calls["n"], 1)             # 第二次命中不重算
        self.assertIn("0:u0025:10", svc.cache)

    def test_cache_disabled_leaves_cache_empty(self):
        svc = _new_service(cache_enabled=False)
        t = {}
        svc.recommend("u0025", 10, timing=t)
        self.assertEqual(len(svc.cache), 0)
        self.assertEqual(t["cache_ms"], 0.0)
        svc.recommend("u0025", 10)
        self.assertEqual(len(svc.cache), 0)

    def test_four_switch_combinations_same_semantics(self):
        reqs = [{"request_id": "q1", "user_id": "u0025", "k": 10},
                {"request_id": "q2", "user_id": "u0033", "k": 5},
                {"request_id": "q3", "user_id": "u0025", "k": 10},
                # u0225: 曾暴露 batch_enabled False/True 因 float32 尾数差在 i0051 上 3.9801 vs 3.9802 的回归户
                {"request_id": "q4", "user_id": "u0225", "k": 10}]
        ref = None
        for ce in (False, True):
            for be in (False, True):
                svc = _new_service(cache_enabled=ce, batch_enabled=be)
                got = [svc.recommend(q["user_id"], q["k"]) for q in reqs]
                if ref is None:
                    ref = got
                self.assertEqual(got, ref, "cache_enabled=%s batch_enabled=%s differ" % (ce, be))
        # batch entry 同语义
        svc = _new_service(cache_enabled=True, batch_enabled=True)
        b = svc.recommend_batch(reqs)
        self.assertEqual([r["items"] for r in b["results"]], ref)

    def test_explain_calls_count(self):
        seen = []

        def ex(uid, title, reason):
            seen.append((uid, title, reason))
            return "EXPLAINED: " + reason

        svc = _new_service(llm_explain=ex)
        t = {}
        out = svc.recommend("u0025", 10, timing=t)
        self.assertEqual(t["explain_calls"], 10)
        self.assertEqual(len(seen), 10)
        self.assertTrue(all(x["reason"].startswith("EXPLAINED: ") for x in out))
        t2 = {}
        out2 = svc.recommend("u0025", 10, timing=t2)
        self.assertEqual(t2["explain_calls"], 0)   # 命中缓存：0 次
        self.assertEqual(out2, out)
        self.assertEqual(len(seen), 10)

    def test_explain_calls_with_cache_disabled_every_time(self):
        seen = []

        def ex(uid, title, reason):
            seen.append(1)
            return "X " + reason

        svc = _new_service(llm_explain=ex, cache_enabled=False)
        t = {}
        svc.recommend("u0025", 10, timing=t)
        self.assertEqual(t["explain_calls"], 10)
        t2 = {}
        svc.recommend("u0025", 10, timing=t2)
        self.assertEqual(t2["explain_calls"], 10)
        self.assertEqual(len(seen), 20)

    def test_batch_enabled_uses_score_matrix_cache_for_unique_users(self):
        svc = _new_service(cache_enabled=False, batch_enabled=True)
        self.assertIsNone(svc._score_matrix_cache)
        svc.recommend_batch([
            {"request_id": "q1", "user_id": "u0025", "k": 10},
            {"request_id": "q2", "user_id": "u0025", "k": 5},
            {"request_id": "q3", "user_id": "u0033", "k": 10},
        ])
        self.assertIsNotNone(svc._score_matrix_cache)
        self.assertEqual(svc._score_matrix_cache.shape, (320, 60))
        # 缓存的是 float64 精确累加矩阵 R64 @ S2_64（不是 float32 rec.score）
        d, R, _, S, _ = _base()
        self.assertEqual(svc._score_matrix_cache.dtype, np.float64)
        self.assertTrue(np.array_equal(svc._score_matrix_cache, S))
        # batch_enabled=False 不得写这个 cache
        svc2 = _new_service(cache_enabled=False, batch_enabled=False)
        svc2.recommend("u0025", 10)
        self.assertIsNone(svc2._score_matrix_cache)

    def test_u0225_score_same_for_all_switch_combinations(self):
        """回归：曾出现 batch False/True 时 u0225 的 i0051 score 3.9801 vs 3.9802（float32 行点积误差）。"""
        outs = []
        for ce in (False, True):
            for be in (False, True):
                _new_service(cache_enabled=ce, batch_enabled=be)
                svc = _new_service(cache_enabled=ce, batch_enabled=be)
                o = svc.recommend("u0225", 10)
                outs.append((ce, be, [x["score"] for x in o]))
        # 四组合的最后一项 score 都相同（同一 float 结果）；且与 rec.score 的 round 一致
        self.assertEqual(len({tuple(x[2]) for x in outs}), 1, outs)
        self.assertEqual(outs[0][2][8], round(float(_base()[3][224, 50]), 4))

    def test_add_item_clears_old_cache_version(self):
        svc = _new_service()
        old = svc.recommend("u0025", 10)
        self.assertIn("0:u0025:10", svc.cache)
        svc.add_item("新内容")
        self.assertEqual(len(svc.cache), 0)
        new = svc.recommend("u0025", 10)
        self.assertEqual(new[0]["item_id"], "i0061")
        self.assertIn("1:u0025:10", svc.cache)
        self.assertNotIn("0:u0025:10", svc.cache)
        self.assertNotIn("i0061", [x["item_id"] for x in old])


class C01BoundedExposureTest(unittest.TestCase):
    """C01（交接文档 §5）：连续投稿后最新内容必须进前十，同时保留个性化候选。"""

    def test_latest_publish_in_top10_after_11_submissions(self):
        svc = _new_service()
        for n in range(1, 12):
            svc.add_item("投稿内容%02d" % n)
        out = svc.recommend("u0025", 10)
        ids = [x["item_id"] for x in out]
        self.assertEqual(len(out), 10)
        self.assertIn("i0071", ids)                       # 最新一条必进前十
        dyn = [i for i in ids if i >= "i0061"]
        self.assertLessEqual(len(dyn), 2)                 # 动态占位有界
        self.assertGreaterEqual(len(ids) - len(dyn), 8)    # 个性化候选保留

    def test_fallback_score_monotonic_by_recency(self):
        d, R, _, S, _ = _base()
        svc = _new_service()
        for n in range(1, 12):
            svc.add_item("投稿内容%02d" % n)
        i = 24                                            # u0025
        base = round(max(float(S[i, j]) for j in range(60) if R[i, j] == 0) + 1.0, 4)
        Srow, _ = svc._score_and_s2(i)
        self.assertEqual(svc._fallback_score(i, Srow, 0), base)   # 第 0 条与旧口径逐位相同
        self.assertEqual(svc._fallback_score(i, Srow, 10), round(base + 0.01, 4))
        seq = [svc._fallback_score(i, Srow, n) for n in range(11)]
        self.assertEqual(seq, sorted(seq))                # 越新分越高
        self.assertEqual(len(set(seq)), 11)
        # 返回结果里两条动态内容的分值与上式一致
        got = {x["item_id"]: x["score"] for x in svc.recommend("u0025", 10)}
        dyn = [k for k in got if k >= "i0061"]
        self.assertEqual(len(dyn), 2)
        for k in dyn:
            self.assertEqual(got[k], seq[int(k[1:]) - 61])


class C02ZeroContributionTest(unittest.TestCase):
    """C02（交接文档 §5）：有历史但目标内容无正相似贡献时，不得误报「无历史」。"""

    def test_u0066_k25_last_item_uses_zero_contribution_reason(self):
        d, R, _, _, _ = _base()
        i = int("u0066"[1:]) - 1
        self.assertGreater(int(R[i].sum()), 0)
        last = _new_service().recommend("u0066", 25)[-1]
        self.assertEqual(last["score"], 0.0)
        self.assertEqual(len(last["reason_basis"]), 1)
        z = last["reason_basis"][0]
        self.assertEqual(z["type"], "itemknn_similarity")
        self.assertIsNotNone(z["source_item_id"])        # 有历史 -> source 必须是真实历史
        self.assertEqual(int(R[i, _jid(z["source_item_id"])]), 1)
        self.assertEqual(z["similarity"], 0.0)
        self.assertEqual(z["contribution"], 0.0)
        self.assertNotIn("没有历史互动记录", last["reason"])
        self.assertIn(z["source_title"], last["reason"])
        self.assertIn(last["title"], last["reason"])
        self.assertEqual(last["reason"].count("。"), 1)

    def test_u0320_no_history_reason_unchanged(self):
        for x in _new_service().recommend("u0320", 3):
            self.assertEqual(x["reason"], "你还没有历史互动记录，暂按内容编号顺序推荐。")
            self.assertIsNone(x["reason_basis"][0]["source_item_id"])

    def test_no_user_with_history_gets_no_history_reason(self):
        d, R, _, _, _ = _base()
        svc = _new_service()
        bad, zero_hits = [], 0
        for i in range(R.shape[0]):
            uid = "u%04d" % (i + 1)
            hist = int(R[i].sum())
            for x in svc.recommend(uid, 25):
                if hist > 0 and "没有历史互动记录" in x["reason"]:
                    bad.append((uid, x["item_id"]))
                if "暂无正向相似贡献" in x["reason"]:
                    zero_hits += 1
        self.assertEqual(bad, [])
        self.assertGreaterEqual(zero_hits, 1)             # 用例确实覆盖到该分支


class C03ExplainFailureTest(unittest.TestCase):
    """C03（交接文档 §5）：理由改写失败时保留规则理由，推荐不整体失败。"""

    def test_explain_exception_falls_back_to_rule_reason(self):
        def boom(uid, title, reason):
            raise OSError("explain backend down")

        ref = [x["reason"] for x in _new_service().recommend("u0025", 5)]
        svc = _new_service(llm_explain=boom)
        t = {}
        out = svc.recommend("u0025", 5, timing=t)
        self.assertEqual([x["reason"] for x in out], ref)
        self.assertEqual(t["explain_calls"], 5)
        for x in out:
            self.assertTrue(x["reason_basis"])
            self.assertEqual(x["reason"].count("。"), 1)

    def test_explain_none_or_blank_falls_back(self):
        ref = [x["reason"] for x in _new_service().recommend("u0025", 3)]
        for ret in (None, "", "   "):
            svc = _new_service(llm_explain=lambda u, ti, r, _r=ret: _r)
            self.assertEqual([x["reason"] for x in svc.recommend("u0025", 3)], ref)

    def test_explain_success_still_used(self):
        svc = _new_service(llm_explain=lambda u, ti, r: "改写：" + r)
        for x in svc.recommend("u0025", 3):
            self.assertTrue(x["reason"].startswith("改写："))


if __name__ == "__main__":
    unittest.main()
