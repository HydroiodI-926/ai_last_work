"""Day 3 / 3.3 回归 + 3.2 评估产物测试.

运行（cwd = ai_last_work-A）:
    python -m unittest discover -s tests -p "test_recommendation.py" -v
"""
import csv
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
import train as T  # noqa: E402

REC = os.path.join(ROOT, "reports", "rec")


class F07SocialTermDirectionTest(unittest.TestCase):
    """F07 回归：双用户、关闭重构（R=0）的算例，看一轮之后两用户向量的距离。

    原版: SocialMF.fit 的社交项把 P_i - P_j 的加权差**加到** P_i → 距离 0.20301 → 0.20545（越拉越远）。
    修复: 改为减（负梯度方向）→ 距离变小（0.20301 → 0.20058）。
    """

    def _example(self):
        # 双用户 (n=2)，k=2，seed=42 → 初始 ||P0-P1|| = 0.2030086831...
        # R 全零 = 关闭重构（只走社交项）；W = [[0,1],[1,0]]（一条边，权 1）
        R = np.zeros((2, 4))
        W = np.zeros((2, 2))
        W[0, 1] = W[1, 0] = 1.0
        # 复算逐条更新时单独改社交项符号的结果。默认批量目标另验同步梯度。
        m = RC.SocialMF(k=2, epochs=1, lr=0.01, lam=0.05, alpha=0.6, seed=42, objective="positive")
        p0 = np.random.default_rng(42).normal(0, 0.1, (2, 2))   # fit 的初始化同 rng(seed).normal
        return m, R, W, p0

    def test_f07_two_user_distance_after_one_epoch_decreases(self):
        m, R, W, p0 = self._example()
        d0 = float(np.linalg.norm(p0[0] - p0[1]))
        self.assertAlmostEqual(d0, 0.2030086831, places=9)   # 原版记录的先
        m.fit(R, W)
        d1 = float(np.linalg.norm(m.P_[0] - m.P_[1]))
        self.assertLess(d1, d0, "F07: 社交项应把两个用户向量拉近，实测 %.5f -> %.5f" % (d0, d1))
        # 修复后的一轮值（可复算）
        self.assertAlmostEqual(d1, 0.2005798872, places=6)

    def test_f07_distance_not_become_larger_case(self):
        """原版 bug 的典型值 0.20545 不允许再出现（fix 后）。"""
        m, R, W, p0 = self._example()
        m.fit(R, W)
        d1 = float(np.linalg.norm(m.P_[0] - m.P_[1]))
        self.assertNotAlmostEqual(d1, 0.2054520956, places=4)


class SplitReproductionTest(unittest.TestCase):
    """3.2：同一划分必须逐字复现 Day1 的 holdout index。"""

    def test_split_numbers_match_day1(self):
        d = D.load_all(os.path.join(ROOT, "data"))
        R = D.build_matrix(d["inter"], len(d["users"]), len(d["items"]))
        Rtr, Rte = T._leave_out(R, ratio=0.2, seed=42)
        self.assertEqual(int(Rtr.sum()), 4320)
        self.assertEqual(int(Rte.sum()), 970)
        self.assertEqual(int((Rte.sum(axis=1) > 0).sum()), 317)
        cold = (Rtr > 0).sum(axis=1) < 3
        self.assertEqual(int(cold.sum()), 20)
        self.assertEqual(int((cold & (Rte.sum(axis=1) > 0)).sum()), 17)

    def test_holdout_index_sha_matches_day1(self):
        d = D.load_all(os.path.join(ROOT, "data"))
        R = D.build_matrix(d["inter"], len(d["users"]), len(d["items"]))
        _, Rte = T._leave_out(R, ratio=0.2, seed=42)
        import hashlib
        idx = {"u%04d" % (i + 1): ["i%04d" % (j + 1) for j in np.where(Rte[i] > 0)[0]]
               for i in range(R.shape[0]) if Rte[i].sum() > 0}
        sha = hashlib.sha256(json.dumps(idx, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
        self.assertEqual(sha, "0d6e79888f09418cec2631d67dd398df22009c7a29260e1d7452df8615df2c8e")


class EvalArtifactsTest(unittest.TestCase):
    """3.2/3.3 产物结构 + 可复算（依赖 reports/rec 已生成）。"""

    @classmethod
    def setUpClass(cls):
        with open(os.path.join(REC, "eval_summary.json"), encoding="utf-8") as f:
            cls.summary = json.load(f)
        with open(os.path.join(REC, "variants", "summary.csv"), encoding="utf-8", newline="") as f:
            cls.vrows = list(csv.DictReader(f))
        with open(os.path.join(REC, "per_user.csv"), encoding="utf-8", newline="") as f:
            cls.per = list(csv.DictReader(f))

    def test_eval_summary_has_required_numbers(self):
        s = self.summary["split_check"]
        self.assertEqual(s["train_pos"], 4320)
        self.assertEqual(s["test_pos"], 970)
        self.assertEqual(s["users_with_test_pos"], 317)
        self.assertEqual(s["cold_users"], 20)
        self.assertEqual(s["cold_users_with_test_pos"], 17)
        self.assertTrue(s["holdout_index_matches_day1"])

    def test_baseline_values_are_reproduced(self):
        b = self.summary["baselines_original"]
        self.assertAlmostEqual(b["itemknn"]["p_at_10"], 0.215312, places=6)
        self.assertAlmostEqual(b["mf"]["p_at_10"], 0.178125, places=6)
        self.assertAlmostEqual(b["socialmf"]["p_at_10"], 0.142187, places=6)
        self.assertAlmostEqual(b["itemknn"]["cold_p_at_10_20"], 0.045, places=6)
        self.assertAlmostEqual(b["socialmf"]["cold_p_at_10_20"], 0.01, places=6)
        self.assertEqual(b["itemknn"]["cold_hits_20"], 9)
        self.assertEqual(b["socialmf"]["cold_hits_20"], 2)

    def test_per_user_hits_recompute_p_at_10(self):
        for model in ("itemknn", "mf", "socialmf"):
            hs = sum(int(r["hits_at_10"]) for r in self.per if r["model"] == model)
            self.assertEqual(len([r for r in self.per if r["model"] == model]), 320)
            self.assertAlmostEqual(hs / 3200.0, self.summary["baselines_original"][model]["p_at_10"], places=6)

    def test_variants_include_required_controls(self):
        names = [r["variant"] for r in self.vrows]
        for need in ("original", "fix_social", "alpha0"):
            self.assertIn(need, names)
        self.assertTrue(any("cold" in n for n in names))
        self.assertTrue(self.summary["alpha0_equals_mf"])
        d = {r["variant"]: r for r in self.vrows}
        # 修方向应优于原版；alpha0 应与 MF 同分
        self.assertGreater(float(d["fix_social"]["p_at_10"]), float(d["original"]["p_at_10"]))
        self.assertAlmostEqual(float(d["alpha0"]["p_at_10"]), 0.178125, places=6)

    def test_comparison_three_columns_present(self):
        with open(os.path.join(REC, "comparison.json"), encoding="utf-8") as f:
            c = json.load(f)
        self.assertEqual(c["columns"], ["task_book", "bundle_report", "this_run"])
        self.assertGreaterEqual(len(c["rows"]), 5)
        for r in c["rows"]:
            for k in ("task_book", "bundle_report", "this_run"):
                self.assertIn(k, r)


if __name__ == "__main__":
    unittest.main()
