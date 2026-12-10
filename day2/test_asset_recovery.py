"""Exercise Day 2 logo recovery from the pinned 16:9 FPL-SHORTS-1 template."""
from __future__ import annotations

import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github/workflows/day-2.yml"


def recovery_command():
    workflow = WORKFLOW.read_text(encoding="utf-8")
    command = "bash day2/restore_logo.sh"
    if command not in workflow:
        raise AssertionError("Day 2 logo recovery command missing")
    return command


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "requires ffmpeg")
class Day2LogoRecoveryTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.assets = Path(temp.name) / "day2-assets"
        self.assets.mkdir()
        self.logo = self.assets / "logo1.png"
        self.env = dict(os.environ, DAY2_ASSET_DIR=str(self.assets))

    def recover(self):
        return subprocess.run(["bash", "-euo", "pipefail", "-c", recovery_command()],
                              cwd=ROOT, env=self.env, text=True, capture_output=True)

    def template(self, width=3840, height=2160):
        source = self.assets / "1.png"
        subprocess.run([
            "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
            "-f", "lavfi", "-i", f"color=c=green:s={width}x{height}",
            "-frames:v", "1", "-update", "1", str(source),
        ], check=True)
        return source

    def test_approved_master_creates_the_exact_logo_path_used_by_notebook(self):
        source = self.template()
        original = source.read_bytes()
        result = self.recover()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(self.logo.is_file())
        self.assertEqual(source.read_bytes(), original)
        codec = subprocess.check_output([
            "ffprobe", "-v", "error", "-select_streams", "v:0",
            "-show_entries", "stream=codec_name", "-of", "csv=p=0", str(self.logo),
        ], text=True).strip()
        self.assertEqual(codec, "png")
        self.assertEqual({p.name for p in self.assets.iterdir()}, {"1.png", "logo1.png"})

    def test_valid_existing_logo_is_preserved_without_master_art(self):
        subprocess.run([
            "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
            "-f", "lavfi", "-i", "color=c=blue:s=128x128",
            "-frames:v", "1", "-update", "1", str(self.logo),
        ], check=True)
        original = self.logo.read_bytes()
        result = self.recover()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.logo.read_bytes(), original)

    def test_corrupt_logo_is_replaced_from_approved_master_art(self):
        self.template()
        self.logo.write_bytes(b"invalid png")
        result = self.recover()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(self.logo.read_bytes().startswith(b"\x89PNG"))

    def test_missing_master_stops_before_creating_logo(self):
        result = self.recover()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("master artwork is missing", result.stderr)
        self.assertFalse(self.logo.exists())

    def test_failed_recovery_preserves_old_file_and_cleans_temporary_files(self):
        self.logo.write_bytes(b"invalid png")
        result = self.recover()
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.logo.read_bytes(), b"invalid png")
        self.assertEqual({p.name for p in self.assets.iterdir()}, {"logo1.png"})

    def test_recovery_cannot_overwrite_day1_logo_from_inherited_environment(self):
        self.template()
        day1_logo = self.assets.parent / "day1-logo.png"
        day1_logo.write_bytes(b"protected Day 1 logo")
        self.env["DAY1_LOGO_FILE"] = str(day1_logo)
        result = self.recover()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(day1_logo.read_bytes(), b"protected Day 1 logo")
        self.assertTrue(self.logo.is_file())

    def test_non_16_by_9_master_is_rejected(self):
        self.template(width=1280, height=1280)
        result = self.recover()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("must be 3840x2160", result.stderr)
        self.assertFalse(self.logo.exists())


class Day2WorkflowTests(unittest.TestCase):
    def test_media_are_generated_and_the_approved_logo_is_reused(self):
        from day2.visuals import BRAND_LOGO

        source = WORKFLOW.read_text(encoding="utf-8")
        production = source.split("  asset-recovery:\n", 1)[0]
        self.assertNotIn("day2-shared-assets", source)
        self.assertNotIn("day3.prepare_assets", source)
        self.assertIn('DAY1_ASSET_DIR="$DAY2_ASSET_DIR" bash scripts/restore_day1_assets.sh',
                      (ROOT / "day2/restore_assets.sh").read_text())
        self.assertLess(production.index("bash day2/restore_assets.sh"), production.index("Execute fresh Day 2 notebook"))
        self.assertNotIn("bash day2/restore_logo.sh", production)
        self.assertEqual(BRAND_LOGO, ROOT / "tools/day1-broadcast/public/brand/fpl-vortex.png")
        self.assertTrue(BRAND_LOGO.is_file())


if __name__ == "__main__":
    unittest.main()
