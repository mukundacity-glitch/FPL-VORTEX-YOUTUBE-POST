from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from day3.assemble_video import briefing_data_sha256, source_data_sha256
from day3.publish_private import verify_render_bundle


class RenderBundleVerificationTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime.now(timezone.utc).replace(microsecond=0)
        self.live = {
            "next_gameweek": 13,
            "deadline": (self.now + timedelta(days=2)).isoformat(),
            "events": [{"id": 13, "is_next": True}],
            "teams": [{"id": 1, "short_name": "ARS"}],
            "element_types": [{"id": 3, "singular_name_short": "MID"}],
            "elements": [{"id": 1, "web_name": "Player", "ep_next": "7.2"}],
            "fixtures": [{"id": 99, "event": 13, "team_h": 1, "team_a": 2}],
        }
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root / "DATA").mkdir()
        (self.root / "MP4").mkdir()
        self.video = self.root / "MP4" / "COMBINED.mp4"
        self.video.write_bytes(b"rendered-mp4-bytes")

        data = self.root / "DATA"
        assets = {
            "Day3_Narration.txt": b"British English narration",
            "Day3_Voiceover.m4a": b"voiceover audio bytes",
            "Day3_Captions.srt": b"1\n00:00:00,000 --> 00:00:01,000\nCaption\n",
        }
        for filename, content in assets.items():
            (data / filename).write_bytes(content)
        digest = lambda content: hashlib.sha256(content).hexdigest()
        self.manifest = {
            "gameweek": 13,
            "next_gameweek": 13,
            "deadline": self.live["deadline"],
            "captured_at": (self.now - timedelta(minutes=10)).isoformat(),
            "source_sha256": source_data_sha256(self.live),
            "width": 1920,
            "height": 1080,
            "fps": 30,
            "bytes": self.video.stat().st_size,
            "sha256": digest(self.video.read_bytes()),
            "voiceover": {
                "script": "Day3_Narration.txt",
                "script_sha256": digest(assets["Day3_Narration.txt"]),
                "audio": "Day3_Voiceover.m4a",
                "audio_sha256": digest(assets["Day3_Voiceover.m4a"]),
                "captions": "Day3_Captions.srt",
                "captions_sha256": digest(assets["Day3_Captions.srt"]),
            },
        }
        self.manifest_path = data / "day3_video_manifest.json"
        self.write_manifest()

    def write_manifest(self):
        self.manifest_path.write_text(json.dumps(self.manifest), encoding="utf-8")

    def loader(self):
        return lambda: self.live

    def verify(self, *, now=None):
        return verify_render_bundle(
            self.root, self.video, live_data_loader=self.loader(), now=now or self.now,
        )

    def test_complete_bundle_and_unchanged_official_data_pass(self):
        result = self.verify()
        self.assertEqual(result["source_sha256"], source_data_sha256(self.live))

    def test_changed_mp4_digest_is_rejected(self):
        self.video.write_bytes(b"tampered-mp4-bytes")
        with self.assertRaisesRegex(RuntimeError, "SHA-256"):
            self.verify()

    def test_each_voiceover_asset_is_required_and_digest_checked(self):
        for filename, message in (
            ("Day3_Narration.txt", "script"),
            ("Day3_Voiceover.m4a", "audio"),
            ("Day3_Captions.srt", "captions"),
        ):
            with self.subTest(filename=filename):
                path = self.root / "DATA" / filename
                original = path.read_bytes()
                path.write_bytes(b"tampered")
                with self.assertRaisesRegex(RuntimeError, message):
                    self.verify()
                path.write_bytes(original)
                path.unlink()
                with self.assertRaisesRegex(RuntimeError, message):
                    self.verify()
                path.write_bytes(original)

    def test_changed_gameweek_deadline_or_source_data_is_rejected(self):
        changes = ("gameweek", "deadline", "source")
        for label in changes:
            with self.subTest(label=label):
                self.live = {
                    "next_gameweek": 13,
                    "deadline": (self.now + timedelta(days=2)).isoformat(),
                    "events": [{"id": 13, "is_next": True}],
                    "teams": [{"id": 1, "short_name": "ARS"}],
                    "element_types": [{"id": 3, "singular_name_short": "MID"}],
                    "elements": [{"id": 1, "web_name": "Player", "ep_next": "7.2"}],
                    "fixtures": [{"id": 99, "event": 13, "team_h": 1, "team_a": 2}],
                }
                self.manifest["source_sha256"] = source_data_sha256(self.live)
                self.manifest["deadline"] = self.live["deadline"]
                self.write_manifest()
                if label == "gameweek":
                    self.live["next_gameweek"] = 14
                elif label == "deadline":
                    self.live["deadline"] = (self.now + timedelta(days=3)).isoformat()
                else:
                    self.live["elements"][0]["ep_next"] = "8.1"
                with self.assertRaises(RuntimeError):
                    self.verify()

    def test_briefing_digest_ignores_unpublished_api_fields_only(self):
        self.manifest.update(plan="TRANSFER", transfer_mode="AUTO",
                             briefing_sha256=briefing_data_sha256(self.live, "TRANSFER", "AUTO"))
        self.write_manifest()
        self.live["events"][0]["transfers_made"] = 100
        self.live["elements"][0]["transfers_in_event"] = 500
        self.live["captured_at"] = self.now.isoformat()
        self.verify()
        self.live["elements"][0]["ep_next"] = "8.1"
        with self.assertRaisesRegex(RuntimeError, "briefing changed"):
            self.verify()

    def test_capture_older_than_three_hours_is_rejected(self):
        self.manifest["captured_at"] = (self.now - timedelta(hours=4)).isoformat()
        self.write_manifest()
        with self.assertRaisesRegex(RuntimeError, "freshness window"):
            self.verify()


if __name__ == "__main__":
    unittest.main()
