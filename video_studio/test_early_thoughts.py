"""Synthetic data tests, not live FPL predictions."""
import unittest
from video_studio.early_thoughts import build_story


def example(gw):
    players = [{"id": i, "code": 100+i, "team": 1, "element_type": 1,
                "status": "a", "web_name": "Test "+str(i), "now_cost": 50}
               for i in (1, 2, 3)]
    bootstrap = {"elements": players,
                 "teams": [{"id": 1, "code": 11, "short_name": "AAA"},
                           {"id": 2, "code": 22, "short_name": "BBB"}],
                 "element_types": [{"id": 1, "singular_name_short": "FWD"}]}
    teams, weekly, fixtures = [], [], []
    for w in range(gw, min(39, gw+5)):
        teams.append({"fixture_id": w, "home_team_id": 1, "away_team_id": 2,
                      "kickoff_time": str(w), "attack_fdr_home": 2,
                      "model_lambda_home": 1.2, "home_clean_sheet_probability": .23})
        for p in players:
            xp = float(p["id"])
            weekly.append({"player_id": p["id"], "gameweek": w, "coverage": "complete",
                           "expected_minutes": 80., "analytical_xpts": xp})
            fixtures.append({"player_id": p["id"], "gameweek": w, "fixture_id": w,
                             "expected_minutes": 80., "fixture_expected_points": xp})
    view = {"start_gameweek": gw, "season": "test-season", "cutoff": "test-cutoff",
            "forecast_sha256": "synthetic", "tables": {"team_fixture": teams,
             "player_gameweek": weekly, "player_fixture": fixtures}}
    return bootstrap, view


class EarlyThoughtsTests(unittest.TestCase):
    def test_auto_gw_rank_horizon_and_hold(self):
        b, v = example(36)
        out = build_story(b, v, {})
        self.assertTrue(out["title"].endswith("GW 36"))
        self.assertEqual(out["weeks"], [36, 37, 38])
        self.assertEqual([c["player_id"] for c in out["cards"]], [3, 2, 1])
        self.assertEqual(out["cards"][0]["forecast_horizon_xpts"], 9.)
        self.assertEqual(out["scenes"][-1]["minimum_complete_hold_seconds"], 6)
        self.assertIsNone(out["cards"][0]["spatial_heatmap"])
        self.assertIsNone(out["cards"][0]["effective_ownership_percent"])

    def test_history_missing_not_zero(self):
        b, v = example(16)
        history = {15: {"elements": [{"id": 3, "stats": {"total_points": -1}}]}}
        out = build_story(b, v, history)
        self.assertEqual(out["history_weeks"], list(range(10, 16)))
        self.assertIsNone(out["cards"][0]["historical_points"][0]["points"])
        self.assertEqual(out["cards"][0]["historical_points"][-1]["points"], -1)

    def test_pending_and_unavailable_excluded(self):
        b, v = example(16)
        b["elements"][0]["status"] = "i"
        v["tables"]["player_gameweek"][1]["coverage"] = "pending"
        with self.assertRaisesRegex(ValueError, "Insufficient"):
            build_story(b, v, {})
        self.assertEqual(build_story(b, v, {}, count=1)["cards"][0]["player_id"], 3)


if __name__ == "__main__":
    unittest.main()
