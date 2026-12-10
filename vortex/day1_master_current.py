"""Map a freshly computed MY-FPL-DATA edition to the existing Day 1 renderer.

No model fitting, local xPts, minutes, FDR or squad selection. The protected
notebook's presentation cells and existing Value Board receive their original
contracts. The only forecast source is the current run's master artifact.
"""
import hashlib
import json
import math
import os
from datetime import datetime,timezone
from pathlib import Path

import pandas as pd


def load(path=None,*,now=None):
    raw=Path(path or os.environ["VORTEX_DAY1_MASTER_PREDICTIONS"]).read_bytes()
    doc=json.loads(raw)
    m=doc["metadata"]
    now=now or datetime.now(timezone.utc)
    stamp=datetime.fromisoformat(m["calculated_at"].replace("Z","+00:00"))
    deadline=datetime.fromisoformat(m["target_deadline"].replace("Z","+00:00"))
    if (m["scope"]!="fresh_draft_forecast_no_model_promotion"
            or not stamp<=now<deadline or (now-stamp).total_seconds()>7200
            or m["through_gameweek"]!=38):
        raise ValueError("Not a current mathematical forecast edition")
    tables=doc["tables"]
    players=pd.DataFrame(tables["player_fixture"])
    teams=pd.DataFrame(tables["team_fixture"])
    if players.empty or teams.empty or players.duplicated(["player_id","fixture_id"]).any() or not teams.fixture_id.is_unique:
        raise ValueError("Empty or duplicate master projections")
    if not players.gameweek.between(m["start_gameweek"],38).all() or not teams.gameweek.between(m["start_gameweek"],38).all():
        raise ValueError("Forecast is outside the selected season window")
    for row in players.itertuples():
        if (not math.isfinite(row.fixture_expected_points) or not math.isfinite(row.expected_minutes)
                or not 0<=row.expected_minutes<=90 or row.analytical_xpts!=row.fixture_expected_points):
            raise ValueError("Invalid master xPts or expected minutes")
    doc["_digest"]=hashlib.sha256(raw).hexdigest()
    return doc


def install(ns,doc):
    """Replace ONLY the old model cells with master-provided numerical frames."""
    m=doc["metadata"]
    if int(ns["NEXT_GW"])!=m["start_gameweek"] or int(ns["EPL_SEASON"])!=int(m["season"][:4]):
        raise ValueError("Day 1 and master forecast gameweek/season disagree")
    official=pd.DataFrame(ns["fixtures"])
    future=official.loc[official.event.eq(m["start_gameweek"])]
    teams=pd.DataFrame(doc["tables"]["team_fixture"])
    target=teams.loc[teams.gameweek.eq(m["start_gameweek"])]
    actual={(int(r.id),int(r.team_h),int(r.team_a),pd.Timestamp(r.kickoff_time)) for r in future.itertuples()}
    forecast={(int(r.fixture_id),int(r.home_team_id),int(r.away_team_id),pd.Timestamp(r.kickoff_time)) for r in target.itertuples()}
    if not forecast or actual!=forecast:
        raise ValueError("Master target fixtures no longer match official schedule")
    players=pd.DataFrame(doc["tables"]["player_fixture"])
    ns.update(fixture_goal_expectations_model=teams.copy(),fixture_fdr_model_only=teams,
        phase10_player_fixture_expected_points=players,
        phase10_player_gameweek_expected_points=pd.DataFrame(doc["tables"]["player_gameweek"]),
        phase10_player_horizon_expected_points=pd.DataFrame(doc["tables"]["player_horizon"]),
        phase10_player_gw_all=pd.DataFrame(doc["player_history"]),
        _phase10_current_label=m["season"],CURRENT_SEASON=m["season"],
        model_version=m["selected_math"]["player_forecast"])
    print(f"MY-FPL-DATA forecasts attached: {len(players)} player fixtures, {len(teams)} team fixtures; no local model cells.")


def value_edition(doc):
    """Pure schema mapping for the existing canonical Value Board renderer."""
    m=doc["metadata"]
    target=m["start_gameweek"]
    tables=doc["tables"]
    sides=[]
    for r in tables["team_fixture"]:
        for venue,side,opp in (("H","home","away"),("A","away","home")):
            sides.append(dict(season=m["season"],gameweek=r["gameweek"],
                fixture_id=r["fixture_id"],kickoff_utc=r["kickoff_time"],
                team_id=r[side+"_team_id"],opponent_id=r[opp+"_team_id"],venue=venue,
                projected_goals=r["model_lambda_"+side],projected_goals_against=r["model_lambda_"+opp],
                clean_sheet_probability=r[side+"_clean_sheet_probability"],
                win_probability=r[side+"_win_probability"],draw_probability=r["draw_probability"],
                loss_probability=r[opp+"_win_probability"],
                **{k:r[k+"_"+side] for k in ("attack_fdr","defence_fdr","overall_fdr")}))
    decisions=doc["decisions"]
    return dict(manifest=dict(target_gameweek=target,season=m["season"],
                    forecast_calculated_at=m["calculated_at"],master_sha256=doc["_digest"]),
        forecasts=dict(metadata=dict(selected_math=m["selected_math"]),
            tables=dict(player_fixture=tables["player_fixture"],
                        player_gameweek=[r for r in tables["player_gameweek"] if r["gameweek"]==target],
                        team_fixture=sides),
            decisions=dict(generic_free_hit_draft=decisions["generic_free_hit_draft"])),
        decisions=dict(plans=decisions["plans"],picks=decisions["picks"]),
        actuals=dict(team_dimensions=[dict(team_id=r["id"],name=r["name"],short_name=r["short_name"])
                                      for r in doc["teams"]],
                     player_gameweek_outcomes=doc["review_player_outcomes"]))
