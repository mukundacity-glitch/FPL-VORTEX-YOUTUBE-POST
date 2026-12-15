import unittest
from datetime import datetime, timezone
from video_studio.master_reports import build_reports, complete_metric


class MasterReportsTests(unittest.TestCase):
    def setUp(self):
        self.now=datetime(2026,12,15,3,tzinfo=timezone.utc)
        self.stamp=self.now.isoformat()
        self.doc={'metadata':{'season':'2026-27','start_gameweek':16,
                  'settled_history_gameweeks':[1,2,3,4,5],
                  'calculated_at':self.stamp},
                  'roster':[dict(player_id=7,player_code=123,team_id=1,
                    position='FWD',player_name='Example',price=6.4,ownership_percent=12.3)],
                  'decisions':{'generic_wildcard_draft':{'status':'ready'},'generic_free_hit_draft':{'status':'ready'}}}
        self.players={'metadata':dict(schema_version=1,season='2026-27',
            next_gameweek=16,generated_at=self.stamp,settled_gameweeks=[1,2,3,4,5]),
            'players':[dict(player_id=7,player_code=123,team_id=1,position='FWD',
                totals={'appearances':5},per90={'expected_goals':.52,'defensive_contribution':3.2},
                minutes_per_appearance=87,defcon_hit_pct=20)]}
        self.clubs={'metadata':dict(schema_version='content-team-statistics-v1',
            season='2026-27',generated_at=self.stamp,settled_gameweeks=[1,2,3,4,5]),
            'teams':[dict(team_id=1,name='Example club',views={'all':{'per_match':{
                k:dict(value=v,covered=5,matches=5) for k,v in
                [('fpl_points',50),('goals',2),('observed_xg',1.7),('clean_sheets',20),('defcon_hits',1)]}}})]}

    def test_exact_values_and_missing_evidence(self):
        reports,blocked,obs=build_reports(self.doc,self.players,self.clubs,now=self.now)
        self.assertEqual(reports['xG']['rows'][0]['expected_goals_per90'],.52)
        self.assertEqual(reports['DEFCON']['rows'][0]['defcon_hit_pct'],20)
        self.assertEqual(reports['TEAM_STATS']['rows'][0]['xg_per_match'],1.7)
        self.assertEqual(obs[7]['average_minutes'],87)
        self.assertEqual(reports['OWNERSHIP']['rows'][0]['ownership_pct'],12.3)
        self.assertIn('GAME_STATE',blocked)
        self.assertIn('OPPONENT_EXPLOIT',blocked)

    def test_stale_cutoff_not_used(self):
        self.players['metadata']['settled_gameweeks']=[1,2,3,4]
        reports,blocked,obs=build_reports(self.doc,self.players,self.clubs,now=self.now)
        self.assertNotIn('xG',reports)
        self.assertIn('TEAM_STATS',blocked)
        self.assertEqual(obs,{})
        self.assertIn('OWNERSHIP',reports)

    def test_identity_mismatch_rejected(self):
        self.players['players'][0]['team_id']=2
        with self.assertRaises(ValueError):
            build_reports(self.doc,self.players,self.clubs,now=self.now)

    def test_partial_is_unknown_not_zero(self):
        self.assertIsNone(complete_metric(dict(value=2,covered=4,matches=5)))
        self.assertEqual(complete_metric(dict(value=0,covered=5,matches=5)),0)
