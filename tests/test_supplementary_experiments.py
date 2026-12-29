"""补充实验协议的轻量回归测试；不重跑耗时网格。"""
import csv
import sys
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "ml"))
import data as D  # noqa: E402
from scripts.experiment_classification import build_protocol_splits, normalize_template  # noqa: E402
from scripts.experiment_recommendation import ranking_hits  # noqa: E402


class ClassificationProtocolTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with (ROOT / "data" / "texts.csv").open(encoding="utf-8", newline="") as handle:
            cls.rows = list(csv.DictReader(handle))
        cls.pool, cls.sealed = D.train_test_split(list(range(len(cls.rows))), 0.25, seed=7)
        cls.splits = build_protocol_splits(cls.rows, cls.pool)

    def test_only_675_row_pool_is_used(self):
        self.assertEqual(len(self.pool), 675)
        self.assertEqual(len(self.sealed), 225)
        self.assertEqual(len(self.splits), 9)
        for split in self.splits:
            self.assertTrue(set(split["fit"] + split["val"]).isdisjoint(self.sealed))
            self.assertEqual(set(split["fit"] + split["val"]), set(self.pool))

    def test_group_overlap_is_zero(self):
        for split in self.splits:
            self.assertEqual(split["exact_group_overlap"], 0)
            if split["protocol"] == "sentence_template":
                self.assertEqual(split["template_group_overlap"], 0)
                self.assertEqual(split["val_template_groups"], 4)

    def test_topic_free_template_is_supported(self):
        self.assertEqual(normalize_template("刷单返利日结，学生优先"), "刷单返利日结，学生优先")
        for row in self.rows:
            self.assertTrue(normalize_template(row["text"]))


class RecommendationProtocolTest(unittest.TestCase):
    def test_tie_rules_are_explicit_and_can_change_hits(self):
        train = np.array([[1, 0, 0, 0]], dtype=np.float64)
        test = np.array([[0, 1, 1, 0]], dtype=np.float64)
        scores = np.array([[0, 0.5, 0.5, 0.5]], dtype=np.float64)
        self.assertEqual(ranking_hits(train, test, scores, 1, "item_id_asc").tolist(), [1])
        self.assertEqual(ranking_hits(train, test, scores, 1, "numpy_argsort_desc").tolist(), [0])

    def test_candidate_pool_excludes_training_interactions(self):
        train = np.array([[1, 0, 0]], dtype=np.float64)
        test = np.array([[1, 1, 0]], dtype=np.float64)
        scores = np.array([[100, 0.5, 0.4]], dtype=np.float64)
        self.assertEqual(ranking_hits(train, test, scores, 2, "item_id_asc").tolist(), [1])


if __name__ == "__main__":
    unittest.main()
