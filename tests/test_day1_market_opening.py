import ast
from pathlib import Path
import re
import unittest

from vortex.day1_final_scenes import SCENE_KEYS, scene_timeline
from vortex.day1_notebook_runtime import patch_market_opening
from vortex.youtube_studio_package import _vx23_chapters

ROOT = Path(__file__).resolve().parents[1]


class MarketOpeningTest(unittest.TestCase):
    def test_frozen_notebook_still_compiles_in_33_cells(self):
        src = (ROOT / "1_final_day1.py").read_text()
        updated = patch_market_opening(src)
        cells = [line for line in re.split(
            r"(?m)(?=^# ={20,}\n# [^\n]*\bCELL\s+\d+[A-Za-z]?\b[^\n]*\n)", updated) if line.strip()]
        self.assertEqual(len(cells), 33)
        self.assertIn('SLIDE_01_INTRO = False', updated)
        self.assertIn('"opening_policy": "market_outlook"', updated)
        for index, cell in enumerate(cells):
            compile(cell, f"day1-cell-{index}", "exec", flags=ast.PyCF_ALLOW_TOP_LEVEL_AWAIT)
        tree = ast.parse(updated)
        for name in ("_preview_specs", "ALL_ORDER"):
            matching = [x for x in tree.body if isinstance(x, ast.Assign)
                        and isinstance(x.targets[0], ast.Name) and x.targets[0].id == name]
            self.assertEqual(len(matching), 1)
            ids = [elt.elts[0].value for elt in matching[0].value.elts]
            self.assertEqual(ids[:3], list(SCENE_KEYS[:3]))
            self.assertNotIn("00_intro", ids)

    def test_first_chapter_at_zero_and_no_brief(self):
        self.assertEqual(SCENE_KEYS, ("02_fdr", "gw_review", "03_projected_goals", "04_value_board"))
        qa = dict(scene_keys=list(SCENE_KEYS),
                  sections=[dict(key=key, duration=15, start_seconds=i*15) for i,key in enumerate(SCENE_KEYS)])
        timeline = scene_timeline(qa,60)
        self.assertEqual(_vx23_chapters(timeline,14),["0:00 Market Outlook",
                         "0:15 GW14 Review — The Real Story","0:30 The Numbers Behind the Points","0:45 The Value Board"])

    def test_rejects_old_brief_even_if_duration_matches(self):
        qa = dict(scene_keys=["00_intro", *SCENE_KEYS[1:]],
                  sections=[dict(key=key,duration=15) for key in SCENE_KEYS])
        with self.assertRaisesRegex(RuntimeError,"all four"):
            scene_timeline(qa,60)

    def test_changed_notebook_fails_closed(self):
        with self.assertRaisesRegex(RuntimeError,"marker changed"):
            patch_market_opening("SLIDE_01_INTRO = False")
