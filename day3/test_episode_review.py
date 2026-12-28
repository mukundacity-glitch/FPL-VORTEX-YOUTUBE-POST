"""Regression checks for provisional and settled episode reviews."""

import json
from pathlib import Path
import unittest
from day3.evidence_pipeline import patch_evidence_pipeline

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
