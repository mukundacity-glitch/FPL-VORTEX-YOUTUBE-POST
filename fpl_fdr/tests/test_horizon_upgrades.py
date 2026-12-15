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
