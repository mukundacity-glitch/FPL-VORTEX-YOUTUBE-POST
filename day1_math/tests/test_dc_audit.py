from datetime import date
from math import exp
import unittest
import numpy as np
from scipy.stats import poisson

from day1_math.team_math.dc_audit import fit, probabilities, factors, score_probability
from day1_math.team_math.market_validation import multiplicative_devig


class DixonColesAudit(unittest.TestCase):
    def test_exact_marginals_and_probabilities(self):
        h,a,rho=3.3,1.1,-.1
        prob,cs,_=probabilities(h,a,rho)
        rng=np.arange(80)
        x,y=np.meshgrid(rng,rng,indexing="ij")
        m=np.outer(poisson.pmf(rng,h),poisson.pmf(rng,a))*factors(h,a,rho,x,y)
        self.assertAlmostEqual(float(m.sum()),1)
        self.assertAlmostEqual(float(np.sum(m*x)),h)
        self.assertAlmostEqual(float(np.sum(m*y)),a)
        self.assertAlmostEqual(cs[0],exp(-a))
        self.assertAlmostEqual(cs[1],exp(-h))
        np.testing.assert_allclose(prob,[m[x>y].sum(),m[x==y].sum(),m[x<y].sum()],atol=1e-11)
        self.assertAlmostEqual(score_probability(h,a,rho,0,0),m[0,0])

    def test_feasible_slopes(self):
        p,_,rho=probabilities(7,9,5)
        self.assertLess(rho,1/(7*9))
        self.assertGreaterEqual(min(p),0)
        self.assertAlmostEqual(sum(p),1)

    def test_centered_fit_excludes_same_day_and_uses_prior_season(self):
        rows=[dict(home_club_id="a" if i%2 else "b",away_club_id="b" if i%2 else "a",
                   home_goals=1+i%3,away_goals=i%2,date_local=f"2025-05-{1+i%25:02}")
              for i in range(120)]
        cfg=dict(half_life_days=120,penalty=12,complexity="venue",
                 previous_clubs=dict(current={"a","b","c"},prior={"a","b"}))
        batch=[dict(home_club_id="a",away_club_id="c",home_goals=10,away_goals=7,date_local="2025-08-01")]
        f,r,meta=fit(rows+batch,date(2025,8,1),{"a","b","c"},**cfg)
        g,s,_=fit(rows,date(2025,8,1),{"a","b","c"},**cfg)
        np.testing.assert_array_equal(f(batch),g(batch))
        self.assertEqual(r,s)
        self.assertEqual(meta["fit_rows"],120)
        self.assertLess(meta["block_center_max"],1e-12)
        self.assertEqual(meta["promoted_prior"],["c"])

    def test_incomplete_integer_and_asian_market_rejected(self):
        m=dict(fixture_id="123", provider="example",bookmaker="test",market="totals",line=2.5,
               quoted_at="2026-12-08T12:04:00Z",
               prices=[dict(outcome="Over",decimal_odds=1.9),dict(outcome="Under",decimal_odds=1.95)])
        check=lambda row:multiplicative_devig(row,home="A",away="B",observed_at="2026-12-08T12:10:00Z")
        result=check(m)
        self.assertAlmostEqual(sum(result["probabilities"].values()),1)
        for bad in (dict(m,line=2),dict(m,line=2.25),dict(m,market="spreads"),
                    dict(m,prices=m["prices"][:1]),dict(m,quoted_at="2026-12-08T11:00:00Z")):
            with self.assertRaises(ValueError):
                check(bad)
