import unittest
from unittest.mock import patch
from test_day1_value_board import sample
from vortex.day1_value_board import build_value_board


class CanonicalValueBoard(unittest.TestCase):
    def test_board_uses_master_lineup_not_local_optimizer(self):
        squad, forecasts, teams, fixtures = sample()
        xi = [1, 3, 4, 5, 8, 9, 10, 11, 13, 14, 15]
        bench = [2, 12, 6, 7]
        cap, vice = 3, 4
        plans = [dict(gameweek=g, xi=xi, bench=bench, captain=cap, vice=vice,
                      xi_plus_captain_xpts=sum(i / 10 for i in xi) + cap / 10)
                 for g in range(11, 16)]
        with patch("vortex.day1_value_board._best_xi", side_effect=AssertionError("local optimizer")):
            board = build_value_board(gameweek=11, squad=squad, forecasts=forecasts,
                                      teams=teams, fixtures=fixtures, canonical_weekly_plans=plans)
        self.assertEqual([p["id"] for p in board["bench"]], bench)
        self.assertEqual(board["weeklyPlans"][0]["captainId"], cap)
        self.assertEqual(board["weeklyPlans"][0]["viceCaptainId"], vice)
        self.assertEqual(board["weeklyPlans"][0]["starters"], xi)
        plans[0]["xi_plus_captain_xpts"] += 1
        with self.assertRaisesRegex(ValueError, "Canonical lineup score"):
            build_value_board(gameweek=11, squad=squad, forecasts=forecasts,
                              teams=teams, fixtures=fixtures, canonical_weekly_plans=plans)


if __name__ == "__main__":
    unittest.main()
