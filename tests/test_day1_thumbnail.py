import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from PIL import Image
import numpy as np
from vortex import day1_thumbnail as thumb


class ThumbnailTests(unittest.TestCase):
    def setUp(self):
        self.package = {"metadata": {"preview_gw": 15, "title": "Time to Sell Rogers? | FPL GW15 Early Thoughts"}}
        self.hook = {"gameweek": 15, "action": "sell", "name": "Rogers", "player_id": 100}
        self.board = {"nextGameweek": 15, "starters": [{"id": 200, "name": "Wirtz", "captain": True}]}

    def test_match_exact_content_and_gameweek(self):
        gw, question, players = thumb.select_content(self.package, self.hook, self.board)
        self.assertEqual((gw, question), (15, "SELL ROGERS?"))
        self.assertEqual([p["id"] for p in players], [100, 200])
        self.hook["gameweek"] = 14
        with self.assertRaises(ValueError):
            thumb.select_content(self.package, self.hook, self.board)

    def test_no_fake_hook_and_duplicate_captain(self):
        self.board["starters"][0].update(id=100, name="Rogers")
        self.assertEqual(len(thumb.select_content(self.package, self.hook, self.board)[2]), 1)
        self.package["metadata"]["title"] = "Time to Rethink Your Team? | FPL GW15 Early Thoughts"
        self.assertEqual(thumb.select_content(self.package, self.hook, self.board)[1], "TIME TO RETHINK?")

    def test_official_identity_mismatch_blocks_portrait(self):
        with self.assertRaises(ValueError):
            thumb.official_portrait({"id": 100, "name": "Rogers"}, {"elements": [{"id": 100, "web_name": "Other"}]})

    def test_neural_art_preserves_alpha_and_validates_shape(self):
        class Session:
            def get_inputs(self):
                return [type("Input", (), {"name": "input"})()]
            def run(self, _, inputs):
                return [255 - inputs["input"]]
        src = Image.new("RGBA", (256, 256), (200, 100, 50, 0))
        src.paste((200, 100, 50, 255), (32, 32, 224, 224))
        art = thumb.neural_art(src, Session())
        self.assertEqual(art.size, (512, 512))
        self.assertEqual(art.getpixel((0, 0))[3], 0)
        self.assertEqual(art.getpixel((256, 256))[3], 255)

    def test_full_canvas_and_jpeg_limit(self):
        gw, question, players = thumb.select_content(self.package, self.hook, self.board)
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            logo = root / "logo.png"
            Image.new("RGBA", (300, 150), "#e7b657").save(logo)
            image = thumb.compose(gw, question, players, [Image.new("RGBA", (512,512), "#a58a75")]*2, logo)
            path = root / "thumbnail.jpg"
            digest = thumb.save_thumbnail(image, path)
            self.assertEqual(digest, hashlib.sha256(path.read_bytes()).hexdigest())
            self.assertLessEqual(path.stat().st_size, thumb.MAX_BYTES)
            with Image.open(path) as saved:
                self.assertEqual(saved.size, (1920, 1080))


if __name__ == "__main__":
    unittest.main()
