"""校园帖展示文件与课程原始数据的对齐检查。"""
import csv
import json
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class PostCatalogTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with (ROOT / "data/items.csv").open(encoding="utf-8", newline="") as f:
            cls.items = {row["item_id"]: row for row in csv.DictReader(f)}
        cls.posts = json.loads((ROOT / "app/static/posts.json").read_text(encoding="utf-8"))

    def test_every_original_item_has_a_post_by_its_owner(self):
        self.assertEqual(self.posts.keys(), self.items.keys())
        for item_id, item in self.items.items():
            with self.subTest(item_id=item_id):
                self.assertEqual(self.posts[item_id]["owner_id"], item["owner_id"])

    def test_posts_have_distinct_titles_and_bodies(self):
        for field in ("title", "body"):
            values = [post[field].strip() for post in self.posts.values()]
            self.assertNotIn("", values)
            self.assertEqual(len(values), len(set(values)))
            for value in values:
                self.assertNotRegex(value, r"^内容\d+$")
