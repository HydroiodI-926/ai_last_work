"""匿名配对回归检查。所有异常情形只修改内存中的副本。"""
import copy
import json
import unittest

from scripts import check_annotation_pair as annotations


class AnnotationPairTests(unittest.TestCase):
    def setUp(self):
        read = annotations.read_rows
        labels = ["text_id", "label"]
        base, review = annotations.BASE, annotations.REVIEW
        self.data = read(annotations.ROOT / "data/texts.csv", ["text_id", "text", "label", "label_source"], 900)
        self.blind = read(base / "blind_input.csv", ["text_id", "text"], 200)
        self.a = read(base / "blind_template_A.csv", labels, 200)
        self.first = read(review / "initial.csv", labels, 93)
        self.saved = json.loads((review / "paired.json").read_text(encoding="utf-8"))

    def calculate(self):
        return annotations.pair(self.data, self.blind, self.a, self.first)

    def test_first_annotations_and_matching_ids(self):
        result = annotations.compute()
        annotations.check_snapshot(result, self.saved)
        self.assertEqual(result["initial"]["agreement_count"], 88)
        self.assertEqual(result["initial"]["cohen_kappa"], 0.926691)
        self.assertEqual(result["initial"]["n"], 93)
        self.assertEqual(len(result["initial"]["disagreement_ids"]), 5)
        self.assertEqual(set(result["sha256_by_id"]), {"initial", "historical_a"})
        covered = [k for pair in result["pairs"] for k in [pair["text_id"], *pair["duplicate_ids"]]]
        self.assertCountEqual(covered, list(self.blind))
        self.assertEqual({p["text_id"]: p["initial"] for p in result["pairs"]},
                         {k: row["label"] for k, row in self.first.items()})

    def test_row_order_does_not_change_matches(self):
        original = copy.deepcopy(self.first)
        for rows in (self.blind, self.a, self.first):
            self.assertEqual(self.calculate(), self.saved)
            reordered = dict(reversed(list(rows.items())))
            rows.clear()
            rows.update(reordered)
        self.assertEqual(self.calculate(), self.saved)
        self.assertEqual(self.first, original)

    def test_duplicate_missing_and_invalid_labels_rejected(self):
        rows = list(self.first.values())
        for bad in (rows[:-1], rows[:-1] + [rows[0]], rows[:-1] + [dict(rows[-1], label="")],
                    rows[:-1] + [dict(rows[-1], label="other")]):
            with self.assertRaises(ValueError):
                annotations.keyed(bad, 93, "initial")

    def test_misaligned_rows_or_conflicting_duplicates_rejected(self):
        group = next(row for row in self.saved["pairs"] if row["duplicate_ids"])
        key, duplicate = group["text_id"], group["duplicate_ids"][0]
        previous = self.a[duplicate]["label"]
        self.a[duplicate]["label"] = "normal" if previous != "normal" else "ad"
        with self.assertRaisesRegex(ValueError, "同文异标"):
            self.calculate()
        self.a[duplicate]["label"] = previous
        self.first[duplicate] = self.first.pop(key)
        with self.assertRaisesRegex(ValueError, "代表编号"):
            self.calculate()
        self.blind[key]["text"] = ""
        with self.assertRaisesRegex(ValueError, "原文"):
            self.calculate()

    def test_reject_foreign_ids_on_both_sides(self):
        first = self.first.copy()
        self.first["t9999"] = self.first.pop(next(iter(self.first)))
        with self.assertRaisesRegex(ValueError, "代表编号"):
            self.calculate()
        self.first = first
        self.a["t9999"] = self.a.pop(next(iter(self.a)))
        with self.assertRaisesRegex(ValueError, "编号不一致"):
            self.calculate()

    def test_swapping_labels_with_identical_totals_is_detected(self):
        # 两条历史标签相同，互换初标不会改变一致率和混淆矩阵。
        for key, label in (("t0107", "abuse"), ("t0167", "ad")):
            self.first[key]["label"] = label
        swapped = self.calculate()
        self.assertEqual(swapped["initial"], self.saved["initial"])
        with self.assertRaisesRegex(ValueError, "编号及标签"):
            annotations.check_snapshot(swapped, self.saved)


if __name__ == "__main__":
    unittest.main()
