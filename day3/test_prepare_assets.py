from __future__ import annotations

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

            def fake_download(url, digest, target):
                if target.suffix == ".png":
                    Image.new("RGB", (1600, 900), (220, 190, 150)).save(target)
                else:
                    target.write_bytes(b"test audio")

            def fake_render(image, target, duration, audio=None):
                self.assertTrue(image.is_file())
                if audio is not None:
                    self.assertTrue(audio.is_file())
                target.write_bytes(b"test video")

            with patch.object(prepare_assets, "_download", side_effect=fake_download), \
                 patch.object(prepare_assets, "_render", side_effect=fake_render) as render:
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


if __name__ == "__main__":
    unittest.main()
