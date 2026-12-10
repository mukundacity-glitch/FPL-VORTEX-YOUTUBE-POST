import unittest
from day1_math.adapters.day3_team_odds import project,replay


class Phase4Odds(unittest.TestCase):
    def test_symmetry_tail_and_clipping(self):
        p=project(3,3)
        self.assertAlmostEqual(p["home_win_probability"],p["away_win_probability"])
        self.assertAlmostEqual(2*p["home_win_probability"]+p["draw_probability"],1)
        self.assertLess(p["poisson_matrix_covered_mass_0_to_8"],.995)
        p=project(3.2,.4)
        self.assertEqual((p['attack_fdr_home'],p['attack_fdr_away'],p['defence_fdr_home']),(1,5,1))
        self.assertEqual((p['attack_fdr_home_colour_band'],p['attack_fdr_away_colour_band']),('Green','Red'))
        for bad in (0,float("nan"),-1,True):
            with self.assertRaises(ValueError): project(bad,1)

    def test_replay_refuses_missing_or_swapped_inputs(self):
        with self.assertRaises(ValueError):replay([{'fixture_id':1}],[{'fixture_id':2}],[{'fixture_id':1}])
        with self.assertRaises(ValueError):replay([{'fixture_id':1}]*2,[],[])
