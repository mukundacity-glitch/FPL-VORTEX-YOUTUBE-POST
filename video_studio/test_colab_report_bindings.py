import unittest
from pathlib import Path
from video_studio.colab_report_bindings import build_colab_observations


class ColabReportBindingTests(unittest.TestCase):
    def edition(self):
        return {'period':{'target_gameweek':16,'gameweek':15,'provisional':True,
                          'retrieved_utc':'2026-12-15T02:00:00+00:00'},
                'reports':{
                    'TEAM_STATS':{'rows':[dict(team_id=1,team='Brighton',mp=15,
                        pts_per_game=59.13,goals_per_game=1.5,xg_per_game=1.6,cs=4,
                        cs_pct=400/15,dc_hits_per_game=1.2,fixtures=[])]},
                    'xG':{'rows':[dict(player_id=1,expected_goals_per90=.77,goals_per90=.6,
                                     expected_assists_per90=.2,points_per90=6,average_minutes=90)]},
                    'DEFCON':{'rows':[dict(player_id=2,defcon_threshold_hits=11,
                                         defcon_hit_rate_pct=100*11/15,matches_played=15)]},
                    'OWNERSHIP':{'rows':[dict(player_id=1,ownership_pct=77.9,price=14.2,
                                            transfers_in=120,transfers_out=100,net_transfers=20),
                                         dict(player_id=2,ownership_pct=5.,price=5.,
                                            transfers_in=20,transfers_out=150,net_transfers=-130)]}},
                'season_player_observations':[dict(player_id=2,defcon_threshold_frequency=11/15)]}

    def test_original_metrics_and_provisional_cutoff(self):
        reports,obs=build_colab_observations({},[],target_gameweek=16,cache_dir=Path('.'),
            fetch=lambda _:None,build=lambda *a,**kw:self.edition())
        self.assertEqual(reports['TEAM_STATS']['rows'][0]['fpl_points_per_match'],59.13)
        self.assertEqual(reports['TEAM_STATS']['rows'][0]['clean_sheets'],4)
        self.assertEqual(reports['xG']['rows'][0]['expected_goals_per90'],.77)
        self.assertEqual(reports['DEFCON']['rows'][0]['defcon_threshold_hits'],11)
        self.assertAlmostEqual(obs[2]['defcon_hit_pct'],100*11/15)
        self.assertEqual(reports['OWNERSHIP']['transfer_out_rows'][0]['net_transfers'],-130)
        self.assertEqual(reports['TEAM_STATS']['observed_period']['gameweek'],15)
        self.assertTrue(reports['TEAM_STATS']['observed_period']['provisional'])

    def test_no_silent_older_cutoff(self):
        data=self.edition();data['period']['gameweek']=14
        with self.assertRaisesRegex(ValueError,'previous Gameweek'):
            build_colab_observations({},[],target_gameweek=16,cache_dir=Path('.'),
                fetch=lambda _:None,build=lambda *a,**kw:data)

    def test_fetch_paths_normalized(self):
        seen=[]
        def build(*args,**kwargs):
            kwargs['fetch']('/event/15/live/')
            return self.edition()
        build_colab_observations({},[],target_gameweek=16,cache_dir=Path('.'),
                                 fetch=seen.append,build=build)
        self.assertEqual(seen,['event/15/live/'])
