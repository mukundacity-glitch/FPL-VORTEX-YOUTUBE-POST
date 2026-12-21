import json
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import Mock

from video_studio.snapshot import completed_gameweeks, next_gameweek, stage, verify_local


class SnapshotTests(unittest.TestCase):
    def setUp(self):
        self.bootstrap = {"elements": [{"id": 1}], "teams": [{"id": 1}],
            "events": [
                {"id": 1, "deadline_time": "2026-08-01T12:00:00Z", "finished": True, "data_checked": True},
                {"id": 2, "deadline_time": "2026-08-08T12:00:00Z", "finished": True, "data_checked": False},
                {"id": 3, "deadline_time": "2026-08-15T12:00:00Z"}]}
        self.fixtures = [{"event": 1, "finished": True}, {"event": 2, "finished": True}]
        self.history = {"elements": [{"id": 1, "stats": {"total_points": 5}}]}
        self.fetch = Mock(side_effect={"/bootstrap-static/": self.bootstrap,
                                      "/fixtures/": self.fixtures,
                                      "/event/1/live/": self.history}.__getitem__)

    def test_next_deadline(self):
        self.assertEqual(next_gameweek(self.bootstrap,
                         datetime(2026, 8, 9, tzinfo=timezone.utc)), 3)

    def test_unchecked_review_is_not_settled(self):
        self.assertEqual(completed_gameweeks(self.bootstrap, self.fixtures), {1})

    def test_history_only_and_integrity(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "edition"
            receipt = stage(root, forecast=False, review_gameweeks=[1], fetch=self.fetch)
            self.assertIsNone(receipt["forecast"])
            self.assertEqual(verify_local(root), receipt)
            self.assertEqual(json.loads((root / "gw1-actual.json").read_text()), self.history)
            (root / "gw1-actual.json").write_text("{}")
            with self.assertRaisesRegex(ValueError, "checksum"):
                verify_local(root)

    def test_unsettled_history_has_no_partial_output(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "edition"
            with self.assertRaisesRegex(ValueError, "not officially settled"):
                stage(root, forecast=False, review_gameweeks=[2], fetch=self.fetch)
            self.assertFalse(root.exists())

    def test_failed_fetch_has_no_partial_output(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "edition"
            self.fetch.side_effect = RuntimeError("offline")
            with self.assertRaisesRegex(RuntimeError, "offline"):
                stage(root, forecast=False, fetch=self.fetch)
            self.assertFalse(root.exists())


if __name__ == "__main__":
    unittest.main()
