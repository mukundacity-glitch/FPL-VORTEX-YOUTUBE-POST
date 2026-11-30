"""Regression tests for repository-based Day 1 16:9 media generation."""
from __future__ import annotations

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "restore_day1_assets.sh"
WORKFLOW = ROOT / ".github" / "workflows" / "day-1.yml"


class Day1AssetRecoveryTests(unittest.TestCase):
    def test_restore_script_generates_from_repository_and_creative_claw(self):
        script = SCRIPT.read_text(encoding="utf-8")
        self.assertIn("python -m day3.prepare_assets", script)
        self.assertIn("FPL-SHORTS-1", script)
        self.assertIn("Creative Claw", script)
        self.assertIn("16:9", script)
        self.assertIn("opening.mp3", script)
        self.assertIn("outro.mp3", script)
        self.assertIn("Background_music.mp3", script)
        self.assertIn("3840, 2160", script)
        self.assertNotIn("rclone", script)
        self.assertNotIn("DAY1_ASSET_FOLDER_ID", script)

    def test_workflow_no_longer_configures_a_drive_media_folder(self):
        workflow = WORKFLOW.read_text(encoding="utf-8")
        self.assertIn("bash scripts/restore_day1_assets.sh", workflow)
        self.assertNotIn("DAY1_ASSET_FOLDER_ID", workflow)
        self.assertNotIn("[day1-assets]", workflow)

    def test_day3_generator_owns_all_numbered_graphic_assets(self):
        generator = (ROOT / "day3" / "prepare_assets.py").read_text(encoding="utf-8")
        for name in ("1.png", "2.png", "3.png", "4.png", "5.png",
                     "6.png", "7.png", "8.png", "9.png", "10.png"):
            self.assertIn(name, generator)
        self.assertIn("TEMPLATE_URLS", generator)
        self.assertIn('"16:9"', generator)


if __name__ == "__main__":
    unittest.main()
