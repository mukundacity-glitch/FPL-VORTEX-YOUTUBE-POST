"""Validate the real staged master output and compile the original Day 2 notebook.

Run with --live on the isolated Actions runner after capture. No video rendering,
external publishing or forecast recalculation is performed by these tests.
"""
import argparse
import math
import os
from pathlib import Path
import tempfile
import unittest

from day2.master_notebook import cut, once
from day2.master_forecasts import display_fixtures


class MasterCutoverTests(unittest.TestCase):
    def test_unique_anchor(self):
        self.assertEqual(once("ABC", "B", "x"), "AxC")
        with self.assertRaises(ValueError):
            once("ABBC", "B", "x")

    def test_narrow_block(self):
        self.assertEqual(cut("before start OLD end after", "start", "end", "new"),
                         "before new\nend after")
        with self.assertRaises(ValueError):
            cut("before OLD end after", "start", "end", "new")

    def test_master_fdr_display_preserves_precision_and_observations(self):
        original = [{"id": 8, "team_h_difficulty": 2, "team_a_difficulty": 4},
                    {"id": 9, "team_h_difficulty": 1}]
        prediction = {"teams": {8: {
            "overall_fdr_home": 3.56, "overall_fdr_away": 2.49,
            "attack_fdr_home": 3.4, "attack_fdr_away": 2.2,
            "defence_fdr_home": 3.72, "defence_fdr_away": 2.78,
        }}}
        result = display_fixtures(original, prediction)
        self.assertEqual(result[0]["team_h_difficulty"], 4)
        self.assertEqual(result[0]["team_a_difficulty"], 2)
        self.assertEqual(result[0]["master_overall_fdr_h"], 3.56)
        self.assertEqual(result[0]["master_attack_fdr_a"], 2.2)
        self.assertEqual(result[1], original[1])
        self.assertEqual(original[0]["team_h_difficulty"], 2)


def live():
    from . import shared
    from .run_notebook import prepare_notebook
    root = Path(os.environ["DAY2_SHARED_ROOT"])
    master = shared.master_input()
    pool = master["players"]
    assert pool, "No current forecast players"
    assert master["metadata"]["through_gameweek"] == 38
    for pid, row in pool.items():
        assert row["player_id"] == pid
        assert row["current_gw_xpts"] == row["analytical_xpts"]
        assert row["current_gw_expected_minutes"] == row["expected_minutes"]
        assert 0 <= row["expected_minutes"] <= 90
        assert all(math.isfinite(row[k]) for k in ("next_3_xpts", "next_5_xpts"))
    with tempfile.TemporaryDirectory() as out:
        prepared = prepare_notebook(root / shared.NOTEBOOK_PATH, "DRAFT", root, Path(out))
        assert len([c for c in prepared["cells"] if c["cell_type"] == "code"]) == 21
        source = "".join(prepared["cells"][4]["source"])
        for forbidden in ("FPL_EP_NEXT", "DAY2_LIVE_USAGE_MODEL", "LIVE_USAGE_FALLBACK",
                          "LIVE FIVE-GW FIXTURE-ADJUSTED XPTS", "phase11_player_decision_pool.json"):
            assert forbidden not in source, forbidden
        assert '_m["analytical_xpts"]' in source
        assert '_m["expected_minutes"]' in source
        assert '_master_pool[_pid]["next_5_xpts"]' in source
    print(f"MASTER CUTOVER PASS: {len(pool)} target players, {len(master['teams'])} remaining fixtures, all 21 notebook cells compiled")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true")
    args = parser.parse_args()
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(MasterCutoverTests)
    if not unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful():
        raise SystemExit(1)
    if args.live:
        live()
