import unittest
import numpy as np
from fpl_fdr.config import load
from fpl_fdr.probabilities import summary
from fpl_fdr.distribution_research import matrix, mixture, log_score, simulations, evaluate


class DistributionResearchTests(unittest.TestCase):
    def setUp(self):self.c=load()['probability']

    def test_joint_mass_margins_and_covariance(self):
        for kind,k in [('poisson',None),('independent_gamma',10),('shared_gamma',10)]:
            m=matrix(1.6,1.1,kind,self.c,k)
            s=summary(m)
            self.assertAlmostEqual(m.sum(),1)
            self.assertAlmostEqual(s['home_xg'],1.6,places=6)
            self.assertAlmostEqual(s['away_xg'],1.1,places=6)
            self.assertAlmostEqual(s['home_win']+s['away_win']+s['draw'],1)
            self.assertAlmostEqual(s['home_expected_points'],3*s['home_win']+s['draw'])
        a=matrix(1.6,1.1,'independent_gamma',self.c,10)
        b=matrix(1.6,1.1,'shared_gamma',self.c,10)
        for m,target in [(a,0),(b,1.6*1.1/10)]:
            g=np.arange(len(m));cov=float((m*g[:,None]*g[None,:]).sum()-summary(m)['home_xg']*summary(m)['away_xg'])
            self.assertAlmostEqual(cov,target,places=6)

    def test_mixture_and_simulation_reproducible(self):
        a=matrix(1.4,.8,'poisson',self.c)
        b=matrix(1.4,.8,'shared_gamma',self.c,10)
        c=mixture([a,b],[.6,.4])
        self.assertAlmostEqual(summary(c)['home_cs'],.6*summary(a)['home_cs']+.4*summary(b)['home_cs'])
        x=simulations(c,20000,42)
        self.assertEqual(x,simulations(c,20000,42))
        self.assertAlmostEqual(x['home_goal_mean'],1.4,delta=.06)
        self.assertAlmostEqual(x['home_win']+x['draw']+x['away_win'],1)
        self.assertGreater(log_score(c,0,0),0)
        with self.assertRaises(ValueError):mixture([a,b],[1.1,-.1])
        with self.assertRaises(ValueError):matrix(1,1,'shared_gamma',self.c,0)

    def test_chronological_ensemble_does_not_learn_from_current_result(self):
        from datetime import datetime,timedelta,timezone
        import copy
        start=datetime(2026,8,1,tzinfo=timezone.utc)
        rows=[]
        for i in range(4):
            cutoff=start+timedelta(days=7*i)
            rows.append({'fixture_id':i+1,'gameweek':i+1,'cutoff':cutoff.isoformat(),
                         'kickoff':(cutoff+timedelta(hours=4)).isoformat(),
                         'baseline_home_xg':1.5,'baseline_away_xg':1.,
                         'home_goals':i%3,'away_goals':1})
        first=evaluate(rows,load())
        modified=copy.deepcopy(rows);modified[-1]['home_goals']=7
        second=evaluate(modified,load())
        self.assertEqual(first['decisions'],second['decisions'])
        self.assertFalse(first['production_promotion_allowed'])
        self.assertEqual(first['fixtures'],4)
        self.assertEqual([r['inner_fixtures'] for r in first['decisions']],[0,1,2,3])


if __name__=='__main__':unittest.main()
