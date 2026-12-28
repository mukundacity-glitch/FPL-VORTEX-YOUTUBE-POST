"""Regression: a fresh manual dispatch must never reuse another run's video."""
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, patch

from day2 import youtube


class ManualUploadIdentityTests(unittest.TestCase):
    def test_run_tag_is_stable_across_attempts(self):
        with patch.dict("os.environ", {"GITHUB_RUN_ID": "123", "GITHUB_RUN_ATTEMPT": "1"}):
            self.assertEqual(youtube.manual_run_tag(), "fplv-day2-run-123")
        with patch.dict("os.environ", {"GITHUB_RUN_ID": "123", "GITHUB_RUN_ATTEMPT": "2"}):
            self.assertEqual(youtube.manual_run_tag(), "fplv-day2-run-123")
        with patch.dict("os.environ", {"GITHUB_RUN_ID": "124"}):
            self.assertEqual(youtube.manual_run_tag(), "fplv-day2-run-124")

    def test_previous_same_gameweek_and_title_do_not_block_new_dispatch(self):
        client = MagicMock()
        client.playlistItems().list().execute.return_value = {
            "items": [{"contentDetails": {"videoId": "old"}}]
        }
        edition = "fplv-day2-2026-27-gw16-final"
        title = "same title"
        client.videos().list().execute.return_value = {"items": [{
            "id": "old", "snippet": {"title": title, "tags": [edition, "fplv-day2-run-123"]},
            "status": {"privacyStatus": "private"},
        }]}
        package = {"edition_key": edition, "run_tag": "fplv-day2-run-124",
                   "metadata": {"title": title}}
        self.assertIsNone(youtube._find_existing(client, {"uploads": "playlist"}, package))
        package["run_tag"] = "fplv-day2-run-123"
        self.assertEqual(youtube._find_existing(client, {"uploads": "playlist"}, package), "old")

    def test_missing_readback_retries_without_inserting(self):
        client = MagicMock()
        client.videos().list().execute.side_effect = [
            {"items": []},
            {"items": [{"id": "video", "snippet": {"channelId": "channel", "title": "title",
                "tags": ["fplv-day2-run-123"]}, "status": {"privacyStatus": "private", "uploadStatus": "uploaded"}}]},
        ]
        with patch.object(youtube.time, "sleep") as sleep:
            youtube._confirm_private(client, "video", channel_id="channel",
                                     run_tag="fplv-day2-run-123", expected_title="title")
        sleep.assert_called_once_with(2)
        client.videos().insert.assert_not_called()

    @patch.object(youtube.time, "sleep")
    def test_tags_arrive_after_private_video(self, sleep):
        client = MagicMock()
        item = {"id": "video", "status": {"privacyStatus": "private", "uploadStatus": "uploaded"}}
        snippet = {"channelId": "channel", "title": "title"}
        client.videos().list().execute.side_effect = [
            {"items": [dict(item, snippet=snippet)]},
            {"items": [dict(item, snippet=dict(snippet, tags=["run"]))]},
        ]
        youtube._confirm_private(client, "video", channel_id="channel", run_tag="run", expected_title="title")
        sleep.assert_called_once_with(2)
        client.videos().insert.assert_not_called()

    def test_upload_diagnostic_does_not_expose_private_response(self):
        error = RuntimeError("private-video-id")
        error.resp = SimpleNamespace(status=403)
        error.content = b'{"error":{"errors":[{"reason":"quotaExceeded","message":"secret"}]}}'
        with TemporaryDirectory() as temp:
            summary = Path(temp) / "summary"
            with patch.dict("os.environ", {"GITHUB_STEP_SUMMARY": str(summary)}):
                with patch.object(youtube, "_validate_package", side_effect=error):
                    with self.assertRaises(RuntimeError):
                        youtube.upload_private(Path(temp))
            self.assertEqual(summary.read_text(),
                "### Day 2 YouTube delivery\n- Day 2 private delivery stopped: package (HTTP 403) [quotaExceeded]\n")
        error.content = b'{"error":{"errors":[{"reason":"private-video-id"}]}}'
        self.assertEqual(youtube._safe_upload_failure("verify", error),
                         "Day 2 private delivery stopped: verify (HTTP 403)")

    @patch.object(youtube.time, "sleep")
    def test_remote_delivery_requires_matching_channel_run_title_and_status(self, sleep):
        client = MagicMock()
        item = {"id": "video", "snippet": {"channelId": "channel", "title": "title",
                "tags": ["fplv-day2-run-123"]}, "status": {"privacyStatus": "private",
                "uploadStatus": "uploaded"}}
        client.videos().list().execute.return_value = {"items": [item]}
        def verify():
            youtube._confirm_private(client, "video", channel_id="channel",
                                     run_tag="fplv-day2-run-123", expected_title="title")
        verify()
        for key, value in (("channelId", "other"), ("title", "old"), ("tags", []), ("tags", ["other"])):
            with self.subTest(key=key), patch.dict(item["snippet"], {key: value}):
                with self.assertRaises(RuntimeError):
                    verify()
        for key, value in (("uploadStatus", "rejected"), ("privacyStatus", "public")):
            with self.subTest(key=key), patch.dict(item["status"], {key: value}):
                with self.assertRaises(RuntimeError):
                    verify()


if __name__ == "__main__":
    unittest.main()
