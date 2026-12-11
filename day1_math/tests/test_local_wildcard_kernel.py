# Four upstream kernel tests; live-wrapper test is not ported until live integration exists.
# Upstream blob: 80b0c1a0122fdd51aed0c2331aa27570a76b3904
from itertools import combinations
from pathlib import Path
from collections import Counter
import unittest

from day1_math.adapters.original_wildcard_acquisition import run_wildcard

ROOT=Path(__file__).resolve().parents[1]


class WildcardAcquisition(unittest.TestCase):
    """Designed, not historical: one inferior defender competes for a squad slot."""
    def setUp(self):
        pos=[1]*2+[2]*6+[3]*5+[4]*3
        self.weeks=list(range(15,21))
        self.p=[dict(id=i, team=1+i%7, element_type=position, now_cost=50, status="a", web_name=f"p{i}")
                for i,position in enumerate(pos,1)]
        self.t=[dict(id=i,short_name=f"t{i}",name=f"Team {i}") for i in range(1,8)]
        self.m=[dict(player_id=p["id"],p_start=.95,expected_minutes=85) for p in self.p]
        self.w=[dict(player_id=p["id"],gameweek=g,fixture_count=1,
                     gameweek_expected_points=(0.001 if p["id"]==3 else 1.2+p["id"]/10+(0.41 if (p["id"]+g)%3==0 else 0)))
                for p in self.p for g in self.weeks]

    def run_model(self,weekly=None,budget=750):
        return run_wildcard(ROOT,self.p,self.t,[],self.weeks,budget_tenths=budget,models=self.m,
                            weekly_models=self.w if weekly is None else weekly,completed_gameweeks=14,solver_seconds=10)

    def test_original_acquisition_against_exhaustive_legal_lineups(self):
        r=self.run_model()
        self.assertEqual(r["version"],"wildcard-slide3-multiweek-milp-v2")
        self.assertEqual({p["id"] for p in r["squad"]},set(range(1,17))-{3})
        self.assertEqual((r["total_cost"],r["bank"]),(75.0,0.0))
        for week in r["gameweek_plans"]:
            pts={row["player_id"]:row["gameweek_expected_points"] for row in self.w if row["gameweek"]==week["gameweek"]}
            best=-1
            for xi in combinations(r["squad"],11):
                roles=Counter(p["position"] for p in xi)
                if roles["GK"]==1 and roles["DEF"]>=3 and roles["MID"]>=2 and roles["FWD"]>=1:
                    values=[pts[p["id"]] for p in xi]; best=max(best,sum(values)+max(values))
            self.assertAlmostEqual(week["captain_adjusted_xpts"],best)
        self.assertFalse(r["data_health"]["candidate_filter_applied"])

    def test_missing_week_duplicate_and_unaffordable_fail_without_fallback(self):
        for batch in (self.w[:-1]+self.w[:1], [row for row in self.w if row["gameweek"]!=20]):
            with self.assertRaises(ValueError):
                self.run_model(batch)
        with self.assertRaises(ValueError):
            self.run_model(budget=749)

    def test_ten_weeks_and_budgets_above_102_change_acquisition(self):
        self.weeks = list(range(15, 25))
        # 15 base slots cost £102m. Swapping in the premium defender
        # costs £2.9m extra; all other prices and roles are identical.
        for p in self.p:
            p["now_cost"] = 97 if p["id"] == 3 else 68
        self.w = [
            dict(player_id=p["id"], gameweek=g, fixture_count=1,
                 gameweek_expected_points=(
                     (0.1 if g < 21 else 20.0) if p["id"] == 3 else 3 + p["id"]/100))
            for p in self.p for g in self.weeks
        ]
        smaller = self.run_model(budget=1020)
        larger = self.run_model(budget=1049)
        self.assertNotIn(3, {p["id"] for p in smaller["squad"]})
        self.assertIn(3, {p["id"] for p in larger["squad"]})
        self.assertAlmostEqual(larger["total_cost"], 104.9)
        self.assertEqual(larger["budget"], 104.9)
        self.assertEqual([p["gameweek"] for p in larger["gameweek_plans"]], self.weeks)
        self.assertEqual(larger["gameweek_plans"][-1]["captain_id"], 3)
        self.assertEqual(larger["data_health"]["gameweek_weights"],
                         [1, .94, .88, .82, .76, .70, .64, .58, .52, .46])
        self.assertEqual(smaller["data_health"]["solver_gap"], 0)
        self.assertEqual(larger["data_health"]["solver_gap"], 0)
        self.assertEqual(self.run_model(budget=1100)["budget"], 110.0)
        # Independently demonstrate that the same budget on a six-week
        # objective cannot see the defender's late-horizon advantage.
        self.weeks = self.weeks[:6]
        shorter = self.run_model(weekly=[w for w in self.w if w["gameweek"] in self.weeks], budget=1049)
        self.assertNotIn(3, {p["id"] for p in shorter["squad"]})

    def test_season_end_and_invalid_horizons(self):
        self.weeks = [38]
        self.w = [dict(w, gameweek=38) for w in self.w if w["gameweek"] == 15]
        self.assertEqual(self.run_model()["analysis_gws"], [38])
        for weeks in ([38, 39], [15, 17], [], list(range(15, 26))):
            self.weeks = weeks
            with self.assertRaisesRegex(ValueError, "consecutive gameweeks"):
                self.run_model()
