import unittest
from math import hypot
from day1_math.adapters.day3_team_goal_components import project,team_uncertainty


class Components(unittest.TestCase):
    def test_nonpenalty_and_opponent_defence(self):
        row={}
        for side in ('home','away'):
            row.update({f'league_{side}_nonpenalty_baseline':1.,f'league_{side}_penalty_baseline':0.,
                        f'{side}_attack_strength':1.,f'{side}_defensive_weakness':1.,f'context_{side}_multiplier':1.,
                        f'{side}_penalty_attack_signal':1.,f'{side}_penalty_defence_signal':1.,
                        f'context_{side}_penalty_multiplier':1.})
        row['away_defensive_weakness']=2.; row['league_away_penalty_baseline']=.2
        out=project(row,fixture_uncertainty=0.)
        self.assertEqual((out['model_lambda_home'],out['model_lambda_away'],out['model_confidence']),(2.,1.2,1.))
        row['away_defensive_weakness']=float('nan')
        with self.assertRaises(ValueError):project(row,fixture_uncertainty=0.)

    def test_structural_uncertainty_prior_current_and_fallback(self):
        args=dict(prior_weight=.25,current_season_weight=.75,prior_uncertainty=.6,
                  recency_effective_sample_size=None,completed_matches=9)
        self.assertAlmostEqual(team_uncertainty(**args),hypot(.15,.25))
        self.assertAlmostEqual(team_uncertainty(**{**args,'current_season_weight':0,'recency_effective_sample_size':None}),.15)
