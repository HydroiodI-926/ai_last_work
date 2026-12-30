"""课程原始数据、时间语义、文本词表和矩阵分解的回归测试。"""
from datetime import datetime
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "ml")]
import data
import gen_data
import recommend
import train
import verify


class CourseInputs(unittest.TestCase):
    def test_time_boundaries(self):
        entries = [{"user_id": "u", "item_id": str(i), "device": "web",
                    "ts": stamp, "hour": datetime.fromisoformat(stamp).hour}
                   for i, stamp in enumerate(["2026-03-02 17:59:00", "2026-03-02 18:00:00",
                                              "2026-03-01 10:00:00", "2026-03-07 23:59:59"])]
        flags = [(r["is_evening"], r["is_weekend"]) for r in gen_data.gen_context(entries)]
        self.assertEqual(flags, [(0, 0), (1, 0), (0, 1), (1, 1)])
        entries[0]["hour"] = 18
        with self.assertRaises(ValueError):
            gen_data.gen_context(entries)

    def test_common_loader_matches_fresh_tables(self):
        with tempfile.TemporaryDirectory() as folder:
            subprocess.run([sys.executable, "-B", str(ROOT / "scripts/gen_data.py"), "--seed", "20260101"],
                           cwd=folder, check=True, stdout=subprocess.DEVNULL)
            generated = data.load_all(Path(folder) / "replay/data", raw=True)
        self.assertEqual(generated, data.load_all(ROOT / "data"))
        old = data.load_all(ROOT / "data", raw=True)
        self.assertEqual(generated["texts"], old["texts"])
        self.assertEqual(generated["inter"][-1]["ts"], "2026-03-14 23:59:00")
        r0, r = (data.build_matrix(x["inter"], 320, 60) for x in (old, generated))
        np.testing.assert_array_equal(r0, r)
        self.assertEqual(int((r.sum(1) < 3).sum()), 10)
        self.assertEqual(int((train._leave_out(r)[0].sum(1) < 3).sum()), 20)
        self.assertEqual(sum(int(e["is_noise"]) for e in generated["inter"]), 264)

    def test_unrecognized_legacy_files_are_not_rescaled(self):
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "interactions.csv").write_text("unexpected", encoding="utf-8")
            with self.assertRaises(ValueError):
                data._upgrade_course_time(folder, [], [{"is_weekend": "1"}])

    def test_original_directory_is_protected(self):
        # 在临时副本验证保护，避免回归时碰到课程原件。
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            script = root / "scripts/gen_data.py"
            script.parent.mkdir()
            script.write_bytes((ROOT / "scripts/gen_data.py").read_bytes())
            res = subprocess.run([sys.executable, "-B", str(script), "--out", str(root / "data")],
                                 cwd=folder, capture_output=True)
            self.assertEqual(res.returncode, 2)
            self.assertFalse((root / "data").exists())


class TextFeatures(unittest.TestCase):
    def test_feature_counts_and_unknowns(self):
        rows = [{"text": "AA", "label": "x"}, {"text": "B", "label": "y"},
                {"text": "AC", "label": "x"}]
        for kind, first in [("count", 2), ("binary", 1), ("bigram", 2)]:
            x, y, vocab, labels = data.build_text_matrix(rows, fit_indices=[0, 1], features=kind)
            self.assertEqual(x[0, vocab["A"]], first)
            self.assertEqual(labels, ["x", "y"])
            self.assertEqual(y.tolist(), [0, 1, 0])
            self.assertEqual(x[2].sum(), 1)
            self.assertNotIn("C", vocab)
            self.assertNotIn("AC", vocab)
            if kind == "bigram":
                self.assertEqual(x[0, vocab["AA"]], 1)

    def test_held_out_character_cannot_enter_vocabulary(self):
        splits = verify.read_csv("results/lr_splits.csv")
        verify.verify_vocabularies(splits)
        for row in splits:
            if row["protocol"] == "sentence_template":
                self.assertLess(int(row["fit_vocabulary_size"]), 153)
                row["fit_vocabulary_size"] = "153"
                with self.assertRaises(ValueError):
                    verify.verify_vocabularies([row])
                return
        self.fail("缺少句式留出")


class MatrixObjectives(unittest.TestCase):
    def test_full_and_masked_one_step(self):
        # 用手算的单步梯度同时检查零位置、L2 及无向边是否只计一次。
        r = np.array([[1., 0.], [0., 1.]])
        w = np.array([[0., 0.5], [0.5, 0.]])
        rng = np.random.default_rng(42)
        p, q = rng.normal(0, .1, (2, 1)), rng.normal(0, .1, (2, 1))
        for mode in ("masked", "full"):
            m = recommend.SocialMF(k=1, epochs=1, objective=mode).fit(r, w)
            dp, dq = 0.05 * p, 0.05 * q
            for i in range(2):
                for j in range(2):
                    if mode == "full" or r[i, j]:
                        err = p[i, 0] * q[j, 0] - r[i, j]
                        dp[i] += err * q[j]
                        dq[j] += err * p[i]
                dp[i] += 0.6 * 0.5 * (p[i] - p[1 - i])
            np.testing.assert_allclose(m.P_, p - .01 * dp, atol=1e-13)
            np.testing.assert_allclose(m.Q_, q - .01 * dq, atol=1e-13)

    def test_zero_social_weight_matches_mf(self):
        r = np.array([[1., 0.], [0., 1.]])
        w = np.array([[0., 1.], [1., 0.]])
        for mode in ("positive", "masked", "full"):
            mf = recommend.MF(epochs=3, objective=mode).fit(r)
            social = recommend.SocialMF(epochs=3, objective=mode, alpha=0).fit(r, w)
            np.testing.assert_array_equal(mf.score(r), social.score(r))

    def test_invalid_objective_or_directed_graph(self):
        with self.assertRaises(ValueError):
            recommend.MF(objective="invalid").fit(np.eye(2))
        with self.assertRaises(ValueError):
            recommend.SocialMF(objective="full").fit(np.eye(2), np.array([[0, 1], [0, 0]]))


