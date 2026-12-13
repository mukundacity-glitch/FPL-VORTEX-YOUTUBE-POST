"""Recompute original player features and forecasts from historical observations."""
import ast
import json
from hashlib import sha256
from pathlib import Path

import numpy as np
import pandas as pd

from ..selected_math_source import source_text
from .original_shared_return_replay import _kernel, NOTEBOOK_SHA
from .day3_analytic_replay import _dc, calculate_forecast, calculate_fixture_points
from .day3_bps import profiles, FIELDS
from ..ingestion.point_in_time import instant


def build_features(*, notebook, players, role_rows, match_rows, gameweek_rows,
                   defcon_rows, team_strength, previous_season, current_season,
                   settled_gameweeks, target_gameweek, as_of):
    """Fit the original Phase 10 feature model on observed, normalized tables.

    role_rows: dated player appearances/lineups (including unused substitutes).
    match_rows: dated PL match observations, penalty xG separately identified.
    gameweek_rows: settled official outcomes, historical stable player/team codes.
    defcon_rows: settled current-season contributions by player and GW.
    No previous predicted points or frozen feature table is accepted.
    """
    if notebook is None:
        source = source_text("player")
    else:
        raw = Path(notebook).read_bytes()
        if sha256(raw).hexdigest() != NOTEBOOK_SHA:
            raise ValueError("Unrecognized original feature source")
        source = "".join(json.loads(raw)["cells"][18]["source"])
    names = {"_vx_phase10_"+n for n in (
        "weighted_rate", "position_code", "build_assist_calibration", "availability",
        "set_piece_role", "weighted_mean", "shrunk_rate", "recent_gw",
        "short_rest_multipliers", "player_features", "summarize_defcon")}
    nodes = [n for n in ast.parse(source).body if isinstance(n,ast.FunctionDef) and n.name in names]
    if {n.name for n in nodes} != names:
        raise ValueError("Incomplete original feature calculation")
    ns = _kernel(notebook)
    exec(compile(ast.Module(nodes,[]),"<original-player-features>","exec"),ns)
    roster = pd.DataFrame(players).copy()
    role = pd.DataFrame(role_rows).copy()
    pm = pd.DataFrame(match_rows).copy()
    gw = pd.DataFrame(gameweek_rows).copy()
    dc = pd.DataFrame(defcon_rows).copy()
    cutoff = pd.Timestamp(instant(as_of))
    if roster.empty or not roster.player_id.is_unique or not roster.player_code.is_unique:
        raise ValueError("Invalid current player roster")
    for table in (role,pm):
        if table.empty:
            raise ValueError("Missing historical match or role observations")
        table["match_date"] = pd.to_datetime(table["match_date"],utc=True,errors="raise",format="mixed")
        if table.match_date.isna().any() or (table.match_date >= cutoff).any():
            raise ValueError("Future or missing match observation date")
        table["recency_weight"] = .5**((cutoff-table.match_date).dt.total_seconds()/86400/90)
    role = role.sort_values(["player_code","match_date"],kind="stable")
    role["appeared"] = role.minutes_played.gt(0)
    role["played_60"] = role.minutes_played.ge(60)
    role["rest_days_since_prior_role"] = role.groupby("player_code").match_date.diff().dt.total_seconds()/86400
    pm["npxg"] = (pm.xg-pm.penalty_xg).clip(lower=0)
    if not set(gw.season_label).issubset({previous_season,current_season}):
        raise ValueError("Unexpected historical gameweek season")
    current = gw.loc[gw.season_label.eq(current_season)]
    settled = set(settled_gameweeks)
    if not settled:
        raise ValueError("Missing settled gameweek observations")
    if set(current.gameweek)!=settled or any(g>=target_gameweek for g in settled):
        raise ValueError("Unsettled current-season gameweek observations")
    if gw.duplicated(["season_label","gameweek","player_code"]).any():
        raise ValueError("Duplicate gameweek observations")
    if not dc.empty and (not set(dc.event).issubset(settled) or dc.duplicated(["event","player_code"]).any()):
        raise ValueError("Invalid DEFCON history")
    position = ns["_vx_phase10_position_code"]
    weighted_rate = ns["_vx_phase10_weighted_rate"]
    priors = []
    for pos in ("GK","DEF","MID","FWD"):
        subset=pm.loc[position(pm.historical_position).eq(pos)]
        priors.append(dict(position=pos, **{k+"_per90_prior":
            weighted_rate(subset,k) if k!="saves" or pos=="GK" else 0.
            for k in ("npxg","xa","penalty_xg","saves")}))
    rate_priors=pd.DataFrame(priors).set_index("position").fillna(0.)
    team_matches={int(t):int(v["completed_matches"]) for t,v in team_strength.items()}
    ns.update(_role=role, _pm_pl=pm, phase10_player_gw_all=gw,
              _phase10_players=roster, _phase10_previous_label=previous_season,
              _phase10_current_label=current_season, phase10_position_rate_priors=rate_priors,
              PHASE10_RATE_SHRINKAGE_MINUTES=900., PHASE10_MAX_ROLE_OBSERVATIONS=24,
              PHASE10_MAX_EVENT_OBSERVATIONS=16, PHASE10_DEFCON_MIN_AVG_MINUTES=70.,
              PHASE10_DEFCON_MODEL_VERSION="CURRENT_SEASON_CUMULATIVE_MINUTES_PMF_V1",
              PHASE10_DEFCON_EVIDENCE_SOURCE="settled_observations",
              PHASE10_DEFCON_PREVIOUS_GW=max(settled), _phase10_review_gws=sorted(settled),
              PHASE10_NEGATIVE_EVENT_PRIOR_APPEARANCES=24., PHASE10_BPS_SIGMA_FLOOR=2.,
              PHASE10_BONUS_MODEL="JOINT_2026_27_BPS_RANK_MONTE_CARLO_V2_PLAYER_VOLATILITY_SHRINKAGE",
              _PHASE10_CURRENT_TEAM_MATCHES=team_matches,
              team_strength_updated=pd.DataFrame([dict(team_id=t,completed_matches=n)
                                                for t,n in team_matches.items()]),
              _override_idx=pd.DataFrame(), _vx_phase10_defcon_forecast=_dc)
    league, pos_prior, assist, team_assist, _ = ns["_vx_phase10_build_assist_calibration"]()
    if not np.isfinite(league):
        raise ValueError("Missing historical assist calibration")
    posmap=roster.set_index("player_code").position.to_dict()
    bps=profiles([dict(player_code=int(r.player_code),gameweek=int(r.gameweek),
              position=posmap[r.player_code],stats={k:int(getattr(r,k)) for k in FIELDS})
              for r in current.itertuples() if r.player_code in posmap],
              roster=posmap,season=current_season,settled_gameweeks=sorted(settled),
              target_gw=target_gameweek)
    neg=gw.loc[gw.minutes.gt(0)].copy()
    neg["position"]=neg.player_code.map(posmap)
    negative_priors=neg.groupby("position")[["yellow_cards","red_cards","own_goals","penalties_missed"]].mean().to_dict("index")
    summary=ns["_vx_phase10_summarize_defcon"](dc)
    recent=dc.loc[dc.event.eq(max(settled))].rename(columns={
        "defcon_minutes":"defcon_previous_minutes","defcon_contributions":"defcon_previous_contributions"}) if not dc.empty else dc
    ns.update(_phase10_assist_position_priors=pos_prior,
              _phase10_player_assist_profiles=assist,
              _phase10_negative_event_priors=negative_priors,
              _phase10_bps_position_priors={},
              _phase10_bps_player_profiles={k:dict(residual_per90=v["bps_residual_per90"],
                residual_sd_per90=v["bps_residual_sd_per90"],reliability=v["bps_evidence_reliability"])
                for k,v in bps.items()},
              _phase10_defcon_summary_by_code={int(r.player_code):r for _,r in summary.iterrows()},
              _phase10_defcon_recent_by_code={int(r.player_code):r for _,r in recent.iterrows()})
    features=pd.DataFrame([ns["_vx_phase10_player_features"](r) for _,r in roster.iterrows()])
    for _,idx in features.groupby("team_id").groups.items():
        scores=features.loc[idx,"penalty_role_score"]*features.loc[idx,"appearance_probability"]
        if scores.sum()>0:
            features.loc[idx,"penalty_taker_probability"]=scores/scores.sum()
    return features, role, league, team_assist


