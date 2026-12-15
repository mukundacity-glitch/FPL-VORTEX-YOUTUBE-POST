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
        self.assertIn("1/10 FIXTURES COVERED",text)
        self.assertEqual(text.count("#"),3)
        self.assertLessEqual(len(text),280)


    def test_cross_book_and_three_way_only_recover_all_twenty_teams(self):
        from types import SimpleNamespace
        from fpl_fdr.market_coverage import collect_board
        teams=[dict(id=i,short_name=str(i),name=f'Club {i}') for i in range(1,21)]
        events=[dict(id=16,deadline_time="2026-12-19T12:00:00Z")]
        fixtures=[dict(id=i,event=16,team_h=2*i-1,team_a=2*i,kickoff_time="2026-12-19T15:00:00Z") for i in range(1,11)]
        payload=[]
        for f in fixtures:
            h=f"Club {f['team_h']}";a=f"Club {f['team_a']}"
            stamp=self.quote["as_of_utc"]
            h2h=dict(key="h2h",last_update=stamp,outcomes=[dict(name=n,price=1/p) for n,p in zip((h,"Draw",a),self.quote["probabilities"][:3])])
            totals=dict(key="totals",last_update=stamp,outcomes=[dict(name=n,price=1/p,point=2.5) for n,p in zip(("Over","Under"),(self.quote["probabilities"][3],1-self.quote["probabilities"][3]))])
            books=[dict(key="h2h-book",markets=[h2h])]
            if f["id"]<=5:books.append(dict(key="total-book",markets=[totals]))
            payload.append(dict(home_team=h,away_team=a,commence_time=f["kickoff_time"],bookmakers=books))
        feed=SimpleNamespace(data=payload,stale=False,as_of_utc=self.now.isoformat())
        quotes,reasons=collect_board(feed,teams,events,fixtures,self.now,self.config["market"],lambda s:s.lower())
        board=build(teams,events,fixtures,quotes,self.now,self.config,diagnostics=reasons)
        self.assertTrue(board["complete"])
        self.assertEqual(board["covered"],10)
        self.assertEqual(board["three_way_only"],5)
        self.assertTrue(all(r["goals"] is not None and r["cs"] is not None for r in board["rows"]))
        self.assertTrue(all(g["estimate"]["score"]==[2,0] for g in board["matches"]))
        self.assertIn("5 1X2-ONLY FITS",caption(board,self.config["presentation"]))
        missing=payload.pop()
        quotes,reasons=collect_board(feed,teams,events,fixtures,self.now,self.config["market"],lambda s:s.lower())
        incomplete=build(teams,events,fixtures,quotes,self.now,self.config,diagnostics=reasons)
        self.assertFalse(incomplete["complete"])
        self.assertEqual(incomplete["covered"],9)
        self.assertEqual(incomplete["matches"][-1]["coverage_status"],"event_not_matched")

    def test_alternative_half_goal_totals_and_stale_feed(self):
        from types import SimpleNamespace
        from fpl_fdr.market_coverage import collect_board
        teams=[dict(id=1,name="Bournemouth",short_name="BOU"),dict(id=2,name="Coventry City",short_name="COV")]
        events=[dict(id=16,deadline_time="2026-12-19T12:00:00Z")]
        fixtures=[dict(id=1,event=16,team_h=1,team_a=2,kickoff_time="2026-12-19T15:00:00Z")]
        matrix=score_matrix(2.2,.7,0.,self.config["probability"])
        x,y=np.indices(matrix.shape);over=float(matrix[x+y>3.5].sum())
        stamp=self.quote["as_of_utc"]
        event=dict(home_team="AFC Bournemouth",away_team="Coventry",commence_time=fixtures[0]["kickoff_time"],
            bookmakers=[dict(key="one",markets=[dict(key="h2h",last_update=stamp,outcomes=[dict(name=n,price=1/p) for n,p in zip(("AFC Bournemouth","Draw","Coventry"),self.quote["probabilities"][:3])])]),
                dict(key="two",markets=[dict(key="totals",last_update=stamp,outcomes=[dict(name=n,price=1/p,point=3.5) for n,p in zip(("Over","Under"),(over,1-over))])])])
        feed=SimpleNamespace(data=[event],stale=False,as_of_utc=self.now.isoformat())
        quotes,_=collect_board(feed,teams,events,fixtures,self.now,self.config["market"],lambda s:s.lower())
        self.assertEqual(quotes[1]["total_line"],3.5)
        result=infer(quotes[1],self.config["probability"],self.config["market"])
        self.assertAlmostEqual(result["home_goals"],2.2,places=2)
        self.assertAlmostEqual(result["away_goals"],.7,places=2)
        feed.stale=True
        self.assertEqual(collect_board(feed,teams,events,fixtures,self.now,self.config["market"],lambda s:s.lower())[0],{})
