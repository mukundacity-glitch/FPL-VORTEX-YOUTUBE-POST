import unittest
from day1_math.benchmark.team_retrospective import score
from day1_math.main_content_handoff import build

def sample():
    return dict(schema="day1-live-forecast-v1",forecast_recomputed=True,
        production_enabled=False,start_gameweek=37,season="2026-27",
        cutoff="2026-12-10T00:00:00Z",model="original",
        tables=dict(player_gameweek=[
            dict(player_id=1,team_id=2,gameweek=37,coverage="complete",
                fixture_count=1,analytical_xpts=4,expected_minutes=80),
            dict(player_id=1,team_id=2,gameweek=38,coverage="pending",
                fixture_count=0,analytical_xpts=None,expected_minutes=None)],
            team_fixture=[],player_fixture=[],pending_fixtures=[]))

class MainContentResearchTests(unittest.TestCase):
    def test_perfect_team_score(self):
        self.assertEqual(score(dict(home_win_probability=1,draw_probability=0,away_win_probability=0,
            model_lambda_home=2,model_lambda_away=1),2,1),dict(log_loss=0,brier=0,goal_deviance=0))

    def test_probability_mass(self):
        with self.assertRaises(ValueError):
            score(dict(home_win_probability=.8,draw_probability=.3,away_win_probability=.2,
                model_lambda_home=2,model_lambda_away=1),2,1)

    def test_pending_never_zero(self):
        out=build(sample())
        self.assertEqual(out["player_horizon"][0]["next_gw_xpts"],4)
        self.assertIsNone(out["player_horizon"][0]["next_3_xpts"])
        self.assertIsNone(out["player_gameweek"][1]["gameweek_expected_points"])

    def test_duplicate(self):
        doc=sample()
        doc["tables"]["player_gameweek"].append(doc["tables"]["player_gameweek"][0])
        with self.assertRaises(ValueError):
            build(doc)

    def test_no_production(self):
        doc=sample()
        doc["production_enabled"]=True
        with self.assertRaises(ValueError):
            build(doc)
