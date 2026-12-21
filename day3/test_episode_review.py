"""Exercise the actual notebook review guard and Day 3 presentation patches."""

import ast
import json
from pathlib import Path
import unittest

from day3.evidence_pipeline import patch_evidence_pipeline
from day3.preview_editorial import history_label
from day3.run_notebook import (
    _patch_decision_intro_design,
    _patch_decision_intro_header,
    _patch_decision_intro_script,
    _patch_intro_motion,
)


def notebook_cell(index):
    path = Path(__file__).with_name("sources") / "day3.ipynb"
    return "".join(json.loads(path.read_text(encoding="utf-8"))["cells"][index]["source"])


class EpisodeReviewTests(unittest.TestCase):
    def review_guard(self, data, upcoming=17):
        source = patch_evidence_pipeline(5, notebook_cell(5))
        start = source.index('AUTO_REVIEW_GW = data.get("review_gw")')
        stop = source.index('print("✅ OFFICIAL FPL DATA LOADED")', start)
        context = {"data": data, "NEXT_GW": upcoming}
        exec(source[start:stop], context)
        return context["EXPECTED_REVIEW_GW"]

    def test_provisional_review_does_not_become_training_history(self):
        data = {"review_gw": 16, "review_ready_gws": list(range(1, 16)),
                "review_status": "LIVE/PARTIAL"}
        self.assertEqual(self.review_guard(data), 16)
        self.assertEqual(data["review_ready_gws"], list(range(1, 16)))

    def test_settled_review_and_season_start(self):
        self.assertEqual(self.review_guard({"review_gw": 16, "review_ready_gws": list(range(1, 17))}), 16)
        self.assertIsNone(self.review_guard({"review_gw": None, "review_ready_gws": []}, upcoming=1))

    def test_rejects_review_for_an_older_round(self):
        with self.assertRaisesRegex(RuntimeError, "requires REVIEW_GW=16, got 15"):
            self.review_guard({"review_gw": 15, "review_ready_gws": list(range(1, 16))})

    def test_history_labels_do_not_claim_unavailable_rounds(self):
        self.assertEqual(history_label({"history_gameweeks": list(range(1, 17))}), "GW1–16 actuals")
        self.assertEqual(history_label({"history_gameweeks": [1, 3]}), "2 settled rounds through GW3")
        self.assertEqual(history_label({"history_gameweeks": []}), "No settled gameweeks")

    def test_opening_patches_keep_required_motion_anchors(self):
        narration = _patch_decision_intro_script(notebook_cell(32))
        design = _patch_decision_intro_design(notebook_cell(22))
        header = _patch_decision_intro_header(notebook_cell(10))
        motion = _patch_intro_motion(notebook_cell(33))
        for source in (narration, design, header, motion):
            compile(source, "day3-intro", "exec", flags=ast.PyCF_ALLOW_TOP_LEVEL_AWAIT)
        self.assertIn('_day3_preview_intro(DAY3_EVIDENCE, _d3_intro_agenda_sentence()', narration)
        self.assertIn('history_sample=escape(_day3_history_label(DAY3_EVIDENCE))', design)
        self.assertIn("old?.hasAttribute('data-decision-heading')", header)
        self.assertIn('"sel":".historySample"', motion)
        for phrase in ("Welcome back", "We have already covered", "Now it is decision time"):
            self.assertIn(f'_sync("{phrase}"', motion)
