from pathlib import Path
import unittest

from fpl_vortex_core.adapters.day3_analytic_replay import _kernel, _sources
from fpl_vortex_core.publishing.day1_standalone import rolling_tables
import pandas as pd


class Day1StandaloneTests(unittest.TestCase):
    def test_bundled_notebook_extract(self):
        p = Path(__file__).resolve().parents[1] / "day1_engine/vendor/legacy_benchmarks/v1/notebooks/DAY3_source.ipynb"
        self.assertIn("_vx_phase10_minutes_distribution", _kernel(p))
        self.assertEqual(len(_sources(p)), 2)

    def test_blank_and_double_gameweek_rollup(self):
        src = {"target_gw": 36, "day3_bps": {"season":"2026-27"},
               "bootstrap":{"elements":[{"id":1,"team":2,"element_type":1}],
                            "element_types":[{"id":1,"singular_name_short":"GKP"}]},
               "remaining_fixtures":[{"id":10,"event":36,"kickoff_time":"later","team_h":2,"team_a":3},
                                     {"id":11,"event":36,"kickoff_time":"later","team_h":4,"team_a":2}]}
        frame = pd.DataFrame([dict(player_id=1, gameweek=36, fixture_id=i,
                        fixture_expected_points=4.25, expected_minutes=80, expected_goals=0,
                        expected_assists=0.1, start_probability=0.8) for i in (10,11)])
        weekly, horizons = rolling_tables(src, frame)
        self.assertEqual([r["coverage"] for r in weekly], ["complete","blank","blank"])
        self.assertEqual(weekly[0]["gameweek_expected_points"],8.5)
        self.assertAlmostEqual(weekly[0]["start_any_probability"],0.96)
        self.assertEqual(horizons[0]["next_6_xpts"],8.5)
        with self.assertRaises(ValueError):
            rolling_tables(src,frame.iloc[:1])
