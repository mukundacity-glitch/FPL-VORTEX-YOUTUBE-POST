"""Pinned Day 3 analytical fixture replay. No full notebook cells execute."""
import ast
import json
import math
from hashlib import sha256
from pathlib import Path

import numpy as np
import pandas as pd

from ..selected_math_source import source_text
from .original_shared_return_replay import NOTEBOOK_SHA, GW15_HASHES, _kernel, load_gw15_roles

TEAM_SHA = {"team_projected_goals":"15ebe8eb33b530dab70a5030f78ce13ffeabbfd3c28e7d4696dd0aba4d79fa6e",
            "team_probabilities":"e4ffc30652f17261c191041f5847f0a7335ba89dc31ef9685c9baf64480803f9"}
FIELDS = ("appearance_points","expected_nonpenalty_goals","expected_penalty_goals","goal_points","expected_assists",
          "assist_points","clean_sheet_points","goals_conceded_deduction","save_points","penalty_save_points",
          "defcon_points","negative_event_deductions","bps_expected_score","bps_score_sd","bonus_points","fixture_expected_points")


def _dc(rate,position,pmf,probability_override=None):
    # Equivalent to Day 3 patched day3.live_evidence.dc_forecast: this is
    # not Day 1's DEFCON function. A non-playing player earns zero.
    if position=="GK" or all(m==0 for m,p in pmf if p>0):return 0.,0.
    if not math.isfinite(rate):return math.nan,math.nan
    lim={"DEF":10,"MID":12,"FWD":12}[position]
    ev=prob=app=0.
    for mins,p in pmf:
        mu=rate*mins/90;ev+=p*mu
        if mins>0:
            app+=p;term=math.exp(-mu);cdf=term
            for k in range(1,lim):term*=mu/k;cdf+=term
            prob+=p*max(0.,min(1.,1-cdf))
    return ev,min(app,probability_override if probability_override is not None else prob)


def _sources(notebook):
    if notebook is None:
        lines=source_text("player").splitlines(keepends=True)
    else:
        raw=Path(notebook).read_bytes()
        if sha256(raw).hexdigest()!=NOTEBOOK_SHA: raise ValueError("unpinned source")
        lines="".join(json.loads(raw)["cells"][18]["source"]).splitlines(keepends=True)
    # Exact single fixture loop plus only numerical helpers, in the hashed notebook.
    nodes=ast.parse("".join(lines)).body
    names={"_vx_phase10_expected_floor_poisson","_vx_phase10_prob_ge_poisson","_vx_phase10_apply_fixture_minutes",
           "_vx_phase10_bonus_rank_simulation","_vx_phase10_competition_bonus_awards"}
    sel=[n for n in nodes if isinstance(n,ast.FunctionDef) and n.name in names]
    consts={"PHASE10_CLEAN_SHEET_MIN_MINUTES","PHASE10_BPS_RULES","PHASE10_BPS_SIGMA_FLOOR","PHASE10_BONUS_SEED",
            "PHASE10_BONUS_SIMULATIONS","PHASE10_ATTACK_ALLOCATION_MODEL","PHASE10_ASSIST_MODEL","PHASE10_CLEAN_SHEET_JOINT_MODEL",
            "PHASE10_DEFENSIVE_STATE_MODEL"}
    sel.extend(n for n in nodes if isinstance(n,ast.Assign) and isinstance(n.targets[0],ast.Name) and n.targets[0].id in consts)
    if len(sel)!=len(names)+len(consts):raise ValueError("incomplete numeric helpers")
    loops=[n for n in nodes if isinstance(n,ast.For) and n.lineno==2077]
    if len(loops)!=1 or loops[0].end_lineno!=2413:raise ValueError('fixture loop no longer matches reviewed bounds')
    return (compile(ast.Module(sel,[]),'<approved-numerical-functions>','exec'),
            compile(ast.Module(loops,[]),'<approved-fixture-scoring>','exec'))


