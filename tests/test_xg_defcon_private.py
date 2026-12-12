"""No network or credentials: exercise the same publish command as manual runs."""
from contextlib import ExitStack, redirect_stdout
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import MagicMock, patch

import xg_defcon_pipeline as pipeline


class PrivateDraftTests(unittest.TestCase):
    def setUp(self):
        self.ctx = ExitStack()
        self.addCleanup(self.ctx.close)
        self.root = Path(self.ctx.enter_context(tempfile.TemporaryDirectory()))
        self.env = {"XG_DEFCON_ROOT": str(self.root), "GITHUB_RUN_ID": "123",
                    "GITHUB_RUN_ATTEMPT": "1", "YOUTUBE_CHANNEL_ID": "configured"}
        self.ctx.enter_context(patch.dict(os.environ, self.env, clear=True))
        self.ctx.enter_context(patch.object(sys, "argv", ["xg_defcon_pipeline.py", "publish"]))
        metadata = {r: {"season": "2026/27", "gameweek": 14, "provisional": False}
                    for r in pipeline.REPORTS}
        self.ctx.enter_context(patch.object(pipeline, "read_report_metadata", return_value=metadata))
        for r in pipeline.REPORTS:
            p = self.root / "output" / r
            p.mkdir(parents=True)
            (p / "1.txt").write_text("Report\nKnown fake test caption.\n")
        self.file = self.root / pipeline.FINAL_MASTER
        self.file.write_bytes(b"F" * 100000)
        self.manifest = {"format": "youtube_video", "orientation": "16:9", "width": 1920, "height": 1080,
                         "fps": 30, "duration_seconds": 30, "voiceover": True,
                         "voice": "en-GB-RyanNeural", "gameweek": 14, "season": "2026/27"}
        (self.root / "video_manifest.json").write_text(json.dumps(self.manifest))
        self.service = MagicMock()
        self.channels = self.service.channels().list().execute
        self.channels.return_value = {"items": [{"id": "configured", "contentDetails":
                                        {"relatedPlaylists": {"uploads": "owned"}}}]}
        self.marker = "fpl-vortex-xg-defcon-run-123"
        self.remote = {"id": "test-video-id", "snippet": {"channelId": "configured", "tags": [self.marker]},
                       "status": {"privacyStatus": "private", "uploadStatus": "uploaded"}}
        self.service.videos().list.return_value.execute.return_value = {"items": [self.remote]}
        self.service.videos().insert.return_value.next_chunk.return_value = (None, {"id": self.remote["id"]})
        self.make_service = self.ctx.enter_context(patch.object(pipeline, "_youtube_service", return_value=self.service))
        self.media = self.ctx.enter_context(patch.object(pipeline, "_upload_media", return_value="fixture"))
        self.log = self.ctx.enter_context(redirect_stdout(io.StringIO()))

    def test_manual_command_inserts_only_private_unscheduled_master(self):
        pipeline.main()
        insert = self.service.videos().insert
        insert.assert_called_once()
        params = insert.call_args.kwargs
        self.assertFalse(params["notifySubscribers"])
        self.assertEqual(params["body"]["status"], {"privacyStatus": "private", "selfDeclaredMadeForKids": False})
        self.assertIn(self.marker, params["body"]["snippet"]["tags"])
        self.assertEqual(params["media_body"], "fixture")
        self.media.assert_called_once_with(self.file.resolve())
        self.assertNotIn("test-video-id", self.log.getvalue())
        self.assertFalse((self.root / "public_upload.json").exists())
        self.service.videos().update.assert_not_called()

    def test_wrong_channel_or_wrong_master_stops_before_insert(self):
        self.channels.return_value = {"items": [{"id": "other"}]}
        with self.assertRaisesRegex(RuntimeError, "configured channel"):
            pipeline.main()
        self.service.videos().insert.assert_not_called()
        self.file.rename(self.root / "FPL_VORTEX_XG_DEFCON_GAME_STATE.mp4")
        with self.assertRaisesRegex(RuntimeError, "incomplete 16:9 master"):
            pipeline.main()
        self.service.videos().insert.assert_not_called()

    def test_remote_private_channel_id_status_and_no_schedule_all_required(self):
        for update in [{"status": {"privacyStatus":"public","uploadStatus":"processed"}},
                       {"status": {"privacyStatus":"unlisted","uploadStatus":"uploaded"}},
                       {"status": {"privacyStatus":"private","uploadStatus":"uploaded","publishAt":"later"}},
                       {"status": {"privacyStatus":"private","uploadStatus":"rejected"}},
                       {"snippet": {"tags":[self.marker],"channelId":"other"}},
                       {"snippet": {"tags":["other"],"channelId":"configured"}},
                       {"id":"other"}]:
            self.service.videos().list.return_value.execute.return_value = {"items":[{**self.remote, **update}]}
            with self.subTest(update=update), self.assertRaisesRegex(RuntimeError, "unscheduled private draft"):
                pipeline.main()

    def test_same_run_retry_reuses_remote_draft_and_never_modifies_existing_upload(self):
        os.environ["GITHUB_RUN_ATTEMPT"] = "2"
        self.service.playlistItems().list.return_value.execute.return_value = {
            "items": [{"contentDetails":{"videoId": self.remote["id"]}}]}
        pipeline.main()
        self.service.videos().insert.assert_not_called()
        self.remote["status"]["privacyStatus"] = "public"  # owner published it
        with self.assertRaisesRegex(RuntimeError, "unscheduled private draft"):
            pipeline.main()
        self.service.videos().insert.assert_not_called()
        self.service.videos().update.assert_not_called()

    def test_retry_with_unknown_or_incomplete_history_does_not_insert(self):
        os.environ["GITHUB_RUN_ATTEMPT"] = "2"
        for items in [[], [{"contentDetails": {"videoId": "not-returned"}}]]:
            self.service.playlistItems().list.return_value.execute.return_value = {"items": items}
            with self.assertRaises(RuntimeError):
                pipeline.main()
        self.service.videos().insert.assert_not_called()

    def test_public_actions_must_not_copy_private_media(self):
        root = Path(__file__).resolve().parents[1]
        source = (root / ".github/workflows/xg-defcon.yml").read_text()
        self.assertNotIn("upload-artifact@", source)
        self.assertNotIn("pull_request_target:", source)
        self.assertIn("github.event_name == 'workflow_dispatch' && github.ref == 'refs/heads/main'", source)
        self.assertIn("GITHUB_STEP_SUMMARY=/dev/null python xg_defcon_pipeline.py publish >/dev/null 2>&1", source)
        self.assertIn("destination = root / FINAL_MASTER", (root / "xg_defcon_shorts.py").read_text())
        self.assertIn("video_path = root / FINAL_MASTER", (root / "xg_defcon_pipeline.py").read_text())
