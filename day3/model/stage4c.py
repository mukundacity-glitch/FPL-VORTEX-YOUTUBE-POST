"""Stage 4C: independent fresh analytical forecasts; never publishes."""
from argparse import ArgumentParser
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from math import fsum, isfinite, prod
import json
from pathlib import Path

from .stage4b import run as prepare_live
from .forecast import calculate_predictions, NOTEBOOK
from .adapters.day3_team_challenger import calculate_team_forecasts as challenger_teams
from .adapters.day3_player_forecast import forecast_from_history
from .ingestion.point_in_time import instant
from .live_observations import save_observations

MODEL_NAMES = ("original", "low_direct_prior")


def freshness(doc, now):
    cutoff, deadline = instant(doc["cutoff"]), instant(doc["deadline"])
    if not cutoff <= now < deadline or now-cutoff > timedelta(minutes=30):
        raise ValueError("Forecast observation is stale or deadline crossed")


def challenger(inputs):
    teams = challenger_teams(match_rows=inputs["team_match_rows"],
        context_rows=inputs["team_context_rows"], previous_season=inputs["previous_season"],
        current_season=inputs["current_season"], as_of=inputs["as_of"],
        injuries=inputs["injuries"], suspensions=inputs["suspensions"],
        fixtures=inputs["fixtures"], target_gameweek=inputs["target_gameweek"])
    f, w = forecast_from_history(team_forecast=teams, team_codes=inputs["team_codes"],
        include_return_distributions=False, notebook=NOTEBOOK, players=inputs["player_rows"],
        role_rows=inputs["role_rows"], match_rows=inputs["player_match_rows"],
        gameweek_rows=inputs["gameweek_rows"], defcon_rows=inputs["defcon_rows"],
        previous_season=inputs["previous_season"], current_season=inputs["current_season"],
        settled_gameweeks=inputs["settled_gameweeks"], target_gameweek=inputs["target_gameweek"],
        as_of=inputs["as_of"])
    return dict(team_forecasts=teams, player_fixture=f, player_gameweek=w,
                start_gameweek=inputs["target_gameweek"], through_gameweek=38)


def bounded(value, label, lower=None, upper=None):
    if isinstance(value, bool) or value is None or not isfinite(float(value)):
        raise ValueError("Missing or nonfinite forecast: "+label)
    v = float(value)
    if lower is not None and v < lower-1e-9 or upper is not None and v > upper+1e-9:
        raise ValueError("Forecast outside bounds: "+label)
    return v


def weekly_rows(roster, fixtures, pending, player_rows, start):
    """Retain true blanks and unresolved schedules separately; sum double GW."""
    known = defaultdict(set)
    unresolved = defaultdict(set)
    for f in fixtures:
        for t in (f["home_team_id"], f["away_team_id"]):
            known[t,f["gameweek"]].add(f["fixture_id"])
    for f in pending:
        weeks = range(start,39) if f["event"] is None else (f["event"],)
        for gw in weeks:
            for t in (f["team_h"],f["team_a"]):
                unresolved[t,gw].add(f["id"])
    groups = defaultdict(list)
    for r in player_rows:
        groups[r["player_id"],r["gameweek"]].append(r)
    out=[]
    for p in roster:
        pid, tid = p["player_id"],p["team_id"]
        for gw in range(start,39):
            part=groups[pid,gw]
            planned=known[tid,gw]
            if len(part)!=len(planned) or {x["fixture_id"] for x in part}!=planned:
                raise ValueError("Incomplete weekly player fixture coverage")
            missing=unresolved[tid,gw]
            row=dict(player_id=pid,gameweek=gw,team_id=tid,position=p["position"],
                fixture_count=len(planned),pending_fixture_ids=sorted(missing),
                coverage="pending" if missing else "complete" if planned else "blank")
            for name in ("analytical_xpts","expected_minutes","expected_goals",
                         "expected_assists","expected_goal_involvements","defcon_points"):
                row[name]=None if missing else fsum(x[name] for x in part)
            # Independence approximation for at least one start in a double GW.
            row["start_any_probability"]=None if missing else 1-prod(1-x["start_probability"] for x in part)
            out.append(row)
    return out


