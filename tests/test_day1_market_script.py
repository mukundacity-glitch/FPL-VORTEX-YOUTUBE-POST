from datetime import datetime, timezone
from unittest import TestCase

from vortex.day1_market_opening import build, decisions, narration, producer_package, render
from vortex.youtube_studio_package import _vx23_metadata


class MarketScriptTest(TestCase):
    def setUp(self):
        self.now = datetime(2026, 12, 9, tzinfo=timezone.utc)
        self.bootstrap = {
            "events": [{"id": 15, "is_next": True}],
            "teams": [{"id": 1, "name": "Arsenal", "short_name": "ARS"},
                      {"id": 2, "name": "Chelsea", "short_name": "CHE"}],
            "element_types": [{"id": 4, "singular_name_short": "FWD"},
                              {"id": 3, "singular_name_short": "MID"}],
            "elements": [dict(id=i, first_name="Test", second_name=f"Subject {i}", status="a",
                              web_name=f"Test {i}", team=1, now_cost=80-i, element_type=pos,
                              transfers_out_event=out, transfers_in_event=ins)
                         for i, pos, out, ins in ((1,4,10,0),(2,4,4,30),(3,4,5,20),(4,3,1,50),(5,4,9,15))],
        }
        self.fixtures = [dict(id=i, event=i, finished=i<15, started=i<15, team_h=1, team_a=2,
                              team_h_difficulty=2, kickoff_time=f"2026-12-{i:02}T15:00:00+00:00")
                         for i in range(12, 19)]

    def history(self, player):
        return {"history": [dict(round=i, fixture=i, opponent_team=2, minutes=50 if player==1 else 90,
                                 total_points=1 if player==1 else 6, goals_scored=int(player!=1), assists=0,
                                 expected_goals="0.29", expected_assists="0.10")
                             for i in range(12, 16)]}

    def test_selection_evidence_script_receipt_and_title(self):
        board = build(self.bootstrap, self.fixtures, 15, self.now, self.history)
        self.assertEqual([b["id"] for b in board["players"]], [1, 2, 3])
        self.assertEqual(board["verdict"], "SELL")
        self.assertEqual(board["players"][0]["points"], 3)
        self.assertAlmostEqual(board["players"][0]["xg"], .87)
        self.assertEqual([f["gw"] for f in board["players"][0]["upcoming"]], list(range(15, 19)))
        script, beats = narration(board, lambda p:p["name"])
        self.assertNotIn("transferred out", script)
        self.assertIn("1 FPL point.", script)
        self.assertEqual(len(decisions(board)), 3)
        self.assertEqual(len({b["anchor"] for b in beats}), len(beats))
        cues = [dict(row=b["row"], start=i, end=i+1) for i,b in enumerate(beats)]
        with self.assertRaisesRegex(ValueError, "player cutouts"):
            render(board, cues, {}, [], "")
        html = render(board, cues, {i: ("", "") for i in (1,2,3)}, [], "", layout_test=True)
        for cue in cues:
            self.assertIn('id="'+cue["row"]+'"', html)
        self.assertIn("10:00 AM EST", html)
        self.assertNotIn("transfers_out_event", html)
        receipt = producer_package(board, cues, script)
        self.assertEqual(receipt["visual_blueprint"]["split"], [70,30])
        title_input = dict(gameweek=15, title=board["title"], player=board["title_name"])
        results = _vx23_metadata(15,14,"FINAL", [], market=title_input)
        self.assertEqual(results["title"], board["title"])
        with self.assertRaises(ValueError):
            _vx23_metadata(16,14,"FINAL", [], market=title_input)

    def test_hold_and_missing_underlying_not_fabricated(self):
        def live(player):
            h = self.history(player)
            h["history"][-2].update(minutes=90, expected_goals=None)
            return h
        board = build(self.bootstrap,self.fixtures,15,self.now,live)
        self.assertIsNone(board["players"][0]["xg"])
        # Two remaining 50-minute matches plus a long appearance still
        # warrant a sell under this rule, so change one more to show hold.
        def stable(player):
            h = live(player)
            h["history"][0]["minutes"] = 90
            return h
        self.assertEqual(build(self.bootstrap,self.fixtures,15,self.now,stable)["verdict"], "HOLD")
        with self.assertRaisesRegex(ValueError, "official upcoming"):
            build(self.bootstrap, self.fixtures,16,self.now,live)
