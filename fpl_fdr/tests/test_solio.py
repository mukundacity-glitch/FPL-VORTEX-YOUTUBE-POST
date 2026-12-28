import math
import unittest
from fpl_fdr.market_board import build
from fpl_fdr.schedule import instant
from fpl_fdr.solio import projections, movement


class SolioTest(unittest.TestCase):
    def setUp(self):
        self.now = instant("2026-12-28T10:00:00Z")
        deadline = "2026-12-29T18:00:00Z"
        self.boot = dict(teams=[dict(id=i,name=name,short_name=name[:3]) for i,name in
                               enumerate(("ABC","DEF"),1)],events=[dict(id=18,deadline_time=deadline)])
        self.fixtures = [dict(id=7, event=18,team_h=1,team_a=2,kickoff_time="2026-12-29T19:30:00Z")]
        self.board = build(self.boot["teams"], self.boot["events"], self.fixtures, {}, self.now, {})
        self.data = dict(gameweek=18, generatedAt="2026-12-28T09:00:00Z",deadlineIso=deadline,
                         bestCleanSheets=[],bestAttackingFixtures=[dict(team="ABC",
                         fixtures=[dict(opponent="DEF",isHome=True)],prGoalsFor=1.6,
                         prGoalsAgainst=1.1,csProb=math.exp(-1.1))])

    def project(self):
        return projections(self.board,self.boot,self.fixtures,self.data,self.now)

    def test_independent_projection(self):
        b = self.project()
        self.assertEqual(b["covered"],1)
        self.assertEqual(self.board["covered"],0)
        self.assertAlmostEqual(b["rows"][1]["cs"],math.exp(-1.6))
        self.assertIsNone(b["quote_as_of"])
        from fpl_fdr.market_board import page, caption
        self.assertEqual(b["source"], "Solio Analytics")
        for text in (caption(b, {}), page(b, self.boot["teams"], {"badges": {}}, {})):
            self.assertNotIn("solio", text.lower())
            self.assertIn("projections", text.lower())
        md = """- Generated: 2026-12-28T06:00:00Z
- Gameweek 18 deadline: 2026-12-29T18:00:00Z
| # | Team | Fixtures | Proj. G For | Proj. G Against |
| --- |
| 1 | ABC | vs DEF | 1.55 | 1.11 |"""
        movement(b, md.replace("vs DEF", "@ DEF"))
        self.assertNotIn("movement",b)
        movement(b, md)
        self.assertIn("ABC +0.05",b["movement"])

    def test_reject_incomplete_stale_and_mismatches(self):
        for key,value in (("gameweek",19),("generatedAt","2026-12-27T06:00:00Z"),("bestAttackingFixtures",[])):
            old = self.data[key]
            self.data[key] = value
            with self.assertRaises(ValueError):
                self.project()
            self.data[key] = old
        self.data["bestAttackingFixtures"][0]["fixtures"][0]["isHome"] = False
        with self.assertRaises(ValueError):
            self.project()
