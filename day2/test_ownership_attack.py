import ast
from pathlib import Path
import unittest
from datetime import datetime, timezone
from types import SimpleNamespace
from day2.ownership_attack import build_market, narrate, packet, render, select

NOW = datetime(2026, 12, 14, 12, tzinfo=timezone.utc)


def fixture():
    players = [dict(id=i, web_name=f"Player {i}", first_name="Player", second_name=str(i), team=1,
                    element_type=2, now_cost=45, transfers_in_event=100-i, transfers_out_event=i,
                    can_transact=True, price_change_calibrating=False, price_change_percent=-i,
                    price_change_projections=[dict(offset=0, projected_percent=-i, likelihood=-min(i,5))])
               for i in range(1, 8)]
    teams = [dict(id=1, name="Home", short_name="HOM"), dict(id=2, name="Away", short_name="AWA")]
    data = dict(elements=players, teams=teams, events=[dict(id=16, is_next=True, deadline_time="2026-12-19T11:00:00Z")],
                game_config=dict(settings=dict(price_change_deadlines=["2026-12-15T00:00:00Z"]),
                                 status=dict(price_change_last_updated="2026-12-14T11:58:00Z")))
    fixtures = [dict(id=1,event=16,team_h=1,team_a=2), dict(id=2,event=17,team_h=2,team_a=1)]
    forecasts = {i: SimpleNamespace(total=lambda weeks: 4.6 if weeks==1 else 99,
                                     next_fixture_count=1) for i in range(1,8)}
    return data, fixtures, forecasts


class MarketTests(unittest.TestCase):
    def test_real_fields_not_fake_likelihood_or_multigameweek_points(self):
        data, fixtures, forecasts = fixture()
        m = build_market(data, fixtures, forecasts, 16, now=NOW)
        self.assertEqual([[p["id"] for p in m["actions"][k]] for k in ("BUY","SELL","HOLD")],
                         [[1,2,3],[7,6,5],[7,6,5]])
        self.assertEqual(m["actions"]["BUY"][0]["fixtures"], [("Away","home")])
        self.assertEqual(m["actions"]["BUY"][0]["xpts"], 4.6)
        self.assertEqual(m["actions"]["HOLD"][0]["signal"], "↓ 5/5")
        forecasts[1].next_fixture_count = 2
        self.assertIsNone(build_market(data, fixtures, forecasts, 16, now=NOW)["actions"]["BUY"][0]["xpts"])

    def test_stale_price_and_wrong_next_gameweek_fail_closed(self):
        data, fixtures, forecasts = fixture()
        data["game_config"]["status"]["price_change_last_updated"] = "2026-12-13T11:58:00Z"
        self.assertEqual(build_market(data, fixtures, forecasts, 16, now=NOW)["actions"]["HOLD"], [])
        self.assertFalse(any(build_market(data, fixtures, forecasts, 17, now=NOW)["actions"].values()))

    def test_script_and_html_use_unique_featured_players_only(self):
        market = build_market(*fixture(), 16, now=NOW)
        b = packet(market=market, protect=[], strict=[], eo_status="No verified EO", target=16,
                   footer="TOP 1K MOVE", exposure_label="OWNERSHIP")
        speech, cues = narrate(b)
        self.assertEqual(len(cues), 6)
        self.assertIn("Home to Away; 4.60 projected points", speech)
        self.assertNotIn("99", speech)
        html = render(b, [5,10,15,20,25,30], 35, lambda _: {}, "", "", "")
        self.assertEqual(html.count('class="row"'), 9)
        self.assertEqual(html.count('class="feature"'), 6)
        self.assertIn("No verified EO", html)
        self.assertNotIn("MODEL EO", html)

    def test_animation_targets_the_featured_category_when_a_player_repeats(self):
        market = build_market(*fixture(), 16, now=NOW)
        b = packet(market=market, protect=[], strict=[], eo_status="No verified EO", target=16,
                   footer="", exposure_label="OWNERSHIP")
        featured = next(p for p in b["featured"] if p["id"] == 7)
        self.assertEqual(featured["feature_group"], "SELL")
        html = render(b, [4, 9, 14, 19, 24, 29], 35, lambda _: {}, "", "", "")
        self.assertIn('class="row" data-group="SELL" data-player="7"', html)
        self.assertIn('class="row" data-group="HOLD" data-player="7"', html)
        self.assertIn('class="feature" data-group="SELL" data-player="7"', html)
        self.assertNotIn('class="feature" data-group="HOLD" data-player="7"', html)

    def test_notebook_patch_has_one_definition(self):
        module = Path(__file__).with_name("ownership_attack.py")
        symbols = [x.name for x in ast.parse(module.read_text(encoding="utf-8")).body
                   if isinstance(x, ast.FunctionDef)]
        self.assertEqual(symbols.count("patch_cells"), 1)

    def test_strict_eo_boundary_and_minute_reliability(self):
        rows = [dict(id=i, start_probability=85, fixture_fdr=3, expected_points=4.5,
                     availability_status="A", availability_pct=100,
                     projected_xg=.2,projected_xa=.1) for i in range(1,5)]
        rows[1]["fixture_fdr"] = 2.5
        kw = dict(safe_eo=True, eo_by_id={i:{"eo_top_1k":eo} for i,eo in enumerate((5,7,4.999,6),1)},
                  protected_ids=set(), events=[dict(id=i,finished=True,data_checked=True) for i in range(1,8)],
                  target=9,fetch=lambda _:{'elements':[
                      dict(id=i,stats=dict(minutes=(74 if i==4 else 75),starts=1,defensive_contribution=7))
                      for i in range(1,5)]})
        verified,_ = select(rows,**kw)
        self.assertEqual([p["id"] for p in verified],[2,1])
        self.assertEqual(select(rows,**dict(kw,safe_eo=False))[0],[])
