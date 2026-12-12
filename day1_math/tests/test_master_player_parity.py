from pathlib import Path
import math
import unittest
import numpy as np

from day1_math.adapters.day3_player_forecast import forecast_from_history
from day1_math.adapters.day3_bps import FIELDS

NOTEBOOK=Path(__file__).resolve().parents[1]/"legacy_benchmarks/v1/notebooks/DAY3_source.ipynb"


class TestMasterPlayerParity(unittest.TestCase):
    def test_observations_to_remaining_fixture_predictions(self):
        roster, roles, matches, gameweeks, defcon = [], [], [], [], []
        for tid in (1,2):
            for i,pos in enumerate(("GK","DEF","MID","FWD"),1):
                pid=tid*10+i
                roster.append(dict(player_id=pid,player_code=pid,team_id=tid,position=pos,
                    player_name=f"Player {pid}",team_name=f"Team {tid}",price=5.,
                    ownership_percent=10.,status="a",chance_of_playing_next_round=100,
                    starts=2,minutes=180,penalties_order=1 if pos=="FWD" else None))
                for gw,day in ((13,1),(14,5)):
                    date=f"2026-12-{day:02}T15:00:00+00:00"
                    roles.append(dict(player_code=pid,match_date=date,minutes_played=90,is_starting=True))
                    matches.append(dict(player_code=pid,match_date=date,season_label="2026-27",
                        gameweek=gw,historical_position=pos,minutes_played=90,xg=.3 if pos!="GK" else 0.,
                        xa=.2,penalty_xg=0.,saves=3. if pos=="GK" else 0.))
                    stats=dict.fromkeys(FIELDS,0)
                    stats.update(minutes=90,bps=20,goals_scored=int(pos=="FWD"),assists=int(pos=="MID"))
                    gameweeks.append(dict(player_code=pid,season_label="2026-27",gameweek=gw,
                        historical_position=pos,season_team_code=tid,expected_assists=.2,**stats))
                    defcon.append(dict(player_id=pid,player_code=pid,event=gw,
                        defcon_minutes=90,defcon_contributions=10 if pos=="DEF" else 4,
                        defcon_appearances=1,defcon_hits=int(pos=="DEF")))
        goals=[dict(fixture_id=fid,gameweek=gw,home_team_id=1,away_team_id=2,
            model_lambda_home=1.,model_lambda_home_nonpenalty=1.,model_lambda_home_penalty=0.,
            model_lambda_away=1.,model_lambda_away_nonpenalty=1.,model_lambda_away_penalty=0.,
            model_confidence=1.,forecast_timestamp="2026-12-09T00:00:00+00:00",
            kickoff_time=when,is_pre_deadline_data=True)
            for fid,gw,when in ((98,15,"2026-12-12T15:00:00+00:00"),(99,38,"2027-05-23T15:00:00+00:00"))]
        teams=dict(team_strength={t:dict(completed_matches=2) for t in (1,2)},team_goals=goals,
                   team_probabilities=[dict(fixture_id=f["fixture_id"],home_clean_sheet_probability=math.exp(-1),
                           away_clean_sheet_probability=math.exp(-1)) for f in goals])
        args=dict(team_forecast=teams,team_codes={1:1,2:2},notebook=NOTEBOOK,
                  players=roster,role_rows=roles,match_rows=matches,gameweek_rows=gameweeks,
                  defcon_rows=defcon,previous_season="2025-26",current_season="2026-27",
                  settled_gameweeks=[13,14],target_gameweek=15,as_of="2026-12-09T00:00:00+00:00")
        import pandas as pd
        # Identical frozen observations; compare the current master-selected
        # numerical source with the original pinned public notebook closure.
        a, aw = forecast_from_history(**dict(args, notebook=None, include_return_distributions=False))
        b, bw = forecast_from_history(**dict(args, include_return_distributions=False))
        pd.testing.assert_frame_equal(a, b, check_exact=True)
        pd.testing.assert_frame_equal(aw, bw, check_exact=True)
        self.assertEqual(set(a.model_version), {"VORTEX-V3-LIVE-ROLE-VERIFIED-DEFCON"})
        fixtures,weeks=forecast_from_history(**args)
        self.assertEqual(len(fixtures),16)
        self.assertEqual(len(weeks),16)
        self.assertEqual(set(weeks.gameweek),{15,38})
        self.assertTrue(np.isfinite(fixtures.fixture_expected_points).all())
        self.assertTrue(np.isfinite(fixtures.return_mc_mean).all())
        np.testing.assert_allclose(fixtures.expected_minutes.to_numpy(),90.,rtol=0.,atol=1e-10)
        self.assertTrue(fixtures.loc[fixtures.position.eq("DEF"),"defcon_probability"].gt(0).all())
        changed=[dict(r,chance_of_playing_next_round=0) if r["player_id"]==12 else r for r in roster]
        revised,_=forecast_from_history(**dict(args,players=changed))
        self.assertTrue(revised.loc[revised.player_id.eq(12),"expected_minutes"].eq(0).all())
