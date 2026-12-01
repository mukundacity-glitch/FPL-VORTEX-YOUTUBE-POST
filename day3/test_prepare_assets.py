from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image

from day3 import prepare_assets
from day3.video_test_utils import write_valid_test_mp3


class PrepareDay3AssetsTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    @staticmethod
    def fake_download(url: str, destination: Path, *, minimum_bytes: int = 1024) -> None:
        destination.parent.mkdir(parents=True, exist_ok=True)
        if destination.suffix.lower() == ".png":
            # A textured 16:9 image keeps the fixture above the downloader's size gate.
            Image.effect_noise((1280, 720), 48).convert("RGB").save(
                destination, format="PNG"
            )
        else:
            destination.write_bytes(b"ID3" + b"creative-claw-fixture" * 700)

        if destination.stat().st_size < minimum_bytes:
            raise AssertionError(f"Fixture did not meet minimum size for {destination.name}")

    @staticmethod
    def fake_render_ident(
        image: Path, audio: Path, destination: Path, duration: float, *, closing: bool
    ) -> None:
        destination.write_bytes(b"FPL-VORTEX-IDENT" * 9_000)

    @staticmethod
    def fake_render_silent(image: Path, destination: Path, duration: float) -> None:
        destination.write_bytes(b"FPL-VORTEX-SILENT" * 5_000)

    def test_generates_every_required_media_and_png_asset(self) -> None:
        with (
            patch.object(prepare_assets, "_download", side_effect=self.fake_download),
            patch.object(prepare_assets, "_render_ident", side_effect=self.fake_render_ident),
            patch.object(prepare_assets, "_render_silent_still", side_effect=self.fake_render_silent),
        ):
            manifest = prepare_assets.prepare_assets(self.root)

        expected = {
            "opening.mp3", "outro.mp3", "Background_music.mp3",
            "opening.mp4", "outro.mp4", "popup.mp4", "trans.mp4",
            "1.png", "2.png", "3.png", "4.png", "5.png",
            "6.png", "7.png", "8.png", "9.png", "10.png",
        }
        self.assertTrue(expected.issubset({path.name for path in self.root.iterdir()}))
        for name in ("1.png", "2.png", "3.png", "4.png", "5.png", "6.png", "7.png",
                     "8.png", "9.png", "10.png"):
            with Image.open(self.root / name) as image:
                self.assertEqual(image.size, (3840, 2160), name)

        self.assertEqual(manifest["aspect_ratio"], "16:9")
        self.assertEqual(manifest["fps"], 30)
        self.assertTrue(manifest["all_required_assets_present"])
        self.assertEqual(manifest["images"]["4.png"], "FPL-SHORTS-1 template A")
        self.assertEqual(manifest["images"]["6.png"], "copy of 5.png")
        self.assertEqual(manifest["images"]["7.png"], "copy of 8.png")

        saved = json.loads((self.root / "day3_asset_manifest.json").read_text())
        self.assertEqual(saved, manifest)
        self.assertIn("FPL-SHORTS-1", saved["source_repository"])

    def test_template_downloader_rejects_non_16_by_9_artwork(self) -> None:
        def square_download(url: str, destination: Path, *, minimum_bytes: int = 1024) -> None:
            destination.parent.mkdir(parents=True, exist_ok=True)
            Image.effect_noise((1280, 1280), 48).convert("RGB").save(
                destination, format="PNG"
            )

        with patch.object(prepare_assets, "_download", side_effect=square_download):
            with self.assertRaisesRegex(RuntimeError, "must be a usable 16:9 PNG"):
                prepare_assets._download_template("A", "https://example.invalid/square.png", self.root)

    def test_day3_workflow_generates_media_without_drive_asset_remote(self) -> None:
        workflow = (
            Path(__file__).resolve().parents[1] / ".github" / "workflows" / "day-3.yml"
        ).read_text(encoding="utf-8")
        self.assertIn("python -m day3.prepare_assets", workflow)
        self.assertIn("python -m day3.assemble_video", workflow)
        self.assertNotIn("DAY1_ASSET_FOLDER_ID", workflow)
        self.assertNotIn("[day1-assets]", workflow)
        self.assertNotIn("GOOGLE_OAUTH_", workflow)
        self.assertNotIn("rclone", workflow.lower())
        self.assertIn("Verify every Day 3 deliverable", workflow)
        self.assertIn("Preserve YouTube upload receipt", workflow)
        job_environment = workflow.split("steps:", 1)[0]
        self.assertNotIn("YOUTUBE_OAUTH_CLIENT_SECRET:", job_environment)
        self.assertNotIn("YOUTUBE_CHANNEL_ID:", job_environment)
        self.assertEqual(workflow.count("YOUTUBE_OAUTH_CLIENT_SECRET:"), 2)
        self.assertNotIn("drive.google.com", workflow.lower())
        self.assertNotIn("DAY3_NOTEBOOK_ID", workflow)
        self.assertNotIn("DAY3_NOTEBOOK_PATH", workflow)
        self.assertNotIn("download final Day 3 notebook", workflow.lower())

    def test_final_day3_mp4_is_gated_to_horizontal_16_by_9(self) -> None:
        source = (Path(__file__).resolve().parent / "verify_evidence.py").read_text(encoding="utf-8")
        renderer_source = (Path(__file__).resolve().parent / "assemble_video.py").read_text(encoding="utf-8")
        self.assertIn("def assert_video_is_16x9", source)
        self.assertIn("abs((width / height) - (16 / 9))", source)
        self.assertIn("Day 3 final video must be horizontal 16:9", source)
        self.assertIn("Day 3 final video must be 30fps", source)
        self.assertIn('output_root / "MP4" / "COMBINED.mp4"', renderer_source)
        self.assertIn("ffmpeg", renderer_source.lower())
        self.assertIn("day3_video_manifest.json", renderer_source)
        self.assertIn("api.msedgeservices.com/tts/cognitiveservices/websocket/v1", renderer_source)
        self.assertIn('edge_tts.__version__ != "7.2.8"', renderer_source)
        self.assertIn('WSS_HEADERS["Sec-WebSocket-Protocol"] = "synthesize"', renderer_source)

        from day3.assemble_video import assemble_video
        from day3.video_test_utils import write_valid_test_mp4
        with tempfile.TemporaryDirectory() as asset_temp, tempfile.TemporaryDirectory() as output_temp:
            assets = Path(asset_temp)
            for index in range(1, 11):
                Image.effect_noise((640, 360), 24).convert("RGB").save(assets / f"{index}.png")
            write_valid_test_mp4(assets / "opening.mp4", duration=0.8)
            write_valid_test_mp4(assets / "outro.mp4", duration=0.8)
            music = assets / "Background_music.mp3"
            import subprocess
            subprocess.run([
                "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
                "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=1",
                "-c:a", "libmp3lame", "-q:a", "9", str(music),
            ], check=True, capture_output=True, text=True, timeout=60)
            data = {
                "next_gameweek": 13, "captured_at": "2026-11-30T12:00:00+00:00",
                "teams": [{"id": 1, "short_name": "ARS"}, {"id": 2, "short_name": "CHE"}],
                "element_types": [{"id": 3, "singular_name_short": "MID"}],
                "elements": [
                    {"id": 11, "web_name": "Saka", "team": 1, "element_type": 3,
                     "now_cost": 102, "ep_next": "7.2", "form": "6.5",
                     "selected_by_percent": "21.5", "status": "a",
                     "chance_of_playing_next_round": 100, "news": ""},
                    {"id": 22, "web_name": "Palmer", "team": 2, "element_type": 3,
                     "now_cost": 105, "ep_next": "6.4", "form": "5.9",
                     "selected_by_percent": "8.0", "status": "a",
                     "chance_of_playing_next_round": 75, "news": "Late fitness test"},
                ],
                "fixtures": [{"event": 13, "finished": False, "team_h": 1, "team_a": 2,
                              "team_h_difficulty": 2, "team_a_difficulty": 4}],
            }
            with patch("day3.assemble_video._synthesise_narration", side_effect=write_valid_test_mp3):
                output = assemble_video(
                    assets, Path(output_temp), plan="ROLL", data=data,
                    slide_seconds=0.15, intro_seconds=0.25, outro_seconds=0.25,
                )
            self.assertEqual(output.relative_to(Path(output_temp)).as_posix(), "MP4/COMBINED.mp4")
            self.assertGreater(output.stat().st_size, 0)
            from day3.verify_evidence import assert_video_is_16x9
            assert_video_is_16x9(output)
            manifest = json.loads((Path(output_temp) / "DATA" / "day3_video_manifest.json").read_text())
            self.assertEqual(manifest["width"], 1920)
            self.assertEqual(manifest["height"], 1080)
            self.assertEqual(manifest["fps"], 30)
            self.assertGreater(manifest["bytes"], 0)
            self.assertEqual(len(manifest["source_sha256"]), 64)
            import hashlib
            self.assertEqual(
                manifest["voiceover"]["audio_sha256"],
                hashlib.sha256(((Path(output_temp) / "DATA") / "Day3_Voiceover.m4a").read_bytes()).hexdigest(),
            )
            data_dir = Path(output_temp) / "DATA"
            self.assertTrue((data_dir / "Day3_Narration.txt").stat().st_size > 0)
            self.assertTrue((data_dir / "Day3_Voiceover.m4a").stat().st_size > 0)
            self.assertTrue((data_dir / "Day3_Captions.srt").stat().st_size > 0)
            self.assertEqual(manifest["voiceover"]["voice"], "en-GB-RyanNeural")
            self.assertTrue(manifest["voiceover"]["captions_burned_in"])
            self.assertEqual(manifest["voiceover"]["caption_timing_by_scene"], ["estimated"] * 10)
            self.assertFalse(manifest["voiceover"]["paid_voice_generation"])
            self.assertEqual(len(manifest["motion"]["scene_duration_seconds"]), 10)

    def test_every_required_template_name_comes_from_verified_landscape_asset_set(self) -> None:
        self.assertEqual(
            set(prepare_assets.PNG_TEMPLATE_MAP.values()),
            {"A", "B"},
        )
        self.assertEqual(set(prepare_assets.TEMPLATE_URLS), {"A", "B"})
        self.assertEqual(
            set(prepare_assets.PNG_TEMPLATE_MAP),
            {"1.png", "2.png", "3.png", "4.png", "5.png", "8.png", "9.png", "10.png"},
        )


if __name__ == "__main__":
    unittest.main()