def forecast_from_history(*, team_forecast, team_codes, include_return_distributions=True, **observations):
    """Calculate player fixture and GW forecasts from the fitted historical model."""
    features, role, league, assists=build_features(
        team_strength=team_forecast["team_strength"], **observations)
    goals=team_forecast["team_goals"]
    # First future fixture uses the player's last observed role; later ones use
    # the preceding scheduled team fixture, exactly as the original model.
    last=role.groupby("player_code").match_date.max().to_dict()
    rest={}
    previous={}
    # The calling team forecast carries future kickoff times in its fixture rows.
    for f in sorted(goals,key=lambda r:(instant(r["kickoff_time"]),r["fixture_id"])):
        when=pd.Timestamp(instant(f["kickoff_time"]))
        for team in (f["home_team_id"],f["away_team_id"]):
            for code in features.loc[features.team_id.eq(team),"player_code"]:
                old=previous.get(team,last.get(code))
                days=(when-old).total_seconds()/86400 if old is not None else np.nan
                rest[(code,team,f["fixture_id"])]=days if days>0 else np.nan
            previous[team]=when
    calculate = calculate_forecast if include_return_distributions else calculate_fixture_points
    result = calculate(notebook=observations["notebook"],features=features,
        team_goals=goals,team_probabilities=team_forecast["team_probabilities"],
        role_history=role,rest_days=rest,team_codes=team_codes,assist_profiles=assists,
        league_assist_rate=league,generated_at=observations["as_of"],
        model_version="VORTEX-V3-LIVE-ROLE-VERIFIED-DEFCON")
    if include_return_distributions:
        return result
    # Day 1 uses analytical points and expected minutes, not return samples.
    weekly = result.groupby(["player_id","gameweek"],as_index=False).agg(
        fixture_count=("fixture_id","count"),analytical_xpts=("fixture_expected_points","sum"),
        expected_minutes=("expected_minutes","sum"))
    return result, weekly
