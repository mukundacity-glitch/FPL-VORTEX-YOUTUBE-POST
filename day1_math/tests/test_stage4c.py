import unittest
from datetime import datetime, timezone
from day1_math.adapters.day3_team_challenger import prior_weight
from day1_math.stage4c import freshness, bounded, weekly_rows, run_live_pipeline

class Stage4CTests(unittest.TestCase):
    def test_prior_adapts(self):
        self.assertAlmostEqual(prior_weight(0),1)
        self.assertAlmostEqual(prior_weight(5),.525)
        self.assertAlmostEqual(prior_weight(10),.05)
        self.assertAlmostEqual(prior_weight(38),.05)

    def test_prior_invalid(self):
        for n in (-1,True,2.5):
            with self.assertRaises(ValueError):
                prior_weight(n)

    def test_bounds(self):
        for v in (None,float("nan"),float("inf"),-1,2):
            with self.assertRaises(ValueError):
                bounded(v,"probability",0,1)

    def test_freshness(self):
        doc=dict(cutoff="2026-12-10T12:00:00Z",deadline="2026-12-10T13:00:00Z")
        freshness(doc,datetime(2026,12,10,12,5,tzinfo=timezone.utc))
        with self.assertRaises(ValueError):
            freshness(doc,datetime(2026,12,10,12,31,tzinfo=timezone.utc))

    def test_blank_double_and_pending(self):
        roster=[dict(player_id=1,team_id=2,position="MID")]
        fixtures=[dict(fixture_id=i,gameweek=36,home_team_id=2,away_team_id=3) for i in (1,2)]
        players=[dict(player_id=1,gameweek=36,fixture_id=i,analytical_xpts=5,
            expected_minutes=70,expected_goals=.2,expected_assists=.3,
            expected_goal_involvements=.5,defcon_points=.1,start_probability=.8) for i in (1,2)]
        out=weekly_rows(roster,fixtures,[dict(id=3,event=38,team_h=2,team_a=4)],players,36)
        self.assertEqual(out[0]["analytical_xpts"],10)
        self.assertEqual(out[0]["expected_minutes"],140)
        self.assertAlmostEqual(out[0]["start_any_probability"],.96)
        self.assertEqual(out[1]["coverage"],"blank")
        self.assertEqual(out[1]["analytical_xpts"],0)
        self.assertEqual(out[2]["coverage"],"pending")
        self.assertIsNone(out[2]["analytical_xpts"])

    def test_missing_known_fixture(self):
        with self.assertRaises(ValueError):
            weekly_rows([dict(player_id=1,team_id=2,position="MID")],
                [dict(fixture_id=1,gameweek=38,home_team_id=2,away_team_id=3)],[],[],38)

    def test_invalid_model(self):
        with self.assertRaises(ValueError):
            run_live_pipeline(history_cache="/unused",model="unknown",
                prepare=lambda **kw:self.fail("must not fetch"))
