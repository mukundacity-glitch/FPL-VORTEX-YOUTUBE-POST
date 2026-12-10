from collections import Counter
import unittest

from fpl_vortex_core.publishing.day1_value_board import select_day1_value_board


def sample():
    positions=["GK"]*4+["DEF"]*7+["MID"]*7+["FWD"]*5
    roster=[dict(player_id=i,position=p,team_id=(i-1)%8+1,status="a",price=5.0,transfers_in_event=i)
            for i,p in enumerate(positions,1)]
    roster[1]["price"]=4.5
    roster[2]["price"]=4.0
    roster[3]["price"]=4.0
    weekly=[dict(player_id=i,gameweek=15,coverage="complete",expected_minutes=90 if i not in (3,4) else 0,
                 gameweek_expected_points=6.5 if i==1 else 4.0 if i==2 else 0 if i in (3,4) else 3)
            for i in range(1,len(roster)+1)]
    return roster,weekly


class Day1ValueBoard(unittest.TestCase):
    def test_legal_board_and_keepers(self):
        roster,weekly=sample()
        v=select_day1_value_board(roster,weekly,gameweek=15)
        self.assertEqual(v["budget_tenths"],1010)
        self.assertLessEqual(v["cost_tenths"],1010)
        self.assertEqual(v["starting_keeper_id"],1)
        self.assertIn(v["reserve_keeper_id"],(3,4))
        self.assertEqual(v["bench"][0],v["reserve_keeper_id"])
        self.assertLessEqual(max(Counter(roster[i-1]["team_id"] for i in v["squad_ids"]).values()),3)
        self.assertEqual(Counter(roster[i-1]["position"] for i in v["squad_ids"]),
                         {"GK":2,"DEF":5,"MID":5,"FWD":3})
        best_buys=roster[-1]["player_id"]
        self.assertIn(best_buys,v["xi"])

    def test_popularity_cannot_replace_higher_xpts(self):
        roster,weekly=sample()
        roster[1]["transfers_in_event"]=10_000_000
        v=select_day1_value_board(roster,weekly,gameweek=15)
        self.assertEqual(v["starting_keeper_id"],1)

    def test_no_silent_nonplaying_reserve_fallback(self):
        roster,weekly=sample()
        for r in weekly: r["expected_minutes"]=75
        with self.assertRaisesRegex(ValueError,"zero-minute"):
            select_day1_value_board(roster,weekly,gameweek=15)
