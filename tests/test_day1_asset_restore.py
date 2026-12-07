"""Functional offline regression tests for the Day 1 asset contract.

Network I/O and costly MP4 encoding are isolated in the PNG generation test.
The production restore script still ffprobes every real audio/video output.
"""
from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image

from vortex import day1_prepare_assets as assets


class Day1AssetRecoveryTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def test_generates_all_ten_real_numbered_pngs_and_manifest(self):
        # These are synthetic offline fixtures, never production artwork.
        def download(url, destination, *, minimum_bytes=1024):
            destination.parent.mkdir(parents=True, exist_ok=True)
            if destination.suffix == ".png":
                color = (180, 20, 40) if url == assets.TEMPLATE_URLS["A"] else (20, 80, 170)
                Image.new("RGB", (1280, 720), color).save(destination)
            else:
                destination.write_bytes(b"offline audio fixture")

        def render_ident(image, audio, destination, duration, *, closing):
            destination.write_bytes(b"offline video fixture")
        def render_still(image, destination, duration):
            destination.write_bytes(b"offline video fixture")

        # A stale file must be replaced rather than silently reused.
        Image.new("RGB", (20, 20)).save(self.root / "2.png")
        with (
            patch.object(assets, "_download", side_effect=download),
            patch.dict(assets.AUDIO_SHA256, {name: hashlib.sha256(b"offline audio fixture").hexdigest()
                                           for name in assets.AUDIO_SHA256}),
            patch.object(assets, "_render_ident", side_effect=render_ident) as ident,
            patch.object(assets, "_render_silent_still", side_effect=render_still) as still,
        ):
            manifest = assets.prepare_assets(self.root)

        expected = {f"{i}.png" for i in range(1, 11)}
        self.assertEqual(set(manifest["images"]), expected)
        self.assertEqual({p.name for p in self.root.glob("[0-9]*.png")}, expected)
        for i in range(1, 11):
            name = f"{i}.png"
            with self.subTest(name=name), Image.open(self.root / name) as image:
                self.assertEqual(image.format, "PNG")
                self.assertEqual(image.size, (3840, 2160))
                image.verify()

        for name in ("1.png", "3.png", "4.png", "9.png"):
            self.assertEqual((self.root / name).read_bytes(), (self.root / "template_a.png").read_bytes())
        for name in ("2.png", "5.png", "6.png", "7.png", "8.png", "10.png"):
            self.assertEqual((self.root / name).read_bytes(), (self.root / "template_b.png").read_bytes())
        self.assertEqual(manifest["asset_contract_version"], 1)
        self.assertEqual(manifest["fps"], 30)
        self.assertEqual(manifest["aspect_ratio"], "16:9")
        self.assertTrue(manifest["all_required_assets_present"])
        self.assertEqual(json.loads((self.root / "day1_asset_manifest.json").read_text()), manifest)
        self.assertEqual([call.args[3] for call in ident.call_args_list], [8.0, 8.0])
        self.assertEqual([call.args[2] for call in still.call_args_list], [3.0, 4.0])
        for name in ("opening.mp3", "outro.mp3", "Background_music.mp3",
                     "opening.mp4", "outro.mp4", "popup.mp4", "trans.mp4"):
            self.assertGreater((self.root / name).stat().st_size, 0)

    def test_portrait_artwork_fails_closed(self):
        def download(url, destination, *, minimum_bytes=1024):
            destination.parent.mkdir(parents=True, exist_ok=True)
            Image.new("RGB", (1280, 1280)).save(destination)
        with patch.object(assets, "_download", side_effect=download):
            with self.assertRaisesRegex(RuntimeError, "usable 16:9 PNG"):
                assets._download_template("A", "https://example.invalid/portrait.png", self.root)
        self.assertFalse((self.root / "template_a.png").exists())

    def test_corrupt_artwork_fails_closed(self):
        def download(url, destination, *, minimum_bytes=1024):
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(b"not an image")
        with patch.object(assets, "_download", side_effect=download):
            with self.assertRaises(OSError):
                assets._download_template("A", "https://example.invalid/corrupt.png", self.root)
        self.assertFalse((self.root / "template_a.png").exists())

    def test_workflow_uses_day1_recovery_without_drive_media_folder(self):
        root = Path(__file__).resolve().parents[1]
        script = (root / "scripts/restore_day1_assets.sh").read_text()
        workflow = (root / ".github/workflows/day-1.yml").read_text()
        self.assertIn("python -m vortex.day1_prepare_assets", script)
        self.assertIn("bash scripts/restore_day1_assets.sh", workflow)
        self.assertNotIn("python -m day3.prepare_assets", script)
        self.assertNotIn("DAY1_ASSET_FOLDER_ID", script + workflow)
        self.assertNotIn("[day1-assets]", workflow)


if __name__ == "__main__":
    unittest.main()
