"""Stage 4 research invariants; synthetic results are not empirical evidence."""
import copy
import math
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from fpl_fdr.config import load
from fpl_fdr.strength_research import VARIANTS, eligible_inner, poisson_loss, run, select_variant


class StrengthResearchTests(unittest.TestCase):
    def setUp(self):
        self.config=load()
        self.start=datetime(2026,8,1,10,tzinfo=timezone.utc)

    def rows(self,n=4):
        rows=[]
        for i in range(n):
            cutoff=self.start+timedelta(days=7*i)
            rows.append({'fixture_id':i+1,'gameweek':i+1,'cutoff':cutoff.isoformat(),
                         'kickoff':(cutoff+timedelta(hours=4)).isoformat(),
                         'home_team_id':1,'away_team_id':2,'home_goals':i%3,'away_goals':1,
                         'baseline_home_xg':1.4,'baseline_away_xg':1.1})
        return rows

    def test_future_labels_not_used_for_selection(self):
        row=self.rows(1)[0]
        row['variants']={name:{'home_xg':1.,'away_xg':1.} for name in VARIANTS}
        self.assertEqual(eligible_inner([row],self.start+timedelta(hours=5),3),[])
        self.assertEqual(select_variant([row],self.start+timedelta(days=2),3)[0],'fixed_challenger')
        with self.assertRaises(ValueError):
            eligible_inner([row],self.start+timedelta(days=2),3,strict=True)
        row['outcome_available_at_utc']=(self.start+timedelta(days=3)).isoformat()
        self.assertEqual(eligible_inner([row],self.start+timedelta(days=2),3,strict=True),[])

    def test_nested_selection_uses_only_available_inner_labels(self):
        rows=self.rows(4)
        for row in rows:
            row['home_goals']=row['away_goals']=2
            row['variants']={name:{'home_xg':.4,'away_xg':.4} for name in VARIANTS}
            row['variants']['faster_decay']={'home_xg':2.,'away_xg':2.}
        with patch('fpl_fdr.strength_research.MIN_INNER_FIXTURES',3):
            choice,n,_=select_variant(rows,self.start+timedelta(days=21),3)
        self.assertEqual((choice,n),('faster_decay',3))

    def test_research_walk_forward_finite_and_never_promotes(self):
        rows=self.rows()
        result=run([],rows,[1,2],'2026-2027',self.config)
        self.assertEqual(result['fixtures'],4)
        self.assertFalse(result['production_promotion_allowed'])
        self.assertFalse(result['independent_confirmation'])
        self.assertEqual([d['inner_fixtures'] for d in result['decisions']],[0,1,2,3])
        self.assertEqual(set(result['fixed_variant_metrics']),set(VARIANTS))
        self.assertTrue(math.isfinite(result['nested_candidate']['goals_rmse']))
        changed=copy.deepcopy(rows)
        changed[-1]['home_goals']=9
        other=run([],changed,[1,2],'2026-2027',self.config)
        self.assertEqual(result['decisions'],other['decisions'])
        self.assertEqual([r['variants'] for r in result['rows']],[r['variants'] for r in other['rows']])
        with self.assertRaises(ValueError):
            run([],rows+rows[:1],[1,2],'2026-2027',self.config)
        with self.assertRaises(ValueError):
            run([],rows,[1,2],'2026-2027',self.config,strict=True)

    def test_poisson_loss_sane(self):
        self.assertLess(poisson_loss(2,2),poisson_loss(2,.4))
        with self.assertRaises(ValueError):
            poisson_loss(1,0)


if __name__=='__main__':
    unittest.main()
