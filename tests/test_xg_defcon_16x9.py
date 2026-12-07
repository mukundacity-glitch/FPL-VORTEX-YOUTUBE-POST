"""Static regression checks for the horizontal FPL VORTEX XG/DEFCON renderer."""
from __future__ import annotations

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class XGDefcon16x9ContractTests(unittest.TestCase):
    def read(self, name: str) -> str:
        return (ROOT / name).read_text(encoding="utf-8")

    def test_renderer_is_landscape_1080p_30fps_only(self):
        renderer = self.read("xg_defcon_shorts.py")
        workflow = self.read(".github/workflows/xg-defcon.yml")
        publisher = self.read("xg_defcon_pipeline.py")

        for value in ('WIDTH = 1920', 'HEIGHT = 1080', 'FPS = 30'):
            self.assertIn(value, renderer)
        self.assertIn('"orientation": "16:9"', renderer)
        self.assertIn('"width": WIDTH', renderer)
        self.assertIn('"height": HEIGHT', renderer)
        self.assertIn('"fps": FPS', renderer)
        self.assertIn('manifest.get("orientation") != "16:9"', publisher)
        self.assertIn('manifest.get("width") != 1920', publisher)
        self.assertIn('manifest.get("height") != 1080', publisher)
        self.assertIn('manifest.get("fps") != 30', publisher)

        for source in (renderer, workflow, publisher):
            self.assertNotIn("9:16", source)
            self.assertNotIn("1080x1920", source)
        self.assertNotIn("shorts_manifest.json", publisher)
        self.assertIn('Path(__file__).with_name("xg_defcon_shorts.py")', publisher)
        self.assertIn("run_command([sys.executable, str(renderer)])", publisher)
        self.assertNotIn('"background.mp3"', publisher)
        self.assertNotIn('"fps=24"', publisher)

    def test_all_brand_templates_and_logo_come_from_approved_repo(self):
        pipeline = self.read("xg_defcon_pipeline.py")
        repo_url = "https://raw.githubusercontent.com/mukundacity-glitch/FPL-SHORTS-1/main/"
        self.assertEqual(pipeline.count(repo_url), 3)
        self.assertIn('logo = image.crop((15, 10, 460, 140))', pipeline)
        self.assertIn('logo_destination = source / "brand-logo.png"', pipeline)
        self.assertNotIn("LOGO_ID", pipeline)
        self.assertNotIn("brand-logo.png", pipeline.split("def prepare()", 1)[1].split("def read_report_metadata", 1)[0])

    def test_creative_claw_audio_and_british_voiceover_are_required(self):
        pipeline = self.read("xg_defcon_pipeline.py")
        renderer = self.read("xg_defcon_shorts.py")
        workflow = self.read(".github/workflows/xg-defcon.yml")

        self.assertIn("opening.mp3", pipeline)
        self.assertIn("outro.mp3", pipeline)
        self.assertIn("Background_music.mp3", pipeline)
        self.assertIn("VOICE = \"en-GB-RyanNeural\"", renderer)
        self.assertIn('VOICE_RATE = "+6%"', renderer)
        self.assertIn('VOICE_PITCH = "-2Hz"', renderer)
        self.assertIn("edge-tts==7.2.8", workflow)
        self.assertIn("captions.vtt", renderer)
        self.assertIn("narration_scripts", renderer)
        self.assertIn("video_manifest.json", renderer)

    def test_day1_and_day2_reject_vertical_programs(self):
        day1 = self.read("vortex/day1_media.py")
        day2 = self.read("day2/media.py")
        self.assertIn("(16 / 9)", day1)
        self.assertIn("(16 / 9)", day2)
        self.assertIn("Day 1 program must be 16:9", day1)
        self.assertIn("Day 2 program must be 16:9", day2)


if __name__ == "__main__":
    unittest.main()