class MoreCourseCases(unittest.TestCase):
    def test_tied_neighbors_and_equal_votes(self):
        from supervised import KNN
        x = np.zeros((6, 2), dtype=np.float32)
        y = np.array([1, 2, 0, 0, 0, 3])
        for order in (np.arange(6), np.arange(6)[::-1]):
            self.assertEqual(KNN(3).fit(x[order], y[order]).predict(x[:1])[0], 0)
        self.assertEqual(KNN(3).fit(x[:3], y[:3]).predict(x[:1])[0], 0)

    def test_unseen_label_does_not_renumber_fit_rows(self):
        from supervised import LogisticRegression
        rows = [{"text": "A", "label": "normal"}, {"text": "B", "label": "ad"}]
        x, y, vocab, names = data.build_text_matrix(rows, fit_indices=[0])
        self.assertEqual((vocab, names), ({"A": 0}, ["normal", "ad"]))
        model = LogisticRegression(epochs=1).fit(x[:1], y[:1])
        self.assertTrue(np.isfinite(model.loss(x[1:], y[1:])))
        self.assertEqual(train.metrics(np.array([0, 0]), np.array([0, 1]))["macro_f1"], .3333)

    def test_neighbors_and_candidates_use_smallest_item_id(self):
        model = recommend.ItemKNN(topk=1).fit(np.ones((3, 3)))
        np.testing.assert_array_equal(model.neighbors().argmax(axis=1), [1, 0, 0])
        np.testing.assert_array_equal(recommend.unseen_top_k(np.array([1, 0, 0]), np.zeros(3), 2), [1, 2])
        for metric in (recommend.precision_at_k, recommend.recall_at_k):
            self.assertEqual(metric(np.zeros((1, 3)), np.array([[1, 0, 0]]), np.zeros((1, 3)), 1), 1.0)

    def test_default_matches_synchronous_reconstruction(self):
        r = np.array([[1., 0.], [0., 1.]])
        w = np.array([[0., .5], [.5, 0.]])
        for cls, args in [(recommend.MF, (r,)), (recommend.SocialMF, (r, w))]:
            m = cls().fit(*args)
            self.assertEqual(m.epochs, 40)
            np.testing.assert_array_equal(m.score(r), cls(epochs=40, objective="full").fit(*args).score(r))

    def test_evidence_denominators(self):
        plain = {"label": "normal", "evidence": "", "evidence_span": None, "status": "ok"}
        quoted = dict(plain, evidence="正常", evidence_span=[0, 2])
        ad = dict(plain, label="ad", evidence="代写", evidence_span=[1, 3])
        rows = [{"text": "正常"}, {"text": "正常分享"}, {"text": "有代写"}]
        self.assertIsNone(train.evidence_counts(rows[:2], [plain, quoted])["risk_location_rate"])
        stats = train.evidence_counts(rows, [plain, quoted, ad])
        self.assertEqual((stats["evidence_in_text"], stats["risk_located"], stats["risk_total"]), ("2/3", 1, 1))
        ad.update(evidence_span=[0, 2], status="degraded")
        stats = train.evidence_counts(rows, [plain, quoted, ad])
        self.assertEqual((stats["risk_location_rate"], stats["degraded"]), (0, 1))

    def test_malformed_chat_replies_retry_and_stop(self):
        import llm_client
        from unittest.mock import patch
        self.assertNotIn(":8000/", llm_client.PROFILES["local"][0])
        for reply in ({"choices": []}, {"choices": [{"message": {"content": None}}]},
                      {"choices": [{"message": {"content": '{"label":null,"confidence":1,"evidence":""}'}}]}):
            with patch.object(llm_client, "_post_json", return_value=reply) as api:
                msg = "宿舍 3 栋 402 钥匙我配了一把，四六级模考随便进"
                result = llm_client.LLMClient(backend="local").moderate(msg)
                self.assertEqual((api.call_count, result["status"], result["label"]), (3, "degraded", "privacy"))

    def test_custom_text_count(self):
        import random
        for n in (0, 1, 13, 900, 1000):
            rows = gen_data.gen_texts(random.Random(1), n)
            self.assertEqual(len(rows), n)

    def test_minute_range_preserves_random_stream_at_endpoint(self):
        import random
        from unittest.mock import patch
        rng = random.Random(2)
        users = gen_data.gen_users(rng, 2)
        items = gen_data.gen_items(rng, users, 3)
        original = rng.randint
        def upper(a, b):
            return b if b == 20160 else original(a, b)
        with patch.object(rng, "randint", side_effect=upper) as mock:
            row = gen_data.gen_interactions(rng, users, items, [], n_pos=1)[0]
        mock.assert_any_call(0, 20160)
        self.assertEqual(row["ts"], "2026-03-15 00:00:00")
