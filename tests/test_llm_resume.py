"""审核断点只在临时目录中模拟，所有预测均使用 mock。"""
from contextlib import redirect_stderr, redirect_stdout
import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from scripts import run_llm_experiment as experiment


class ResumeTests(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)
        # 仅复制新实验的源码输入，测试不读写任何历史实验目录。
        for name in ("scripts/run_llm_experiment.py", "ml/llm_client.py", "ml/audit_generalization.py"):
            target = self.root / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes((experiment.ROOT / name).read_bytes().replace(b"\r\n", b"\n"))
        self.data = self.root / "data/texts.csv"
        self.data.parent.mkdir()
        self.data.write_bytes(("text_id,text,label,label_source\n"
                               "t0004,明天一起自习,normal,groupA\n"
                               "t0002,低价出售考试答案,ad,groupA\n"
                               "t0003,你这个笨蛋,abuse,groupA\n"
                               "t0001,一起去图书馆吗,normal,groupA\n").encode("utf-8"))
        self.out = self.root / "trial"
        self.meta = self.out / "run_metadata.json"
        self.checkpoint = self.out / "per_sample.jsonl"
        self.args = ["--backend", "mock", "--out", str(self.out), "--limit", "4"]
        for context in (patch.object(experiment, "ROOT", self.root),
                        patch.object(experiment, "git_commit", return_value="test"),
                        patch.object(experiment.llm_client, "_post_json", side_effect=AssertionError("offline"))):
            context.start()
            self.addCleanup(context.stop)

    def invoke(self, *extra):
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            experiment.main(self.args + list(extra))

    def interrupt(self, *extra):
        original = experiment.llm_client.LLMClient.moderate

        def stop(client, text):
            if client.calls == 2:
                raise KeyboardInterrupt
            return original(client, text)

        with patch.object(experiment.llm_client.LLMClient, "moderate", stop):
            with self.assertRaises(KeyboardInterrupt):
                self.invoke(*extra)
        self.assertEqual(len(self.checkpoint.read_bytes().splitlines()), 2)

    def assert_rejected(self, *extra):
        def snapshot():
            return {p.name: p.read_bytes() for p in self.out.iterdir()}
        before = snapshot()
        with patch.object(experiment.llm_client.LLMClient, "moderate") as call:
            with self.assertRaises(SystemExit) as rejected:
                self.invoke("--resume", *extra)
            self.assertEqual(rejected.exception.code, 2)
            call.assert_not_called()
        self.assertEqual(before, snapshot())

    def test_resume_preserves_prefix_calls_and_order_across_line_endings(self):
        self.interrupt()
        prefix = self.checkpoint.read_bytes()
        initial = json.loads(self.meta.read_bytes())
        for path in (self.data, self.root / "ml/llm_client.py"):
            path.write_bytes(path.read_bytes().replace(b"\n", b"\r\n"))
        self.invoke("--resume")
        self.assertTrue(self.checkpoint.read_bytes().startswith(prefix))
        metadata = json.loads(self.meta.read_bytes())
        self.assertEqual(metadata["started_at"], initial["started_at"])
        self.assertEqual(metadata["resumes"][0]["prefix_n"], 2)
        self.assertEqual(metadata["run_status"], "completed")
        ids = ["t0004", "t0002", "t0003", "t0001"]
        expected = hashlib.sha256(json.dumps(ids, separators=(",", ":")).encode()).hexdigest()
        self.assertEqual(metadata["sample_ids_sha256"], expected)
        rows = json.loads((self.out / "per_sample.json").read_bytes())
        self.assertEqual([r["text_id"] for r in rows], ids)
        summary = json.loads((self.out / "summary.json").read_bytes())
        self.assertEqual(summary["chat_calls"], 4)
        self.assertEqual(summary["elapsed_sec"], round(sum(r["elapsed_sec"] for r in rows), 3))

    def test_old_or_finished_receipts_are_read_only(self):
        self.invoke()
        self.assert_rejected()
        self.meta.write_bytes(b'{"schema":"llm-moderation-experiment/v1","run_status":"failed"}')
        self.assert_rejected()
        self.meta.write_bytes(b'{}')
        self.assert_rejected()

    def test_reject_changed_identity_seeds_or_configuration(self):
        self.interrupt()
        metadata = json.loads(self.meta.read_bytes())
        for key, value in (("backend", "spark"), ("model", "other"), ("random_seed", 11),
                           ("generation_seed", 20260102), ("implementation_sha256_lf", {}),
                           ("run_id", "other"), ("sample_ids_sha256", "other")):
            with self.subTest(field=key):
                experiment.write_json(self.meta, dict(metadata, **{key: value}))
                self.assert_rejected()
        experiment.write_json(self.meta, metadata)
        self.assert_rejected("--limit", "3")

    def test_reject_changed_data_or_implementation(self):
        self.interrupt()
        for path in (self.data, self.root / "ml/audit_generalization.py", self.root / "ml/llm_client.py",
                     self.root / "scripts/run_llm_experiment.py"):
            with self.subTest(source=path.name):
                before = path.read_bytes()
                path.write_bytes(before + b"\n")
                self.assert_rejected()
                path.write_bytes(before)

    def test_reject_foreign_reordered_or_damaged_prefix(self):
        self.interrupt()
        left, right = self.checkpoint.read_bytes().splitlines(keepends=True)
        for invalid in (right + left, left + left, left + right[:15], left + b"\n"):
            self.checkpoint.write_bytes(invalid)
            self.assert_rejected()
        for field, value in (("text_id", "t0003"), ("text", "不同内容"), ("gold", "ad"),
                             ("run_id", "another"), ("row_sha256", "invalid")):
            with self.subTest(field=field):
                row = json.loads(left)
                row.pop("row_sha256")
                row[field] = value
                if field != "row_sha256":
                    row["row_sha256"] = experiment.sha256_json(row)
                self.checkpoint.write_bytes((json.dumps(row) + "\n").encode() + right)
                self.assert_rejected()

    def test_smoke_has_its_own_ordered_sample_and_cannot_mix_with_d2(self):
        self.interrupt("--smoke")
        self.assert_rejected()
        self.invoke("--smoke", "--resume")
        meta = json.loads(self.meta.read_bytes())
        self.assertIsNone(meta["texts_csv_sha256_lf"])
        self.assertIsNone(meta["generation_seed"])
        self.assertEqual(meta["sample_ids_sha256"], experiment.sha256_json([t[0] for t in experiment.SMOKE_TEXTS]))


if __name__ == "__main__":
    unittest.main()
