from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image

from day3 import prepare_assets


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
        self.assertNotIn("DAY1_ASSET_FOLDER_ID", workflow)
        self.assertNotIn("[day1-assets]", workflow)
        self.assertNotIn('rclone copy "day1-assets:', workflow)

    def test_final_day3_mp4_is_gated_to_horizontal_16_by_9(self) -> None:
        source = (Path(__file__).resolve().parent / "verify_evidence.py").read_text(encoding="utf-8")
        self.assertIn("def assert_video_is_16x9", source)
        self.assertIn("abs((width / height) - (16 / 9))", source)
        self.assertIn("Day 3 final video must be horizontal 16:9", source)
        self.assertIn("Day 3 final video must be 30fps", source)
        self.assertGreaterEqual(source.count("assert_video_is_16x9("), 3)

    def test_every_required_template_name_comes_from_approved_three_asset_set(self) -> None:
        self.assertEqual(
            set(prepare_assets.PNG_TEMPLATE_MAP.values()),
            {"A", "B", "C"},
        )
        self.assertEqual(
            set(prepare_assets.PNG_TEMPLATE_MAP),
            {"1.png", "2.png", "3.png", "4.png", "5.png", "8.png", "9.png", "10.png"},
        )


if __name__ == "__main__":
    unittest.main()
