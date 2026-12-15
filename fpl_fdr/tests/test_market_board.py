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