def export_model(result, inputs):
    start=inputs["target_gameweek"]
    if result["start_gameweek"]!=start or result["through_gameweek"]!=38:
        raise ValueError("Unexpected forecast horizon")
    t=result["team_forecasts"]
    team_rows=[dict(x) for x in t["team_probabilities"]]
    pending=t["pending_fixtures"]
    schedule={f["id"]:f for f in inputs["fixtures"] if f["event"] is None or f["event"]>=start}
    if len(schedule)!=len([f for f in inputs["fixtures"] if f["event"] is None or f["event"]>=start]):
        raise ValueError("Duplicate fixture schedule")
    known={x["fixture_id"]:x for x in team_rows}
    delayed={x["id"]:x for x in pending}
    if len(known)!=len(team_rows) or len(delayed)!=len(pending) or set(known)&set(delayed) or set(known)|set(delayed)!=set(schedule):
        raise ValueError("Incomplete team fixture forecast")
    for fid,r in known.items():
        fx=schedule[fid]
        if (r["gameweek"],r["home_team_id"],r["away_team_id"])!=(fx["event"],fx["team_h"],fx["team_a"]):
            raise ValueError("Team forecast schedule identity drift")
        ps=[bounded(r[k],k,0,1) for k in ("home_win_probability","draw_probability","away_win_probability")]
        if abs(fsum(ps)-1)>1e-8:
            raise ValueError("Team probabilities do not sum to one")
        for side in ("home","away"):
            bounded(r["model_lambda_"+side],"team xG",0,40)
            bounded(r[side+"_clean_sheet_probability"],"clean sheet",0,1)
            a=bounded(r["attack_fdr_"+side],"attack FDR",1,5)
            d=bounded(r["defence_fdr_"+side],"defence FDR",1,5)
            r["overall_fdr_"+side]=(a+d)/2
    roster=inputs["player_rows"]
    by_id={p["player_id"]:p for p in roster}
    if len(by_id)!=len(roster):
        raise ValueError("Duplicate player roster")
    expected={(p["player_id"],f["fixture_id"]) for f in team_rows for p in roster
        if p["team_id"] in (f["home_team_id"],f["away_team_id"])}
    raw=result["player_fixture"]
    players=json.loads(raw.to_json(orient="records",double_precision=15))
    if len(players)!=len(expected) or {(r["player_id"],r["fixture_id"]) for r in players}!=expected:
        raise ValueError("Incomplete player fixture forecast")
    for r in players:
        p=by_id[r["player_id"]]
        if r["team_id"]!=p["team_id"] or r["gameweek"]!=known[r["fixture_id"]]["gameweek"]:
            raise ValueError("Player fixture identity drift")
        r["analytical_xpts"]=bounded(r["fixture_expected_points"],"xPts")
        r["expected_minutes"]=bounded(r["expected_minutes"],"xMins",0,90)
        r["start_probability"]=bounded(r["start_probability"],"start probability",0,1)
        r["expected_goals"]=bounded(r["expected_nonpenalty_goals"],"nonpenalty xG",0)+bounded(r["expected_penalty_goals"],"penalty xG",0)
        r["expected_assists"]=bounded(r["expected_assists"],"xA",0)
        r["expected_goal_involvements"]=r["expected_goals"]+r["expected_assists"]
        r["defcon_points"]=bounded(r["defcon_points"],"DEFCON points",0,2)
    weekly=weekly_rows(roster,team_rows,pending,players,start)
    return dict(team_fixture=team_rows,player_fixture=players,player_gameweek=weekly,
                pending_fixtures=pending,team_strength=t["team_strength"])


def run_live_pipeline(*, history_cache, revision=None, model="original", target_gw=None,
                      prepare=prepare_live, predict=calculate_predictions,
                      now=lambda:datetime.now(timezone.utc)):
    if model not in MODEL_NAMES:
        raise ValueError("Unknown research model")
    doc=prepare(history_cache=history_cache, revision=revision)
    freshness(doc,now())
    inputs=doc["model_inputs"]
    if target_gw is not None and target_gw!=doc["target_gameweek"]:
        raise ValueError("Target differs from official next gameweek")
    if doc["season"]!="2026-27":
        raise ValueError("Season not supported by pinned scoring kernel")
    if model=="original":
        result=predict(**inputs,include_return_distributions=False)
    else:
        result=challenger(inputs)
    tables=export_model(result,inputs)
    freshness(doc,now())
    return dict(schema="day1-live-forecast-v1",model=model,season=doc["season"],
        start_gameweek=doc["target_gameweek"],through_gameweek=38,
        cutoff=doc["cutoff"],deadline=doc["deadline"],calculated_at=now().isoformat(),
        historical_source=doc["historical_source"],official_source_sha256=doc["official_source_sha256"],
        forecast_recomputed=True,production_enabled=False,
        limitations=["Analytical expectations only; no return distribution or decision optimizer.",
            "Player features use current-season observations; team priors use previous season.",
            "Low direct prior challenger retains original indirect prior influence and recency weighting.",
            "Double-GW start-any probability assumes independent starts."],
        tables=tables)


def main():
    p=ArgumentParser(description=__doc__)
    p.add_argument("--history-cache",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--revision")
    p.add_argument("--model",choices=MODEL_NAMES,default="original")
    p.add_argument("--target-gw",type=int)
    a=p.parse_args()
    doc=run_live_pipeline(history_cache=a.history_cache,revision=a.revision,model=a.model,target_gw=a.target_gw)
    path=save_observations(a.output,doc)
    print(json.dumps(dict(snapshot=str(path),model=doc["model"],season=doc["season"],
        start_gameweek=doc["start_gameweek"],through_gameweek=38,
        counts={k:len(v) for k,v in doc["tables"].items()},
        forecast_recomputed=True,production_enabled=False),indent=2))


if __name__=="__main__":
    main()
