from __future__ import annotations

import json
import tempfile
import unittest
from fractions import Fraction
from pathlib import Path
from unittest.mock import patch

from vortex.day1_claw_layer import (
    apply_claw_layer,
    build_overlay_filter,
    _validate_https_url,
)


class Day1CreativeClawTests(unittest.TestCase):
    def test_no_url_skips_without_changing_any_video(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "DATA").mkdir()
            (root / "MP4").mkdir()
            qa_path = root / "DATA" / "final_video_qa.json"
            qa_path.write_text(json.dumps({"passed": True}), encoding="utf-8")
            record = apply_claw_layer(root, bumper_url="")
            self.assertFalse(record["applied"])
            self.assertEqual(record["status"], "skipped")
            self.assertEqual(json.loads(qa_path.read_text())["creative_claw_layer"], record)
            self.assertFalse(list((root / "MP4").iterdir()))

    def test_rejects_insecure_or_local_urls(self):
        for value in (
            "http://example.com/video.mp4",
            "https://localhost/video.mp4",
            "https://127.0.0.1/video.mp4",
            "https://192.168.1.10/video.mp4",
            "https://example.local/video.mp4",
        ):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    _validate_https_url(value)

    def test_accepts_public_https_host(self):
        url, host = _validate_https_url("https://media.example.com/fpl-vortex.mp4?token=sample")
        self.assertEqual(host, "media.example.com")
        self.assertTrue(url.startswith("https://"))

    def test_overlay_is_video_only_and_keeps_audio_on_original_input(self):
        graph = build_overlay_filter(3840, 2160, Fraction(30, 1), 5.0)
        self.assertIn("scale=3840:2160", graph)
        self.assertIn("eof_action=pass", graph)
        self.assertIn("repeatlast=0", graph)
        self.assertIn("between(t,0,5.000000)", graph)
        self.assertNotIn("[0:a]", graph)
        self.assertNotIn("[1:a]", graph)

    def test_overlay_refuses_invalid_dimensions_or_duration(self):
        with self.assertRaises(ValueError):
            build_overlay_filter(0, 2160, Fraction(30, 1), 5.0)
        with self.assertRaises(ValueError):
            build_overlay_filter(3840, 2160, Fraction(30, 1), 9.0)


if __name__ == "__main__":
    unittest.main()
