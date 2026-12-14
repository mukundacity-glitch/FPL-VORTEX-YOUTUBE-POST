import unittest
from copy import deepcopy
from video_studio.next6_xpts import build_next6_xpts, fdr_style


def edition(gw=16):
    boot = {'teams':[dict(id=i,code=i,short_name=str(i)) for i in (1,2,3)],
            'elements':[dict(id=i,code=100+i,team=1,element_type=pos,now_cost=50,web_name=str(i)) for i,pos in ((1,2),(2,4))]}
    teams=[]; players=[]; weekly=[]
    for w in range(gw,39):
        fs=[] if w==gw+1 else [w*10+1,w*10+2] if w==gw else [w*10+1]
        for fid in fs:
            teams.append(dict(fixture_id=fid,gameweek=w,home_team_id=1,away_team_id=2 if fid%10==1 else 3,
                              defence_fdr_home=2.65,attack_fdr_home=3.55))
        for p in boot['elements']:
            xp=3.0 if p['id']==1 else 5.0
            for fid in fs:
                players.append(dict(player_id=p['id'],gameweek=w,fixture_id=fid,fixture_expected_points=xp,expected_minutes=80.0))
            weekly.append(dict(player_id=p['id'],gameweek=w,team_id=1,coverage='complete' if fs else 'blank',fixture_count=len(fs),analytical_xpts=xp*len(fs),expected_minutes=80.0*len(fs)))
    return boot,dict(start_gameweek=gw,season='test',forecast_sha256='test',tables=dict(team_fixture=teams,player_fixture=players,player_gameweek=weekly,pending_fixtures=[]))


class Next6Tests(unittest.TestCase):
    def test_ranking_and_doubles_blanks(self):
        plan=build_next6_xpts(*edition())
        self.assertEqual(plan['weeks'],list(range(16,22)))
        self.assertEqual([r['player_id'] for r in plan['rows']],[2,1])
        row=plan['rows'][0]
        self.assertEqual(row['total_xpts'],30)
        self.assertEqual(row['avg_xpts'],5)
        self.assertEqual(row['total_xmins'],480)
        self.assertEqual(len(row['weeks'][0]['fixtures']),2)
        self.assertEqual(row['weeks'][1]['status'],'blank')
        self.assertEqual(row['weeks'][1]['xpts'],0)
        self.assertEqual(row['weeks'][0]['fixtures'][0]['fdr_text'],'3.5')
        self.assertEqual(plan['rows'][1]['weeks'][0]['fixtures'][0]['fill'],'#47df81')
    def test_exact_bands(self):
        for value,band in [(2.65,'green'),(2.66,'cyan'),(3.55,'cyan'),(3.56,'grey'),(4.05,'grey'),(4.06,'red')]:
            self.assertEqual(fdr_style(value)['band'],band)
        with self.assertRaises(ValueError): fdr_style(float('nan'))
    def test_season_end(self):
        self.assertEqual(build_next6_xpts(*edition(38))['weeks'],[38])
    def test_pending_prefix(self):
        b,v=edition();v['tables']['pending_fixtures']=[dict(id=99999,event=19,team_h=2,team_a=3)]
        plan=build_next6_xpts(b,v)
        self.assertEqual(plan['weeks'],[16,17,18]);self.assertFalse(plan['complete_horizon'])
    def test_unknown_next_gw(self):
        b,v=edition();v['tables']['pending_fixtures']=[dict(id=99999,event=None,team_h=2,team_a=3)]
        with self.assertRaisesRegex(ValueError,'No verified'):build_next6_xpts(b,v)
    def test_invalid_weekly_total(self):
        b,v=edition();v['tables']['player_gameweek'][0]['analytical_xpts']=99
        with self.assertRaisesRegex(ValueError,'differs'):build_next6_xpts(b,v)
    def test_duplicate_fixture(self):
        b,v=edition();v['tables']['player_fixture'].append(deepcopy(v['tables']['player_fixture'][0]))
        with self.assertRaisesRegex(ValueError,'Duplicate'):build_next6_xpts(b,v)
    def test_missing_not_zero(self):
        b,v=edition();v['tables']['player_gameweek'][0]['analytical_xpts']=None
        with self.assertRaisesRegex(ValueError,'Missing'):build_next6_xpts(b,v)
    def test_stable_ties(self):
        b,v=edition()
        for f in v['tables']['player_fixture']:f['fixture_expected_points']=3.
        for w in v['tables']['player_gameweek']:w['analytical_xpts']=3.*w['fixture_count']
        self.assertEqual([r['player_id'] for r in build_next6_xpts(b,v)['rows']],[1,2])
