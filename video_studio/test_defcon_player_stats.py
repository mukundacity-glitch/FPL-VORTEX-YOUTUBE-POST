import unittest
from video_studio.defcon_player_stats import build_defcon_player_stats

def p(i,pos=2):
    return dict(id=i,web_name=f'Player {i}',team=1,element_type=pos,now_cost=52,status='a')
def row(i,mp=15,hits=10,mins=None,dc=None,cs=4,pos=2):
    return dict(player_id=i,historical_team_id=None,current_team_id=1,position=pos,minutes=mp*90 if mins is None else mins,matches_played=mp,points=64,defensive_contribution=hits*(10 if pos==2 else 12)+10 if dc is None else dc,clean_sheets=cs,defcon_threshold_hits=hits,defcon_appearances=mp,appearance_fixture_ids=list(range(1,mp+1)))

class DefconPlayerStatsTests(unittest.TestCase):
    def test_rank_reference(self):
        z=build_defcon_player_stats([p(1),p(2),p(3,3)],[row(1,hits=11,dc=168,cs=5),row(2,mp=14,hits=10),row(3,mp=7,hits=5,mins=560,pos=3)])
        self.assertEqual([r['player_id'] for r in z['rows']],[1,2,3])
        self.assertAlmostEqual(z['rows'][0]['defensive_contribution_per90'],11.2)
        self.assertAlmostEqual(z['rows'][0]['defcon_hit_rate_pct'],100*11/15)
    def test_lower_minutes_retained(self):
        self.assertEqual(len(build_defcon_player_stats([p(1,3)],[row(1,mp=12,hits=8,mins=864,pos=3)])['rows']),1)
    def test_small_sample(self):
        z=build_defcon_player_stats([p(1),p(2)],[row(1,mp=4,hits=4),row(2,mp=5,hits=3)])
        self.assertEqual([r['player_id'] for r in z['rows']],[2])
    def test_fraction(self):
        z=build_defcon_player_stats([p(1),p(2)],[row(1,mp=38,hits=25),row(2,mp=35,hits=23)])
        self.assertEqual(z['rows'][0]['player_id'],1)
    def test_goalkeeper(self):
        self.assertFalse(build_defcon_player_stats([p(1,1)],[row(1,pos=1)])['rows'])
    def test_threshold(self):
        with self.assertRaises(ValueError):build_defcon_player_stats([p(1,3)],[row(1,pos=3,dc=119)])
    def test_clean_sheets(self):
        with self.assertRaises(ValueError):build_defcon_player_stats([p(1)],[row(1,cs=16)])
    def test_missing_hits(self):
        r=row(1);r['defcon_threshold_hits']=None
        with self.assertRaises(ValueError):build_defcon_player_stats([p(1)],[r])
