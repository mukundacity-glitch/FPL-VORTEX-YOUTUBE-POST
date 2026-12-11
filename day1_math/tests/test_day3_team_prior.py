import copy
from datetime import datetime, timedelta, timezone
import unittest

from day1_math.adapters.day3_team_prior import roster_context, compute


class TestTeamPrior(unittest.TestCase):
    def setUp(self):
        self.teams=[dict(id=i,name=f"Club {i}",short_name=f"C{i}") for i in range(1,21)]
        self.cut="2026-12-09T00:00:00Z"
        self.ctx=roster_context(self.teams,self.teams,self.cut)
        # Full permuted home-and-away league with symmetric venue-dependent xG.
        self.rows=[]
        for i in range(20):
            for j in range(20):
                if i==j: continue
                dr=(datetime(2025,1,1,tzinfo=timezone.utc)+timedelta(hours=i*20+j)).isoformat()
                for team,opp,v,a,b in [(i,j,'H',1.6,1.2),(j,i,'A',1.2,1.6)]:
                    self.rows.append(dict(season='prior',match_date=dr,team_id=team+1,opponent_id=opp+1,venue=v,
                        npxg_for=a,npxga=b,big_chances_for=1.,big_chances_against=1.,set_piece_xg_for=.2,set_piece_xg_against=.2,
                        penalty_xg_for=.08,penalty_xg_against=.08,red_card_minutes_for=0.,red_card_minutes_against=0.))
    def calc(self,rows):
        return compute(rows,self.ctx,previous_season='prior',current_season='now',as_of=self.cut,injuries=[],suspensions=[])
    def test_analytical_symmetric_league_priors_and_inseason(self):
        pair=[dict(r,season='now',match_date='2026-11-01T00:00:00Z') for r in self.rows[:2]]
        prior,signals,base=self.calc(self.rows+pair)
        self.assertEqual(len(prior),20)
        self.assertAlmostEqual(base['league_home_npxg'],1.6)
        self.assertAlmostEqual(base['league_away_npxg'],1.2)
        for row in prior.to_dict('records'):
            for k in ('prior_attack_home','prior_defence_home','prior_attack_away','prior_defence_away'):
                self.assertAlmostEqual(row[k],1.,places=12)
        self.assertEqual(signals['sample_size'].sum(),2)
    def test_missing_and_future_evidence(self):
        with self.assertRaisesRegex(ValueError,'reciprocal'): self.calc(self.rows[1:])
        with self.assertRaisesRegex(ValueError,'future'): self.calc([dict(self.rows[0],match_date='2030-01-01T00:00:00+00:00'),*self.rows[1:]])
    def test_cross_season_rosters_not_ids(self):
        previous=copy.deepcopy(self.teams)
        for team in previous:
            team['id']=21-team['id']
        for team in previous[-3:]:team['name']='Former '+team['name']
        c=roster_context(self.teams,previous,self.cut)
        self.assertEqual([t['team_id'] for t in c if t['promoted_team']],[18,19,20])
        with self.assertRaises(ValueError):roster_context(self.teams,previous[:17],self.cut)

    def test_team_forecast_calculates_all_remaining_weeks(self):
        import math
        from day1_math.adapters.day3_team_forecast import calculate_team_forecasts
        pair=[dict(r,season='now',match_date='2026-11-01T00:00:00Z') for r in self.rows[:2]]
        fixtures=[dict(id=gw,event=gw,team_h=1,team_a=2,
                       kickoff_time=(datetime(2026,12,12,tzinfo=timezone.utc)+timedelta(days=7*(gw-15))).isoformat(),
                       started=False,finished=False) for gw in range(15,39)]
        pending=dict(id=99,event=None,team_h=1,team_a=2,kickoff_time=None,started=False,finished=False)
        args=dict(match_rows=self.rows+pair,context_rows=self.ctx,previous_season='prior',
                  current_season='now',as_of=self.cut,injuries=[],suspensions=[],
                  fixtures=fixtures+[pending],target_gameweek=15)
        forecasts=calculate_team_forecasts(**args)
        self.assertEqual(len(forecasts['team_goals']),24)
        self.assertEqual(forecasts['team_goals'][-1]['gameweek'],38)
        self.assertEqual(forecasts['pending_fixtures'],[pending])
        self.assertAlmostEqual(forecasts['team_strength'][1]['current_season_weight'],1/9)
        for row in forecasts['team_probabilities']:
            self.assertAlmostEqual(row['home_clean_sheet_probability'],math.exp(-row['model_lambda_away']))
            self.assertAlmostEqual(row['home_win_probability']+row['away_win_probability']+row['draw_probability'],1.)
            self.assertTrue(1<=row['attack_fdr_home']<=5)
            self.assertTrue(1<=row['defence_fdr_home']<=5)
        updated=copy.deepcopy(self.ctx)
        updated[0]['squad_arrivals_attack_delta']=.10
        revised=calculate_team_forecasts(**dict(args,context_rows=updated))
        self.assertGreater(revised['team_goals'][0]['model_lambda_home'],forecasts['team_goals'][0]['model_lambda_home'])
        self.assertEqual(forecasts['team_strength'][1]['completed_matches'],1)
