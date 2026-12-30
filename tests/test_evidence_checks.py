"""回归检查仅读取已归档的请求，损坏场景使用内存副本或临时文件。"""
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import verify
from scripts import summarize_results


def digest(data):
    return hashlib.sha256(data).hexdigest()


class EvidenceChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.perf = verify.read_json("results/performance.json")
        cls.files = {(v, c, r): verify.RESULTS / "perf_raw" / v / f"c{c}_r{r}.jsonl"
                     for v in verify.VARIANTS for c in verify.LEVELS for r in range(1, 4)}
        cls.rows = verify.read_measurements(cls.perf, cls.files)

    def test_line_endings_only(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "source.py"
            lf, crlf = b"x = 1\n", b"x = 1\r\n"
            for before, after in ((lf, crlf), (crlf, lf)):
                path.write_bytes(after)
                self.assertFalse(verify.text_matches(path, digest(before)))
                self.assertTrue(verify.text_matches(path, digest(before), digest(lf)))
                self.assertFalse(verify.text_matches(path, digest(b"wrong"), digest(lf)))
                self.assertFalse(verify.text_matches(path, digest(after), digest(b"wrong")))
            path.write_bytes(b"x = 2\n")
            self.assertFalse(verify.text_matches(path, digest(crlf), digest(lf)))

    def test_performance_source_manifest_requires_all_inputs(self):
        with TemporaryDirectory() as directory, patch.object(verify, "ROOT", Path(directory)):
            for name in verify.PERF_SOURCES | {"reports/perf/requests.json"}:
                path = Path(directory) / name
                path.parent.mkdir(exist_ok=True, parents=True)
                path.write_bytes(b"abc\n")
            raw, lf = digest(b"abc\r\n"), digest(b"abc\n")
            perf = {"schema": "final-performance-run/v2",
                    "source_sha256": dict.fromkeys(verify.PERF_SOURCES, raw),
                    "source_sha256_lf": dict.fromkeys(verify.PERF_SOURCES, lf),
                    "protocol": {"requests_sha256": raw, "requests_sha256_lf": lf}}
            self.assertTrue(verify.performance_sources_match(perf))
            perf["source_sha256_lf"].pop("ml/recommend_service.py")
            self.assertFalse(verify.performance_sources_match(perf))
            perf.update(schema="final-performance-run/v1", source_sha256={})
            self.assertFalse(verify.performance_sources_match(perf))

    def test_detect_invalid_request_even_when_total_unchanged(self):
        target = next(iter(self.files.values()))
        original = Path.read_text
        lines = original(target, encoding="utf-8").splitlines()
        for mutation in ({"concurrency": 99}, {"http_status": 500}, {"user_id": "other"},
                         {"stage_score_ms": float("nan")}, {"request_id": json.loads(lines[1])["request_id"]}):
            first = dict(json.loads(lines[0]), **mutation)
            text = "\n".join([json.dumps(first)] + lines[1:])

            def read(path, *args, **kwargs):
                return text if path == target else original(path, *args, **kwargs)

            with self.subTest(mutation=mutation), patch.object(Path, "read_text", read):
                with self.assertRaises(ValueError):
                    verify.read_measurements(self.perf, self.files)

    def test_pairing_rejects_changed_response(self):
        verify.verify_pairs(self.perf, self.rows)
        key = (verify.VARIANTS[1], 4, 2)
        changed = dict(self.rows)
        changed[key] = dict(changed[key])
        first = next(iter(changed[key]))
        changed[key][first] = dict(changed[key][first], response_sha256="0" * 64)
        with self.assertRaisesRegex(ValueError, "响应不一致"):
            verify.verify_pairs(self.perf, changed)

    def test_percentile_checks_both_csv_and_raw_rows(self):
        slices = verify.read_csv("results/perf_slices.csv")
        verify.verify_percentiles(self.perf, slices, self.rows)
        altered = [dict(slices[0], stage_reason_ms_p95="999999")] + slices[1:]
        with self.assertRaisesRegex(ValueError, "stage_reason_ms_p95"):
            verify.verify_percentiles(self.perf, altered, self.rows)
        key = (verify.VARIANTS[0], 1, 1)
        changed = dict(self.rows)
        changed[key] = {rid: dict(row, server_total_ms=999999) for rid, row in changed[key].items()}
        with self.assertRaisesRegex(ValueError, "server_total_ms_p95"):
            verify.verify_percentiles(self.perf, slices, changed)

    def test_missing_run_metadata_rejected(self):
        for runs in (self.perf["runs"][:-1], self.perf["runs"][:-1] + self.perf["runs"][:1]):
            with self.assertRaisesRegex(ValueError, "元数据"):
                verify.read_measurements(dict(self.perf, runs=runs), self.files)

    def test_replay_failure_or_partial_run_not_reported_as_success(self):
        result = {"status": "FAIL", "stages": {"models": {"exit_code": 2}}}
        line = summarize_results.replay_lines(result)[0]
        self.assertIn("models=2", line)
        self.assertIn("未执行", line)
        result["stages"]["replay"] = {"exit_code": 1, "different_outputs": ["x.csv"]}
        self.assertIn("x.csv", summarize_results.replay_lines(result)[0])


if __name__ == "__main__":
    unittest.main()
