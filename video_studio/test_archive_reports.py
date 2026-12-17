import unittest
from video_studio.archive_reports import build_archive_reports


class ArchiveReportsTests(unittest.TestCase):
    def data(self):
        teams=[{'id':i,'code':i+10,'name':f'Club {i}'} for i in range(1,5)]
        players=[{'id':i,'code':i+100,'team':i,'element_type':4,'web_name':f'Player {i}',
                  'status':'a','chance_of_playing_next_round':100} for i in range(1,5)]
        boot={'teams':teams,'elements':players}
        doc={'metadata':{'settled_history_gameweeks':[1],'start_gameweek':2,'provider_commit':'a'*40}}
        fixtures=[];matches=[];shots=[];apps=[]
        for h,a in ((1,2),(3,4)):
            fid=len(fixtures)+1;mid=str(fid);date='2026-08-10T15:00:00+00:00'
            fixtures.append({'id':fid,'event':1,'team_h':h,'team_a':a,'finished':True,
                             'team_h_score':1,'team_a_score':0,'kickoff_time':date})
            matches.append(dict(match_id=mid,finished='True',home_team=str(h+10),away_team=str(a+10),
                                home_score='1',away_score='0',kickoff_time=date))
            for pid in (h,a):
                apps.append(dict(match_id=mid,player_id=str(pid),minutes_played='90'))
                shots.append(dict(match_id=mid,shot_index=str(pid),minute='30',is_home=str(pid==h),
                    outcome='goal' if pid==h else 'miss',situation='regular',xg='.2',
                    player_id=str(pid),start_x='85',start_y='50'))
        batches={'players':[dict(player_id=str(p['id']),player_code=str(p['code']),position='Forward') for p in players],
                 1:{'matches':matches,'shots':shots,'appearances':apps}}
        return doc,boot,fixtures,batches

    def test_score_reconciliation_and_real_locations(self):
        args=self.data()
        reports,blocked,maps=build_archive_reports(*args)
        rows=reports['GAME_STATE']['rows']
        self.assertAlmostEqual(rows[0]['winning'],200/3)
        self.assertAlmostEqual(rows[0]['drawing'],100/3)
        self.assertEqual(maps[1]['bins'],[[8,3,1]])
        self.assertIn('OPPONENT_EXPLOIT',blocked)
        self.assertEqual(reports['GAME_STATE']['verified_fixture_count'],2)

    def test_goal_timeline_mismatch_blocks_state(self):
        args=self.data();args[3][1]['shots'][0]['outcome']='miss'
        reports,blocked,_=build_archive_reports(*args)
        self.assertNotIn('GAME_STATE',reports)
        self.assertIn('GAME_STATE',blocked)

    def test_fixture_identity_and_player_code_mismatch(self):
        args=self.data();args[3][1]['matches'][0]['home_score']='2'
        with self.assertRaises(ValueError):build_archive_reports(*args)
        args=self.data();args[3]['players'][0]['player_code']='999'
        with self.assertRaises(ValueError):build_archive_reports(*args)

    def test_partial_round_rejected(self):
        args=self.data();args[2][0]['finished']=False
        with self.assertRaises(ValueError):build_archive_reports(*args)

    def test_provisional_observed_round_uses_exact_completed_fixtures(self):
        doc,boot,fixtures,batches=self.data()
        fixtures[0]['finished']=False
        fixtures[0]['finished_provisional']=True
        period={'target_gameweek':2,'gameweek':1,'provisional':True,'fixtures':fixtures}
        reports,_,_=build_archive_reports(doc,boot,fixtures,batches,observed_period=period)
        self.assertEqual(reports['GAME_STATE']['verified_fixture_count'],2)
        self.assertTrue(reports['GAME_STATE']['observed_period']['provisional'])
        self.assertNotIn('settled_gameweeks',reports['GAME_STATE'])
        batches[1]['shots']=[r for r in batches[1]['shots'] if r['match_id']!='1']
        with self.assertRaisesRegex(ValueError,'Incomplete verified shot or appearance coverage'):
            build_archive_reports(doc,boot,fixtures,batches,observed_period=period)

    def test_provider_naive_utc_matches_only_exact_official_kickoff(self):
        args=self.data()
        for row in args[3][1]['matches']:
            row['kickoff_time']=row['kickoff_time'].replace('+00:00','')
        reports,_,_=build_archive_reports(*args)
        self.assertEqual(reports['GAME_STATE']['verified_fixture_count'],2)
        args[3][1]['matches'][0]['kickoff_time']='2026-08-10T16:00:00'
        with self.assertRaises(ValueError):
            build_archive_reports(*args)