def calculate_fixture_points(*, notebook, features, team_goals, team_probabilities,
                             role_history, rest_days, team_codes, assist_profiles,
                             league_assist_rate, generated_at, model_version):
    """Execute the original analytical player scorer and joint bonus model.

    Inputs are prepared model features, observed role history and current team
    predictions, not previous player predictions. Supports any supplied fixture
    horizon, including the entire remaining season. Feature acquisition and
    freshness of those inputs belong to the caller, not this numerical kernel.
    """
    rows = pd.DataFrame(features)
    goals = pd.DataFrame(team_goals)
    probs = pd.DataFrame(team_probabilities)
    if rows.empty or goals.empty or probs.empty:
        raise ValueError("Missing player or team model input")
    if (not rows.player_id.is_unique or not goals.fixture_id.is_unique
            or not probs.fixture_id.is_unique
            or set(goals.fixture_id) != set(probs.fixture_id)):
        raise ValueError("Duplicate or mismatched model input identities")
    roster = {tid: g.copy() for tid, g in rows.groupby("team_id", sort=False)}
    expected = set()
    for fx in goals.itertuples(index=False):
        for team in (fx.home_team_id, fx.away_team_id):
            if team not in roster:
                raise ValueError(f"Missing player model features for team {team}")
            expected.update((fx.fixture_id, pid) for pid in roster[team].player_id)
    ns = _kernel(notebook)
    defs, loop = _sources(notebook)
    exec(defs, ns)
    ns.update(_role=role_history, _feature_by_team=roster,
              _current_team_code_by_id=team_codes,
              _phase10_team_assist_profiles=assist_profiles,
              _phase10_projection_scope=goals,
              _prob_idx=probs.set_index("fixture_id"), _phase10_fixture_rows=[],
              _vx_phase10_fixture_rest_days=lambda code, tid, fid: rest_days[(code, tid, fid)],
              _vx_phase10_defcon_forecast=_dc,
              PHASE10_FPL_ASSIST_PER_GOAL_RATE=league_assist_rate,
              PHASE10_VERSION=model_version, PHASE10_OUTPUT_MODE="RESEARCH_ONLY",
              PHASE10_TIMESTAMP=generated_at)
    exec(loop, ns)
    result = pd.DataFrame(ns["_phase10_fixture_rows"])
    if (result.empty or result.duplicated(["fixture_id", "player_id"]).any()
            or set(zip(result.fixture_id, result.player_id)) != expected):
        raise ValueError("Original fixture scorer returned incomplete player coverage")
    keys = ["fixture_id", "player_id"]
    bonus_cols = ["bonus_1_probability", "bonus_2_probability", "bonus_3_probability",
                  "bonus_probability", "bonus_points"]
    bonuses = pd.concat([ns["_vx_phase10_bonus_rank_simulation"](group, int(fid))
                         for fid, group in result.groupby("fixture_id", sort=False)],
                        ignore_index=True)
    result = result.drop(columns=bonus_cols).merge(bonuses[keys + bonus_cols],
                                                   on=keys, how="left", validate="one_to_one")
    if not np.isfinite(result[bonus_cols].to_numpy(dtype=float)).all():
        raise ValueError("Original joint bonus scorer returned missing or non-finite values")
    ready = result["calculation_status"].eq("READY")
    result.loc[ready, "fixture_expected_points"] += result.loc[ready, "bonus_points"]
    return result


def calculate_forecast(**inputs):
    """Original analytical and Monte Carlo chain for any prepared fixture horizon."""
    from .original_shared_return_replay import calculate_returns

    points = calculate_fixture_points(**inputs)
    return calculate_returns(notebook=inputs["notebook"], fixture_points=points,
                             features=inputs["features"], role_history=inputs["role_history"])


def audit(directory,*,notebook,core_root,observer=None):
    """Retrospective only. Fixture rest-days and team assistability are frozen
    inputs, not independently recreated from live feeds. No archived final
    point, goal/assist allocation, bonus, DEFCON, or BPS values feed scoring.
    """
    root=Path(directory)
    def read(n):
        b=(root/(n+'.json')).read_bytes()
        if sha256(b).hexdigest()!={**GW15_HASHES,**TEAM_SHA}[n]:raise ValueError(n+' digest mismatch')
        return json.loads(b)
    m,features,reference,teams,probs=map(read,("manifest","phase10_player_features","player_fixture_forecast","team_projected_goals","team_probabilities"))
    ref=pd.DataFrame(reference); fids=set(ref.fixture_id)
    rows=pd.DataFrame(features)
    if not rows.player_id.is_unique or ref.duplicated(['fixture_id','player_id']).any():raise ValueError('duplicate input')
    # Preserve source ordering for the original seeded BPS ranks.
    rest={(r['player_code'],r['team_id'],r['fixture_id']):r['fixture_rest_days'] if r['fixture_rest_days'] is not None else np.nan for r in reference}
    if any(len(gr.team_assistability_rate.unique())!=1 or len(gr.team_assistability_reliability.unique())!=1 for _,gr in ref.groupby('team_id')):
        raise ValueError("team assist evidence is not stable")
    league=set(ref.fpl_assist_per_goal_rate)
    if len(league)!=1:raise ValueError("mixed league assistability")
    df=calculate_fixture_points(notebook=notebook, features=rows,
        team_goals=[t for t in teams if t['fixture_id'] in fids],
        team_probabilities=[p for p in probs if p['fixture_id'] in fids],
        role_history=load_gw15_roles(core_root), rest_days=rest,
        team_codes={k:k for k in set(ref.team_id)},
        assist_profiles={int(t):{'assist_per_goal':g.iloc[0].team_assistability_rate,'reliability':g.iloc[0].team_assistability_reliability} for t,g in ref.groupby('team_id')},
        league_assist_rate=league.pop(), generated_at=m['forecast_timestamp'],
        model_version=m['phase_versions']['phase10'])
    reference_by=ref.set_index(['fixture_id','player_id'])
    mismatch={};maximum={};count=0
    for _,r in df.iterrows():
        expected=reference_by.loc[(r.fixture_id,r.player_id)]
        for k in FIELDS:
            e=abs(r[k]-expected[k]);maximum[k]=max(e,maximum.get(k,0))
            if not math.isfinite(e) or e>5e-9:mismatch[k]=mismatch.get(k,0)+1
        if observer:observer(int(r.fixture_id),int(r.player_id),float(r.fixture_expected_points))
        count+=1
    if count!=len(reference):raise ValueError('fixture coverage mismatch')
    return dict(snapshot_id=m['snapshot_id'],fixtures=len(fids),fixture_player_rows=count,fields_per_row=len(FIELDS),
                mismatch_fields=mismatch,max_errors=maximum,bonus_draws=4000,
                frozen_inputs=['player features','role history','team projections','fixture rest days','team/league assist calibration'],
                outcome='MISMATCH' if mismatch else 'MATCH')
