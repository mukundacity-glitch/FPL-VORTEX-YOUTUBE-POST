from __future__ import annotations

import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class OriginalLongFormWorkflowTests(unittest.TestCase):
    def test_day3_never_falls_back_to_four_minute_ten_slide_brief(self):
        workflow = (ROOT / ".github/workflows/day-3.yml").read_text(encoding="utf-8")
        self.assertIn("Run final Day 3 notebook", workflow)
        self.assertIn('python day3/run_notebook.py "$DAY3_NOTEBOOK_PATH"', workflow)
        self.assertNotIn("python -m day3.assemble_video", workflow)

    def test_30_minute_true_4k_gate_before_upload(self):
        workflow = (ROOT / ".github/workflows/day-3.yml").read_text(encoding="utf-8")
        self.assertIn("if duration < 1800:", workflow)
        self.assertIn("dimensions != (3840, 2160)", workflow)
        self.assertIn("steps.verify_evidence.outcome == 'success'", workflow)
        self.assertIn("!inputs.render_only && github.ref == 'refs/heads/main'", workflow)

    def test_original_scene_pacing_not_silence_trimmed(self):
        runner = (ROOT / "day3/run_notebook.py").read_text(encoding="utf-8")
        self.assertIn("Preserve the original long-form scene durations", runner)
        self.assertNotIn("source = patch_narration_pacing_source(source)", runner)

    def test_presentation_is_not_replacement_script(self):
        presentation = (ROOT / "day3/premium_presentation.py").read_text(encoding="utf-8")
        self.assertIn("PREMIUM_CSS_LINK", presentation)
        self.assertIn("patch_intro_narration_anchor", presentation)
        self.assertNotIn("build_slide_copy", presentation)
        self.assertNotIn("generate_fake", presentation)


if __name__ == "__main__":
    unittest.main()
