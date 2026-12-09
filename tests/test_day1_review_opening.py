import unittest
from pathlib import Path

from vortex.day1_notebook_runtime import patch_market_opening
from vortex.day1_review_opening import review_handoff


class ReviewHandoffTest(unittest.TestCase):
    def test_review_gameweek_and_verified_points(self):
        self.assertEqual(
            review_handoff(14, 67),
            "Right, how did my Gameweek 14 actually go? I finished on 67 points. Let's see where they came from.",
        )
        self.assertIn("1 point.", review_handoff(7, 1))
        self.assertIn("0 points.", review_handoff(9, 0))

    def test_live_and_missing_scores_are_not_presented_as_final(self):
        self.assertIn("42 points so far", review_handoff(15, 42, partial=True))
        self.assertNotIn("finished", review_handoff(15, 42, partial=True))
        self.assertIn("score isn't available", review_handoff(14, None))
        self.assertIn("aren't confirmed yet", review_handoff(14, None, partial=True))
        with self.assertRaises(ValueError):
            review_handoff(39, 30)
        with self.assertRaises(ValueError):
            review_handoff(14, True)

    def test_hosted_handoff_runs_after_provisional_editorial_and_before_tts(self):
        raw = (Path(__file__).resolve().parents[1] / "1_final_day1.py").read_text()
        src = patch_market_opening(raw)
        handoff_at = src.index('["text"] = review_handoff(')
        self.assertGreater(handoff_at, src.index('_day1_observed.provisional_headline('))
        self.assertLess(handoff_at, src.index('_segment["text"] = vx_review_clean_text('))
        self.assertIn('int(REVIEW_GW), int(gw_points) if _review_points_available else None', src)
        self.assertIn('f"Now, my Gameweek {REVIEW_GW} review."', src)
