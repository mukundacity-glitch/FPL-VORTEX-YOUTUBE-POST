"""Research bridge: archived Day 1 fixture forecasts -> one- to ten-gameweek Wildcard MILP.

An explicit contemporaneous selectable-player feed is required; a modeled
availability probability is not a substitute for actual FPL player status.
No changes to either incumbent, no production or promotion.
"""
import math
from .original_wildcard_acquisition import run_wildcard, validate_weeks
from ..ingestion.point_in_time import instant


def prepare(fixtures, forecasts, players, weeks, *, cutoff, forecast_at, roster_at, deadline, expected_fixture_ids):
    weeks = validate_weeks(weeks)
    if not max(instant(forecast_at),instant(roster_at))<=instant(cutoff)<instant(deadline):
        raise ValueError("roster and forecast must be known at the pre-deadline cutoff")
    roster={p["id"]:p for p in players}
    if len(roster)!=len(players) or not roster or any(not p.get("status") for p in players):
        raise ValueError("unambiguous official player status required")
    calendar={}
    for f in fixtures:
        if f["event"] not in weeks:continue
        if f["id"] in calendar or f["team_h"]==f["team_a"]:raise ValueError("invalid fixture")
        calendar[f["id"]]=f
    if not calendar:raise ValueError("empty official fixture list")
    # Independently supplied complete official calendar manifest, including empty weeks.
    if set(expected_fixture_ids)!=set(weeks) or any(
        set(expected_fixture_ids[g])!={i for i,f in calendar.items() if f["event"]==g}
        for g in weeks
    ):raise ValueError("incomplete official fixture calendar")
    seen={};weekly=[];models=[]
    for r in forecasts:
        if r["gameweek"] not in weeks:continue
        key=r["player_id"],r["fixture_id"]
        p=roster.get(key[0]);f=calendar.get(key[1])
        if (key in seen or not p or not f or f["event"]!=r["gameweek"]
            or p["team"]!=r["team_id"] or {r["team_id"],r["opponent_team_id"]}!={f["team_h"],f["team_a"]}
            or r["is_pre_deadline_data"] is not True or instant(r["forecast_timestamp"])!=instant(forecast_at)):
            raise ValueError("forecast identity/time mismatch")
        seen[key]=r
    if len({r["model_version"] for r in seen.values()})!=1:raise ValueError("mixed or absent model version")
    for pid,p in roster.items():
        role=None
        for gw in weeks:
            fs=[i for i,f in calendar.items() if f["event"]==gw and p["team"] in (f["team_h"],f["team_a"])]
            rows=[seen.get((pid,i)) for i in fs]
            if any(r is None for r in rows):raise ValueError("missing player fixture; not a blank")
            points=[]
            for r in rows:
                if r["calculation_status"]!="READY":
                    if r["fixture_expected_points"] is not None:raise ValueError("blocked forecast carries points")
                    continue
                values=(r["fixture_expected_points"],r["start_probability"],r["expected_minutes"])
                if (not all(type(v) in (float,int) and math.isfinite(v) for v in values)
                        or not 0<=values[1]<=1 or not 0<=values[2]<=90):raise ValueError("invalid forecast")
                if role is None:role=dict(player_id=pid,p_start=values[1],expected_minutes=values[2])
                points.append(values[0])
            weekly.append(dict(player_id=pid,gameweek=gw,fixture_count=len(fs),
                               gameweek_expected_points=sum(points) if len(points)==len(fs) else None))
        if role:models.append(role)
    return models,weekly


def solve(root, fixtures, forecasts, players, teams, weeks, *, budget_tenths, completed_gameweeks,
          solver_seconds=45, **timestamps):
    weeks=list(weeks)
    models,weekly=prepare(fixtures,forecasts,players,weeks,**timestamps)
    result=run_wildcard(root,players,teams,fixtures,weeks,budget_tenths=budget_tenths,
                        models=models,weekly_models=weekly,completed_gameweeks=completed_gameweeks,
                        solver_seconds=solver_seconds)
    return {"scope":"research: Day 1 inputs, pinned Wildcard optimizer or variable-horizon derivative; not production WC/FH",
            "forecast_at":timestamps["forecast_at"],"result":result}
