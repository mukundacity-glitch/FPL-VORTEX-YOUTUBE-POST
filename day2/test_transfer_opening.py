"""Day 2 visual/content regressions; never contact live YouTube."""
from pathlib import Path
from types import SimpleNamespace
import shutil
import subprocess
import tempfile
import unittest

from day2.opening import first_frame_visible, verify_start, OPENING_SECONDS
from day2.transfer_board import build, narrate, render_board


class TransferBoardTests(unittest.TestCase):
    def test_distinct_model_decisions_and_same_edition(self):
        rows = []
        players = {}
        directory = {}
        for i in range(1, 10):
            available = i <= 6
            owned = i > 3
            minutes = 80 if available else 0
            pts = 5.0 if available else 0.0
            rows.append(dict(id=i, status="a" if available else "i",
                             selected_by_percent="20" if owned else "2"))
            players[i] = SimpleNamespace(next_minutes=minutes, next_fixture_count=1,
                total=lambda weeks, p=pts: p*weeks)
            directory[i] = dict(id=i, name=f"P{i}", full_name=f"Player {i}",
                price=5, xpts=pts, fixtures=[("Opponent","home")], club="ABC", pos="MID")
        edition = SimpleNamespace(weeks=(16,17,18), players=players)
        board = build({"elements":rows}, {"directory":directory}, edition, 16)
        self.assertEqual([p["id"] for p in board["actions"]["BUY"]], [1,2,3])
        self.assertEqual([p["id"] for p in board["actions"]["HOLD"]], [4,5,6])
        self.assertEqual([p["id"] for p in board["actions"]["SELL"]], [7,8,9])
        text, anchors = narrate(board)
        self.assertEqual(len(anchors), 9)
        self.assertIn("Sell watch: Player 7", text)
        html = render_board(board, [2+4*i for i in range(9)], 40, lambda _: {}, "", "", "")
        self.assertIn("<title>Buy / Sell / Hold</title>", html)
        self.assertNotIn("PROTECT RANK", html)
        self.assertNotIn("EXPOSURE TRAP", html)
        self.assertEqual(html.count('class="row"'), 9)
        self.assertEqual(html.count('class="feature"'), 9)
        with self.assertRaises(ValueError):
            build({"elements":rows}, {"directory":directory}, edition, 17)


@unittest.skipUnless(shutil.which("ffmpeg"), "FFmpeg unavailable")
class OpeningTests(unittest.TestCase):
    def test_blank_ident_is_replaced_and_opening_is_subsecond(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            for color in ("black","navy"):
                subprocess.run(["ffmpeg","-v","error","-f","lavfi","-i",
                                f"color=c={color}:s=320x180:r=30","-t","1",
                                "-c:v","libx264","-pix_fmt","yuv420p",str(root / (color+".mp4"))],
                               check=True, capture_output=True)
            black, navy = root/"black.mp4", root/"navy.mp4"
            self.assertFalse(first_frame_visible(black))
            self.assertTrue(first_frame_visible(navy))
            self.assertEqual(verify_start(navy, black), navy)
            self.assertLess(OPENING_SECONDS, 1)
            with self.assertRaisesRegex(RuntimeError, "black frame"):
                verify_start(black, navy)
