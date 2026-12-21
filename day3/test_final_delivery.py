import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from day3.run_notebook import _patch_control_cell
from day3.stage_final import stage


class FinalDelivery(unittest.TestCase):
    def test_manager_changes_only_on_valid_input(self):
        source = "".join(json.loads(Path("day3/sources/day3.ipynb").read_bytes())["cells"][1]["source"])
        with patch.dict(os.environ, DAY3_PLAN="ROLL", FPL_ENTRY_ID="12345"):
            control = _patch_control_cell(source)
            self.assertIn("FPL_ID = 12345\n", control)
            self.assertIn('RENDER_MODE = "FINAL"', control)
            self.assertIn('OUTPUT_MODE = "FULL_VIDEO"', control)
        with patch.dict(os.environ, DAY3_PLAN="ROLL", FPL_ENTRY_ID="1 + 1"):
            with self.assertRaises(ValueError):
                _patch_control_cell(source)

    def test_staged_video_matches_upload_source(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "MP4").mkdir()
            with self.assertRaises(RuntimeError):
                stage(root)
            video = root / "MP4" / "GW15_COMBINED.mp4"
            video.write_bytes(b"fixture")
            with patch("day3.publish_private._probe_video", return_value=dict(width=3840,height=2160,duration=60)), patch("subprocess.run") as verify:
                stage(root)
                self.assertTrue(video.samefile(root / "final.mp4"))
                self.assertIn("0:a:0", verify.call_args.args[0])
