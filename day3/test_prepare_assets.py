from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image

from day3 import prepare_assets


class PrepareDay3AssetsTests(unittest.TestCase):
    def test_prepares_all_original_media_slots_and_dark_backgrounds(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)

            def fake_render(image, target, duration, audio=None):
                self.assertTrue(image.is_file())
                if audio is not None:
                    self.assertTrue(audio.is_file())
                target.write_bytes(b"test video")

            with patch.object(prepare_assets, "_render", side_effect=fake_render) as render:
                prepare_assets.prepare_assets(root)

            expected = {f"{i}.png" for i in range(1, 11)} | set(prepare_assets.AUDIO) | {
                "opening.mp4", "outro.mp4", "popup.mp4", "trans.mp4",
            }
            self.assertTrue(expected.issubset({p.name for p in root.iterdir()}))
            for i in range(1, 11):
                with Image.open(root / f"{i}.png") as image:
                    self.assertEqual(image.size, (3840, 2160))
                    self.assertLess(max(image.getpixel((0, 0))), 190)
            self.assertEqual(render.call_count, 4)
            self.assertEqual(render.call_args_list[0].args[2], 2)
            manifest = json.loads((root / "day3_asset_manifest.json").read_text())
            self.assertEqual(set(manifest["files"]), expected)
            self.assertEqual(manifest["video_fps"], prepare_assets.FPS)
            self.assertEqual(len(manifest["background_tints"]), 10)


    def test_all_assets_match_approved_source_and_tampering_fails(self):
        for name, expected in {"master.png": prepare_assets.ARTWORK, **prepare_assets.AUDIO}.items():
            self.assertEqual(hashlib.sha256((prepare_assets.SOURCE / name).read_bytes()).hexdigest(), expected)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            original = root / "changed"
            original.write_bytes(b"different file")
            with self.assertRaisesRegex(RuntimeError, "Unexpected contents"):
                prepare_assets._copy_verified(original, prepare_assets.ARTWORK, root / "aborted.png")


    def test_bundle_fonts_are_valid_and_any_path_escape_is_rejected(self):
        from PIL import ImageFont
        self.assertEqual(len(prepare_assets.FONT_DIGESTS), 6)
        for name in prepare_assets.FONT_DIGESTS:
            self.assertTrue(ImageFont.truetype(prepare_assets.approved_font(name), 24).getname()[0])
        with self.assertRaisesRegex(ValueError, "Unapproved"):
            prepare_assets.approved_font("../master.png")


if __name__ == "__main__":
    unittest.main()
