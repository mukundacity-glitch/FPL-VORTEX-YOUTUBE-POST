from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timedelta, timezone
import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import MagicMock, patch

from day2 import shared, youtube


class SharedTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 12, 9, tzinfo=timezone.utc)
        self.deadline = self.now + timedelta(days=3)
        self.boot = {
            "events": [{"id": i, "is_next": i == 15, "deadline_time":
                        (self.deadline + timedelta(weeks=i-15)).isoformat()} for i in range(1, 39)],
            "teams": [{"id": i} for i in range(1, 21)],
            "elements": [{"id": 1, "code": 55, "team": 1, "now_cost": 55,
                          "selected_by_percent": "2.4", "transfers_in_event": 123, "transfers_out_event": 2}],
        }
        self.fixtures = [
            {"id": 1, "team_h": 1, "team_a": 2, "event": 15},
            {"id": 2, "team_h": 3, "team_a": 1, "event": 15},
            {"id": 3, "team_h": 1, "team_a": 4, "event": None},
        ]
        self.players = {"metadata": {"season": "2026-27", "next_gameweek": 15,
                                    "settled_gameweeks": [14], "next_deadline_utc": self.deadline.isoformat(),
                                    "generated_at": self.now.isoformat()},
                        "players": [{"player_id": 1, "player_code": 55, "team_id": 1, "price_gbp_m": 5.5,
                                     "ownership_pct": 2.4, "transfers_in_event": 123, "transfers_out_event": 2,
                                     "research_xpts": 999}]}
        self.clubs = {"metadata": {"season": "2026-27", "settled_gameweeks": [14]},
                      "teams": [{"team_id": i} for i in range(1, 21)]}

    def observe(self):
        return shared.overlay_observed(self.boot, self.players, self.clubs,
                                       "2026-27", 15, self.deadline, self.now)

    def test_official_deadline_double_and_unassigned_fixture(self):
        self.assertEqual(shared.edition(self.boot, self.fixtures, self.now), ("2026-27", 15, self.deadline))
        with self.assertRaisesRegex(ValueError, "deadline"):
            shared.edition(self.boot, self.fixtures, self.deadline)
        with self.assertRaisesRegex(ValueError, "duplicate"):
            shared.edition(self.boot, self.fixtures + [self.fixtures[0]], self.now)

    def test_consistent_observations_never_export_research(self):
        self.assertEqual(self.observe(), self.boot)
        self.assertIsNot(self.observe(), self.boot)

    def test_missing_mixed_stale_conflicting_input_rejected(self):
        fresh = deepcopy(self.players)
        cases = (
            ("season", "2025-26", "official edition"),
            ("next_gameweek", 14, "official edition"),
            ("generated_at", (self.now-timedelta(hours=31)).isoformat(), "freshness"),
        )
        for key, bad, error in cases:
            with self.subTest(key=key):
                self.players = deepcopy(fresh)
                self.players["metadata"][key] = bad
                with self.assertRaisesRegex(ValueError, error):
                    self.observe()
        self.players = deepcopy(fresh)
        self.players["players"][0]["ownership_pct"] = 2.5
        with self.assertRaisesRegex(ValueError, "Live market moved"):
            self.observe()
        self.players = deepcopy(fresh)
        self.players["players"][0]["player_code"] = 99
        with self.assertRaisesRegex(ValueError, "identity"):
            self.observe()

    def test_hash_mismatch_and_wrong_mode_fail(self):
        raw = b"approved"
        sha = hashlib.sha256(raw).hexdigest()
        self.assertEqual(shared.verify(raw, sha), raw)
        with self.assertRaisesRegex(ValueError, "integrity"):
            shared.verify(raw + b"!", sha)
        for quality, (w, h, fps) in shared.SPECS.items():
            self.assertTrue(youtube.measure_mode(dict(width=w, height=h, fps=fps, codec="h264"), quality))
            self.assertFalse(youtube.measure_mode(dict(width=w, height=h, fps=fps+1, codec="h264"), quality))


class UploadTests(unittest.TestCase):
    def test_draft_is_distinct_and_never_blocks_final(self):
        mock = MagicMock()
        mock.playlistItems().list().execute.return_value = {"items": [{"contentDetails": {"videoId":"draft"}}]}
        mock.videos().list().execute.return_value = {
            "items": [{"id":"draft", "snippet":{"title":"[DRAFT] actual title",
                     "tags":["fplv-day2-2026-27-gw15-draft"]}, "status":{"privacyStatus":"private"}}],
        }
        channel = {"uploads":"uploads"}
        self.assertIsNone(youtube._find_existing(mock, channel, {"edition_key":"fplv-day2-2026-27-gw15-final",
                                                                  "metadata":{"title":"actual title"}}))
        self.assertEqual(youtube._find_existing(mock, channel, {"edition_key":"fplv-day2-2026-27-gw15-draft",
                                                                "metadata":{"title":"[DRAFT] changed date"}}), "draft")

    def test_already_uploaded_private_video_is_reconciled_without_insert(self):
        package = {"package_path": "path"}
        with tempfile.TemporaryDirectory() as d, \
                patch.object(youtube, "_validate_package", return_value=package), \
                patch.object(youtube, "_youtube_service"), \
                patch.object(youtube, "_verify_channel", return_value={"id": "test", "title": "test"}), \
                patch.object(youtube, "_find_existing", return_value="old-private"), \
                patch.object(youtube, "_confirm_private") as verify, \
                patch.object(youtube, "_insert_private_video") as insert:
            (Path(d) / "Data").mkdir()
            result = youtube.upload_private(Path(d))
            self.assertEqual(result["status"], "private_upload_complete")
            self.assertFalse(result["fresh_upload"])
            insert.assert_not_called()
            verify.assert_called_once()

    def test_unreconciled_retry_does_not_insert(self):
        with tempfile.TemporaryDirectory() as d, \
                patch.object(youtube, "_validate_package", return_value={"package_path":"path"}), \
                patch.object(youtube, "_youtube_service"), \
                patch.object(youtube, "_verify_channel", return_value={"id": "test", "title": "test"}), \
                patch.object(youtube, "_find_existing", return_value=None), \
                patch.object(youtube, "_insert_private_video") as insert, \
                patch.dict("os.environ", {"GITHUB_RUN_ATTEMPT":"2"}):
            (Path(d) / "Data").mkdir()
            with self.assertRaisesRegex(RuntimeError, "blind insert"):
                youtube.upload_private(Path(d))
            insert.assert_not_called()
