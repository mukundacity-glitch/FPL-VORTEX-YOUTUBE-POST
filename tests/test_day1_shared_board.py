from copy import deepcopy
import unittest
from unittest.mock import patch

from vortex.day1_shared_board import build_shared_board


def sample():
    # Two goalkeepers, five defenders, five midfielders and three forwards.
    squad = [dict(id=i, team=(i-1)//3+1, element_type=pos, now_cost=50,
                  web_name=f"P{i}", code=100+i)
             for i, pos in enumerate([1]*2+[2]*5+[3]*5+[4]*3, 1)]
    xi = [1, 3, 4, 5, 8, 9, 10, 11, 13, 14, 15]
    plans = [dict(gameweek=gw, xi=xi, bench=[2, 6, 7, 12], captain=3, vice=4,
                  xi_plus_captain_xpts=36.0) for gw in range(34,39)]
    inputs = dict(gameweek=34, squad=squad, budget=104.9, model_label="shared",
                  teams={i:dict(id=i, name=f"Club {i}", short=f"C{i}")
                         for i in range(1,6)}, fixtures=[],
                  forecasts=[dict(player_id=p["id"], gameweek=gw, expected_minutes=62,
                                  gameweek_expected_points=3.0)
                             for gw in range(34,39) for p in squad],
                  canonical_weekly_plans=plans)
    return dict(value_board=inputs, provenance=dict(
        forecast_sha256="a"*64, engine_commit="b"*40, run_id="1",
        season="2026/27", start_gameweek=34, through_gameweek=38,
        calculated_at="2027-05-01T00:00:00+00:00"))


class SharedBoardTests(unittest.TestCase):
    def test_honours_master_choices_without_optimizer(self):
        prepared = sample()
        original = deepcopy(prepared)
        with patch("vortex.day1_value_board._best_xi", side_effect=AssertionError("local optimizer called")):
            actual = build_shared_board(prepared)
        self.assertEqual(actual["forecastProvenance"], original["provenance"])
        self.assertEqual(actual["budget"], 104.9)
        self.assertEqual([p["id"] for p in actual["bench"]], [2, 6, 7, 12])
        self.assertEqual(next(p["id"] for p in actual["starters"] if p["captain"]), 3)
        self.assertEqual(next(p["id"] for p in actual["starters"] if p["viceCaptain"]), 4)
        self.assertEqual(actual["starters"][0]["photoCode"], 101)
        self.assertEqual(actual["starters"][0]["expectedMinutesNextGW"], 62)
        self.assertFalse(actual["personalized"])
        self.assertEqual(prepared, original)

    def test_fails_if_inputs_lack_canonical_plans(self):
        prepared = sample()
        prepared["value_board"]["canonical_weekly_plans"] = None
        with self.assertRaisesRegex(ValueError, "canonical lineup"):
            build_shared_board(prepared)

    def test_fails_if_edition_and_board_gameweek_differ(self):
        prepared = sample()
        prepared["provenance"]["start_gameweek"] = 35
        with self.assertRaisesRegex(ValueError, "gameweek"):
            build_shared_board(prepared)
