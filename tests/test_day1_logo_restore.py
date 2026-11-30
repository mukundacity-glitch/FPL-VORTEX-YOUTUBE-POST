"""Day 1 brand recovery extracts the approved logo from FPL-SHORTS-1 artwork."""
from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "restore_day1_logo.sh"
WORKFLOW = ROOT / ".github" / "workflows" / "day-1.yml"


@unittest.skipUnless(shutil.which("ffprobe") and shutil.which("ffmpeg"), "requires ffmpeg")
class Day1LogoRecoveryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.assets = self.root / "assets"
        self.assets.mkdir()
        self.logo = self.root / "elements" / "logo.png"
        self.env = dict(os.environ, DAY1_ASSET_DIR=str(self.assets), DAY1_LOGO_FILE=str(self.logo))

    def command(self):
        return subprocess.run(["bash", str(SCRIPT)], env=self.env, capture_output=True, text=True, check=False)

    def make_template(self, width=3840, height=2160):
        source = self.assets / "1.png"
        subprocess.run([
            "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
            "-f", "lavfi", "-i", f"color=c=green:s={width}x{height}",
            "-frames:v", "1", "-update", "1", str(source),
        ], check=True)
        return source

    def test_approved_16_by_9_master_provides_original_logo_crop(self):
        source = self.make_template()
        original = source.read_bytes()
        outcome = self.command()
        self.assertEqual(outcome.returncode, 0, outcome.stderr)
        self.assertTrue(self.logo.is_file())
        self.assertEqual(source.read_bytes(), original)
        dimensions = subprocess.check_output([
            "ffprobe", "-v", "error", "-select_streams", "v:0",
            "-show_entries", "stream=width,height", "-of", "csv=s=x:p=0", str(self.logo),
        ], text=True).strip()
        width, height = (int(value) for value in dimensions.split("x"))
        self.assertGreater(width, 800)
        self.assertGreater(height, 200)

    def test_existing_logo_is_replaced_from_approved_master(self):
        self.make_template()
        self.logo.parent.mkdir(parents=True)
        subprocess.run([
            "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
            "-f", "lavfi", "-i", "color=c=blue:s=128x128",
            "-frames:v", "1", "-update", "1", str(self.logo),
        ], check=True)
        original = self.logo.read_bytes()
        outcome = self.command()
        self.assertEqual(outcome.returncode, 0, outcome.stderr)
        self.assertNotEqual(self.logo.read_bytes(), original)
        dimensions = subprocess.check_output([
            "ffprobe", "-v", "error", "-select_streams", "v:0",
            "-show_entries", "stream=width,height", "-of", "csv=s=x:p=0", str(self.logo),
        ], text=True).strip()
        width, height = (int(value) for value in dimensions.split("x"))
        self.assertGreater(width, 800)
        self.assertGreater(height, 200)

    def test_missing_master_stops_without_creating_logo(self):
        outcome = self.command()
        self.assertNotEqual(outcome.returncode, 0)
        self.assertIn("master artwork is missing", outcome.stderr)
        self.assertFalse(self.logo.exists())

    def test_non_16_by_9_master_is_rejected(self):
        self.make_template(1280, 1280)
        outcome = self.command()
        self.assertNotEqual(outcome.returncode, 0)
        self.assertIn("must be 3840x2160", outcome.stderr)
        self.assertFalse(self.logo.exists())

    def test_workflow_uses_source_based_logo_recovery_without_deleted_drive_id(self):
        workflow = WORKFLOW.read_text(encoding="utf-8")
        self.assertIn("bash scripts/restore_day1_logo.sh", workflow)
        self.assertIn("test_day1_logo_restore.py", workflow)
        self.assertNotIn("1Lxt7hDn5VAVj3njo9n6H2ymXY_gd2vP8", workflow)


if __name__ == "__main__":
    unittest.main()
