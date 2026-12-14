import unittest
from video_studio.xg_player_stats import build_xg_player_stats

def p(i):
    return dict(id=i,web_name=f'Player {i}',team=1,element_type=4,now_cost=60,status='a')
def row(i,minutes=400,mp=5,xg=2):
    return dict(player_id=i,historical_team_id=None,current_team_id=1,position=4,minutes=minutes,matches_played=mp,points=20,goals_scored=2,expected_goals=xg,expected_assists=1,appearance_fixture_ids=list(range(1,mp+1)))

class XGPlayerStatsTests(unittest.TestCase):
    def test_rank_filter(self):
        result=build_xg_player_stats([p(i) for i in range(1,5)],[row(1),row(2,xg=3),row(3,70,1,5),row(4,374,5,9)])
        self.assertEqual([r['player_id'] for r in result['rows']],[2,1])
    def test_minutes_boundary(self):
        self.assertEqual(build_xg_player_stats([p(1)],[row(1,375)])['rows'][0]['average_minutes'],75)
    def test_per90_and_complete_supplement(self):
        r=build_xg_player_stats([p(1)],[row(1,450,5,3.85)],{1:dict(fixture_ids=[1,2,3,4,5],chances_created=5,penalties_scored=1)})['rows'][0]
        self.assertAlmostEqual(r['expected_goals_per90'],.77)
        self.assertEqual(r['chances_created_per90'],1)
        self.assertEqual(r['penalties_scored'],1)
    def test_missing_not_zero(self):
        r=build_xg_player_stats([p(1)],[row(1)],{1:dict(fixture_ids=[1,2,3,4],chances_created=0,penalties_scored=0)})['rows'][0]
        self.assertIsNone(r['chances_created_per90'])
        self.assertIsNone(r['penalties_scored'])
    def test_tie_identity(self):
        self.assertEqual([r['player_id'] for r in build_xg_player_stats([p(2),p(1)],[row(2),row(1)])['rows']],[1,2])
    def test_invalid_penalties(self):
        with self.assertRaises(ValueError):
            build_xg_player_stats([p(1)],[row(1)],{1:dict(fixture_ids=[1,2,3,4,5],chances_created=0,penalties_scored=3)})
