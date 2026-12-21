"""Market-only rates, missing quote coverage, and scoreline identity."""
import unittest
from datetime import datetime, timezone
import numpy as np
from fpl_fdr.config import load
from fpl_fdr.market_board import build, infer, caption
from fpl_fdr.probabilities import score_matrix, summary


class MarketBoardTests(unittest.TestCase):
    def setUp(self):
        self.config=load()
        self.now=datetime(2026,12,15,12,tzinfo=timezone.utc)
        matrix=score_matrix(2.2,.7,0.,self.config["probability"])
        s=summary(matrix)
        x,y=np.indices(matrix.shape)
        self.quote={"probabilities":[s["home_win"],s["draw"],s["away_win"],float(matrix[x+y>2.5].sum())],
                    "as_of_utc":"2026-12-15T11:55:00Z","books":3}

    def test_market_rate_recovery(self):
        result=infer(self.quote,self.config["probability"],self.config["market"])
        self.assertIsNotNone(result)
        self.assertAlmostEqual(result["home_goals"],2.2,places=2)
        self.assertAlmostEqual(result["away_goals"],.7,places=2)
        self.assertAlmostEqual(result["home_cs"],np.exp(-.7),places=2)
        self.assertEqual(result["score"],[2,0])

    def test_missing_and_stale_quotes_never_fall_back(self):
        teams=[dict(id=i,short_name=str(i)) for i in range(1,21)]
        events=[dict(id=16,deadline_time="2026-12-19T12:00:00Z")]
        fixtures=[dict(id=i,event=16,team_h=2*i-1,team_a=2*i,kickoff_time="2026-12-19T15:00:00Z") for i in range(1,11)]
        quotes={1:self.quote,2:dict(self.quote,as_of_utc="2026-12-15T10:00:00Z")}
        board=build(teams,events,fixtures,quotes,self.now,self.config)
        self.assertEqual(len(board["rows"]),20)
        self.assertEqual(len(board["matches"]),10)
        self.assertEqual(board["covered"],1)
        self.assertEqual(sum(r["goals"] is not None for r in board["rows"]),2)
        self.assertIsNone(board["matches"][1]["estimate"])
        text=caption(board,self.config["presentation"])
        self.assertIn("1/10 fixtures covered",text)
        self.assertIn("projected goals",text)
        self.assertNotIn("PROJ GOALS",text)
        self.assertEqual(text.count("#"),3)
        self.assertLessEqual(len(text),280)

    def test_x_caption_uses_current_week_and_distinct_data_leaders(self):
        data = dict(gameweek=23, covered=1, matches=[{}], rows=[
            dict(team_id=1, code="AAA", goals=2.1, cs=.28),
            dict(team_id=2, code="BBB", goals=1.1, cs=.51)],
            last_market=dict(gameweek=22, source="test", deltas={"2": 1.22}))
        result = caption(data, self.config["presentation"])
        self.assertIn("GW23", result)
        self.assertIn("AAA lead with 2.10", result)
        self.assertIn("BBB top clean-sheet odds (51%)", result)
        self.assertIn("GW22: BBB beat the market by 1.22 xG", result)
        self.assertIn("Follow @FPLVORTEX", result)
        self.assertEqual(result.count("#"), 3)
        self.assertLessEqual(len(result), 280)

    def test_recover_ten_matches_with_alternative_totals_and_cross_book_prices(self):
        from types import SimpleNamespace
        from fpl_fdr.market_coverage import recover
        teams=[dict(id=i,name=f"Club {i}",short_name=f"C{i}") for i in range(1,21)]
        fixtures=[dict(id=i,event=16,team_h=2*i-1,team_a=2*i,kickoff_time="2026-12-19T15:00:00Z") for i in range(1,11)]
        stamp="2026-12-15T11:55:00Z"
        events=[]
        for i in range(1,11):
            h,a=f"Club {2*i-1}",f"Club {2*i}"
            matrix=score_matrix(2.2,.7,0.,self.config["probability"])
            s=summary(matrix)
            x,y=np.indices(matrix.shape)
            line=2.5 if i<=5 else 3.5
            over=float(matrix[x+y>line].sum())
            h2h=dict(key="h2h",last_update=stamp,outcomes=[dict(name=n,price=1/p) for n,p in
                zip([h,"Draw",a],[s["home_win"],s["draw"],s["away_win"]])])
            totals=dict(key="totals",last_update=stamp,outcomes=[
                dict(name="Over",price=1/over,point=line),dict(name="Under",price=1/(1-over),point=line)])
            books=[dict(key="one",markets=[h2h])]
            if i!=10:
                books.append(dict(key="two",markets=[totals]))
            events.append(dict(home_team=h,away_team=a,commence_time=fixtures[i-1]["kickoff_time"],bookmakers=books))
        quotes,diagnostics=recover(SimpleNamespace(stale=False,data=events),teams,fixtures,self.now,
            self.config["market"],str.lower)
        self.assertEqual(len(quotes),10)
        self.assertEqual(quotes[6]["total_line"],3.5)
        self.assertEqual(quotes[10]["method"],"1X2 ONLY")
        result=build(teams,[dict(id=16,deadline_time="2026-12-19T12:00:00Z")],fixtures,quotes,self.now,self.config)
        self.assertEqual(result["covered"],10)
        self.assertEqual(result["one_x_two_only"],1)
        self.assertTrue(all(r["goals"] is not None and r["cs"] is not None for r in result["rows"]))
        self.assertTrue(all(g["estimate"]["score"] is not None for g in result["matches"]))
        self.assertAlmostEqual(result["matches"][5]["estimate"]["home_goals"],2.2,places=2)
        self.assertAlmostEqual(result["matches"][9]["estimate"]["home_goals"],2.2,places=2)

    def test_aliases_and_freshness(self):
        from types import SimpleNamespace
        from fpl_fdr.market_coverage import recover
        teams=[dict(id=1,name="Man Utd"),dict(id=2,name="Spurs")]
        fixtures=[dict(id=1,team_h=1,team_a=2,kickoff_time="2026-12-19T15:00:00Z")]
        event=dict(home_team="Manchester United",away_team="Tottenham Hotspur",
                   commence_time=fixtures[0]["kickoff_time"],bookmakers=[
                   dict(key="one",markets=[dict(key="h2h",last_update="2026-12-15T11:55:00Z",
                     outcomes=[dict(name="Manchester United",price=1.9),dict(name="Draw",price=3.7),
                               dict(name="Tottenham Hotspur",price=4.2)])])])
        feed=SimpleNamespace(stale=False,data=[event])
        quotes,_=recover(feed,teams,fixtures,self.now,self.config["market"],str.lower)
        self.assertIn(1,quotes)
        feed.stale=True
        self.assertEqual(recover(feed,teams,fixtures,self.now,self.config["market"],str.lower)[0],{})
