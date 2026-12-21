"""Public availability must never be confused with a completed Day 3 render."""
import io
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from day3 import live_evidence, readiness


class ReadinessTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, DAY3_ALLOW_PARTIAL="0"))
        now = datetime.now(timezone.utc)
        self.deadline = (now + timedelta(days=1)).isoformat()
        self.events = [{"id": 14, "deadline_time": (now - timedelta(days=1)).isoformat()},
                       {"id": 15, "deadline_time": self.deadline}]
        self.fixture = {"id": 134, "event": 14, "started": True, "finished": False,
                        "finished_provisional": True, "team_h_score": 0, "team_a_score": 0}
        self.paths = []

    def load(self, path):
        self.paths.append(path)
        return {"/bootstrap-static/": {"events": self.events}, "/fixtures/": [self.fixture]}[path]

    def gate(self):
        with tempfile.TemporaryDirectory() as root:
            out, summary = Path(root) / "output", Path(root) / "summary"
            with patch.dict(os.environ, GITHUB_OUTPUT=str(out), GITHUB_STEP_SUMMARY=str(summary)), redirect_stdout(io.StringIO()) as log:
                code = readiness.main(self.load)
            return code, out.read_text() if out.exists() else "", summary.read_text() if summary.exists() else "", log.getvalue()

    def test_deferred_is_nonzero_leaves_no_job_output_and_names_fixture(self):
        self.events[1]["data_checked"] = True  # lock from wrong week does not count
        code, out, summary, log = self.gate()
        self.assertEqual((code, out), (75, ""))
        self.assertIn("DEFERRED", summary)
        self.assertIn("No production or upload was started", summary)
        self.assertIn("GW14 fixture #134", log)
        self.assertEqual(self.paths, ["/bootstrap-static/", "/fixtures/"])

    def test_production_can_start_with_unfinished_review(self):
        future = {"id": 135, "event": 15, "started": False}
        self.load = lambda path: {"/bootstrap-static/": {"events": self.events},
                                  "/fixtures/": [self.fixture, future]}[path]
        with patch.dict(os.environ, DAY3_ALLOW_PARTIAL="1"):
            code, out, summary, _ = self.gate()
        self.assertEqual(code, 0)
        self.assertIn("gw=15", out)
        self.assertIn("provisional", summary)

    def test_final_or_verified_score_lock_allows_capture_only(self):
        for patch_values in ({"finished": True}, {}):
            with self.subTest(patch_values=patch_values), patch.dict(self.fixture, patch_values):
                self.events[0]["data_checked"] = not patch_values
                code, out, _, log = self.gate()
                self.assertEqual(code, 0)
                self.assertEqual(out.splitlines(), ["gw=15", "deadline=" + self.deadline])
                self.assertIn("reverified", log)
        self.fixture["team_a_score"] = None
        self.assertEqual(self.gate()[0], 75)

    def test_capture_rechecks_preflight_target_and_fresh_fixture_data(self):
        with self.assertRaisesRegex(RuntimeError, "target changed"):
            live_evidence.capture_evidence(loader=self.load, expected_target=(15, "different"), max_wait_seconds=0)
        with self.assertRaisesRegex(RuntimeError, "DEFERRED"):
            live_evidence.capture_evidence(loader=self.load, expected_target=(15, self.deadline), max_wait_seconds=0)
        self.assertEqual(self.paths, ["/bootstrap-static/", "/fixtures/"] * 2)

    def test_empty_or_unavailable_source_is_an_error_not_readiness(self):
        with self.assertRaisesRegex(RuntimeError, "empty official"):
            readiness.check(lambda path: [] if path == "/fixtures/" else {"events": self.events})
        with self.assertRaises(OSError):
            readiness.check(lambda _: (_ for _ in ()).throw(OSError("unavailable")))


if __name__ == "__main__":
    unittest.main()
