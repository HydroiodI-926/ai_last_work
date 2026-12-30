"""复跑保护，使用固定输入和临时副本。"""
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
import numpy as np

from scripts.legacy_neighbors import TieOrder
from scripts.experiment_recommendation import _stats
from scripts.audit_history import load_client


class ReproductionTests(unittest.TestCase):
    def test_replay_only_allows_valid_equidistant_neighbors(self):
        values = np.array([0., 0., 0., 3.])
        order = np.array([0, 1, 2, 3])
        record = TieOrder()
        self.assertEqual(record.select("sample", values, order, 2).tolist(), [0, 1])
        replay = TieOrder(record.finish())
        self.assertEqual(replay.select("sample", values, np.array([2, 1, 0, 3]), 2).tolist(), [0, 1])
        self.assertEqual(replay.finish(), {"sample": [0, 1]})

    def test_invalid_neighbors_cannot_change_the_vote(self):
        costs = np.array([0., 1., 1., 2.])
        for indices in (None, [], [0, 0], [1, 0], [0, 3], [0, -1], [0, 4], [False, 1], [0, 1.0]):
            with self.subTest(indices=indices), self.assertRaises(ValueError):
                TieOrder({"r": indices}).select("r", costs, np.arange(4), 2)

    def test_unmatched_order_is_rejected(self):
        with self.assertRaises(ValueError):
            TieOrder({"unused": [1, 0]}).finish()

    def test_mask_depends_only_on_positive_cutoff_ties(self):
        tape = TieOrder()
        tape.select("zero", np.array([-.7, 0., 0.]), np.arange(3), 2, boundary_only=True)
        tape.select("kept", np.array([-.8, -.8, -.5]), np.arange(3), 2, boundary_only=True)
        tape.select("edge", np.array([-.8, -.5, -.5]), np.arange(3), 2, boundary_only=True)
        self.assertEqual(tape.finish(), {"edge": [0, 1]})

    def test_summary_rounds_once_after_averaging(self):
        rows = [{"hits": h, "denom": 3200} for h in (689, 685, 690, 674, 666, 667, 670, 706, 677, 682)]
        self.assertEqual(sum(r["hits"] for r in rows), 6806)
        stats = _stats(rows, "hits", "denom")
        self.assertEqual(stats["mean"], 0.212688)
        self.assertEqual(stats["std_population"], 0.003688)

    def test_reject_modified_archived_source_before_loading(self):
        with TemporaryDirectory() as folder:
            p = Path(folder) / "changed.py"
            p.write_text("raise AssertionError()", encoding="utf8")
            with self.assertRaisesRegex(ValueError, "固定版本"):
                load_client("original", p)
