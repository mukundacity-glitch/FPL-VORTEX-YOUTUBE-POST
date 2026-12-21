"""Six-week view and totals are distinct from match-count windows."""
import unittest
from fpl_fdr.display_windows import six_gameweek_view
from fpl_fdr.horizon_totals import total


class HorizonUpgrades(unittest.TestCase):
    def test_window_includes_blank_and_double(self):
        payload = {"as_of_utc": "2026-12-15T12:00:00Z",
                   "gameweeks": list(range(15, 39)),
                   "events": [{"id": 15, "deadline_time": "2026-12-14T12:00:00Z"},
                              {"id": 16, "deadline_time": "2026-12-19T12:00:00Z"}],
                   "rows": [{"gameweek": gw, "fixture_id": i} for i, gw in
                            enumerate([15, 16, 16, 18, 21, 22], 1)]}
        view, weeks = six_gameweek_view(payload)
        self.assertEqual(weeks, list(range(16, 22)))
        self.assertEqual([r["gameweek"] for r in view["rows"]], [16, 16, 18, 21])
        self.assertEqual(len(payload["rows"]), 6)

    def test_totals(self):
        rows = [{"projected_goals": 1.2, "cs_probability": .3},
                {"projected_goals": 2.1, "cs_probability": .6}]
        self.assertAlmostEqual(total(rows, "projected_goals"), 3.3)
        self.assertAlmostEqual(total(rows, "cs_probability"), .9)
        self.assertIsNone(total(rows + [{}], "projected_goals"))
        self.assertIsNone(total([], "cs_probability"))
        self.assertIsNone(total([{"cs_probability": 1.2}], "cs_probability"))
        self.assertEqual(total([{"cs_probability": 0}], "cs_probability"), 0)

    def test_conditional_intervals(self):
        import numpy as np
        from fpl_fdr.uncertainty import score_intervals, interval_coverage
        matrix = np.array([[.20, .10, .10], [.30, .10, .05], [.05, .05, .05]])
        result = score_intervals(matrix)
        self.assertEqual((result["home"]["lower"], result["home"]["upper"]), (0, 2))
        self.assertGreaterEqual(result["home"]["mass"], .8)
        self.assertGreaterEqual(result["away"]["mass"], .8)
        self.assertEqual(interval_coverage([])["team_observations"], 0)
        coverage = interval_coverage([{"score_intervals":result, "home_goals":1, "away_goals":10}])
        self.assertEqual(coverage["team_observations"], 2)
        self.assertEqual(coverage["empirical_coverage"], .5)
        with self.assertRaises(ValueError):
            score_intervals(matrix * .5)

    def test_congestion_requires_complete_coverage(self):
        from fpl_fdr.congestion import congestion_report
        row = {"listed_rest":{"home":{"days":2,"basis":"all club competitions"},
                              "away":{"days":4,"basis":"PL-only; other games unknown"}},
               "home_goals":1,"away_goals":0,"arch_home_xg":1.5,"arch_home_cs":.4}
        report = congestion_report([row])
        self.assertEqual(report["groups"]["under_72h"]["team_observations"],1)
        self.assertEqual(report["excluded_team_observations"],1)
        self.assertEqual(report["groups"]["under_72h"]["goal_residual_actual_minus_expected"],-.5)
        self.assertIsNone(report["residual_difference_short_minus_normal"]["goal_residual_actual_minus_expected"])
        self.assertFalse(report["applied_to_model"])

    def test_provider_comparison_uses_only_archived_ratings(self):
        from fpl_fdr.provider_benchmark import official_rank_benchmark
        from fpl_fdr.config import load
        config = load()
        result = official_rank_benchmark([],config)
        self.assertEqual(result["team_observations"],0)
        self.assertIsNone(result["official_fpl"]["goals"])
        self.assertIn("FPL Copilot",result["external_providers"])
        row = {"fixture_id":1,"gameweek":16,"home_goals":2,"away_goals":0,
               "arch_home_xg":2.1,"arch_away_xg":.8,"arch_home_cs":.45,"arch_away_cs":.1,
               "official_home_fdr":2,"official_away_fdr":None}
        result = official_rank_benchmark([row],config)
        self.assertEqual(result["team_observations"],1)
        self.assertIsNone(result["official_fpl"]["goals"])
