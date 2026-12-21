"""Refresh observed statistics and calculate original model predictions through GW38.

Previous-season match evidence only initializes team priors; no historical
forecast or released-forecast lookup is used. All player inputs are current
season. No presentation, media or external publishing code.
"""
import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import subprocess

import pandas as pd

from ..adapters.day3_team_prior import roster_context
from ..adapters.day3_bps import FIELDS
from ..ingestion.original_day3_feature_evidence import capture_role_inputs
from ..ingestion.settled_player_lines import fixture_lines
from ..master import calculate_predictions, PROFILE
from .selected_rate_inputs import compute, stamp, integer
from ..benchmark.fdr_cycle import canonical


def team_observations(root, official, provider, season):
    year=int(season[:4])
    previous=f"{year-1}-{year%100:02}"
    folder=Path(root)/"data"/f"{year-1}-{year}"
    prior=pd.read_csv(folder/"teams.csv").to_dict("records")
    current=official["teams"]
    codes={int(r["code"]):int(r["id"]) for r in current}
    prior_codes={int(r["code"]):codes.get(int(r["code"]),10000+int(r["code"])) for r in prior}
    rows=[]
    excluded=[]
    def append(matches,label,index):
        for m in matches:
            # Unknown red-card timing is not fabricated. Exclude affected
            # matches from this process-strength fit, not official settlements.
            if any(float(m[k+"_red_cards"])>0 for k in ("home","away")):
                excluded.append(str(m["match_id"]))
                continue
            sides={s:index[integer(m[s+"_team"])] for s in ("home","away")}
            values={}
            for s in sides:
                nx=float(m[s+"_non_penalty_xg"])
                values[s]=dict(npxg=nx,big_chances=float(m[s+"_big_chances"]),
                   set_piece_xg=float(m[s+"_xg_set_play"]),
                   penalty_xg=max(0.,float(m[s+"_expected_goals_xg"])-nx),
                   red_card_minutes=0.)
            for s,o,v in (("home","away","H"),("away","home","A")):
                a,b=values[s],values[o]
                rows.append(dict(season=label,team_id=sides[s],opponent_id=sides[o],
                    venue=v,match_date=stamp(str(m["kickoff_time"])).isoformat(),
                    npxg_for=a["npxg"],npxga=b["npxg"],
                    **{k+"_for":a[k] for k in ("big_chances","set_piece_xg","penalty_xg","red_card_minutes")},
                    **{k+"_against":b[k] for k in ("big_chances","set_piece_xg","penalty_xg","red_card_minutes")}))
    prior_files=folder/"By Tournament/Premier League"
    earlier=[]
    for gw in range(1,39):
        f=pd.read_csv(prior_files/f"GW{gw}"/"matches.csv")
        earlier.extend(f.loc[f.finished.eq(True)].to_dict("records"))
    if len(earlier)!=380 or len({r["match_id"] for r in earlier})!=380:
        raise ValueError("Incomplete preceding season team prior observations")
    append(earlier,previous,prior_codes)
    append(provider,season,codes)
    return rows,prior,previous,excluded


def player_observations(src):
    boot=src["bootstrap"]
    teams={t["id"]:t for t in boot["teams"]}
    positions={p["id"]:p["singular_name_short"].replace("GKP","GK") for p in boot["element_types"]}
    official={p["id"]:p for p in boot["elements"]}
    settled_roles={p["player_id"]:p for p in src["rows"]} if src.get("excluded_history_gameweeks") else {}
    roster=[]
    for p in official.values():
        pos=positions[p["element_type"]]
        if pos not in ("GK","DEF","MID","FWD"):
            raise ValueError("Unsupported official roster position")
        roster.append(dict(player_id=p["id"],player_code=p["code"],team_id=p["team"],
            team_name=teams[p["team"]]["name"],player_name=p["web_name"],position=pos,
            price=p["now_cost"]/10,ownership_percent=float(p["selected_by_percent"]),
            status=p["status"],chance_of_playing_next_round=p["chance_of_playing_next_round"],
            starts=settled_roles[p["id"]]["season_starts"] if settled_roles else p["starts"],
            minutes=settled_roles[p["id"]]["season_minutes"] if settled_roles else p["minutes"],
            **{k:p.get(k) for k in ("penalties_order","direct_freekicks_order","corners_and_indirect_freekicks_order")}))
    season=src["day3_bps"]["season"]
    fixtures={f["id"]:f for f in src["official_fixtures"]}
    gws,defcon,review=[],[],[]
    for gw,event in src["settled_events"].items():
        for e in event["elements"]:
            p=official.get(e["id"])
            if p is None:
                continue
            stats=e["stats"]
            lines=list(fixture_lines(e["explain"],fixtures,gw,reconcile_points=False))
            # Only assign historical club when the observed fixture proves
            # current club membership; otherwise leave team assist cohort unknown.
            actual_club=teams[p["team"]]["code"] if lines and all(
                p["team"] in (fixtures[x["fixture_id"]]["team_h"],fixtures[x["fixture_id"]]["team_a"])
                for x in lines) else None
            gws.append(dict(player_code=p["code"],season_label=season,gameweek=gw,
                historical_position=positions[p["element_type"]],season_team_code=actual_club,
                expected_assists=float(stats["expected_assists"]),total_points=stats["total_points"],
                **{k:stats[k] for k in FIELDS}))
            defcon.append(dict(player_id=p["id"],player_code=p["code"],event=gw,
                defcon_minutes=stats["minutes"],defcon_contributions=stats["defensive_contribution"],
                defcon_appearances=sum(x["minutes"]>0 for x in lines),
                defcon_hits=sum(x["dc_hit"] for x in lines)))
            if gw==max(src["history_gws"]):
                review.append(dict(player_id=p["id"],gameweek=gw,minutes=stats["minutes"],points=stats["total_points"]))
    return roster,gws,defcon,review



def presentation_math(root, src, f, *, budget_tenths=1000):
    """Roll up the same analytical forecast; original WC/FH selection only.

    A generic model squad is not a personal manager recommendation.
    """
    from ..adapters.original_freehit_acquisition import run_freehit
    from ..adapters.original_wcfh_plan import evaluate_static_squad
    from math import fsum, prod
    boot=src["bootstrap"]
    start=src["target_gw"]
    season=src["day3_bps"]["season"]
    player_by_id={p["id"]:p for p in boot["elements"]}
    position_by_id={p["id"]:p["singular_name_short"].replace("GKP","GK") for p in boot["element_types"]}
    groups={(int(pid),int(g)):part for (pid,g),part in f.groupby(["player_id","gameweek"])}
    by_club=defaultdict(set)
    for fx in src["remaining_fixtures"]:
        if fx["event"] is not None and fx["kickoff_time"] is not None:
            for tid in (fx["team_h"],fx["team_a"]):
                by_club[tid,fx["event"]].add(fx["id"])
    weekly=[]
    for pid,p in player_by_id.items():
        for gw in range(start,39):
            part=groups.get((pid,gw))
            scheduled=by_club[p["team"],gw]
            pending=any(x["event"] in (None,gw) and x["kickoff_time"] is None
                        and p["team"] in (x["team_h"],x["team_a"])
                        for x in src["remaining_fixtures"])
            if part is not None and set(part.fixture_id)!=scheduled:
                raise ValueError("Weekly forecast coverage differs from schedule")
            if part is None and scheduled:
                raise ValueError("Missing forecast for known player fixture")
            row=dict(player_id=pid,gameweek=gw,team_id=p["team"],
                     position=position_by_id[p["element_type"]],season=season,
                     fixture_count=len(scheduled),coverage="pending" if pending else "complete" if scheduled else "blank")
            for dest,col in (("analytical_xpts","fixture_expected_points"),("expected_minutes","expected_minutes"),
                             ("expected_goals","expected_goals"),("expected_assists","expected_assists")):
                if part is not None:
                    if col=="expected_goals" and col not in part:
                        row[dest]=float(part.expected_nonpenalty_goals.sum()+part.expected_penalty_goals.sum())
                    else:
                        row[dest]=float(part[col].sum())
                else:
                    row[dest]=None if pending else 0.
            row["start_any_probability"]=1-prod(1-float(x) for x in part.start_probability) if part is not None else None if pending else 0.
            row["gameweek_expected_points"]=row["analytical_xpts"]
            weekly.append(row)
    by_id={(r["player_id"],r["gameweek"]):r for r in weekly}
    horizon=[]
    for pid in player_by_id:
        row=dict(player_id=pid)
        for n,key in ((1,"final_gameweek_xpts"),(3,"next_3_xpts"),(5,"next_5_xpts"),(6,"next_6_xpts"),(8,"next_8_xpts"),(10,"next_10_xpts")):
            window=[by_id[pid,g] for g in range(start,min(39,start+n))]
            values=[r["analytical_xpts"] for r in window]
            complete=all(r["coverage"]!="pending" and v is not None for r,v in zip(window,values))
            row[key]=fsum(values) if complete else None
            row[key+"_coverage"]="complete" if complete and len(window)==n else "season_end" if complete else "pending"
            row[key+"_gameweeks"]=len(window)
        horizon.append(row)
    targets=[dict(player_id=r["player_id"],gameweek=start,expected_minutes=r["expected_minutes"],
                  gameweek_expected_points=r["analytical_xpts"],p_start=r["start_any_probability"])
             for r in weekly if r["gameweek"]==start and r["coverage"]!="pending"]
    plan=run_freehit(root,boot["elements"],boot["teams"],src["official_fixtures"],events=boot["events"],
                     gameweek=start,budget_tenths=budget_tenths,weekly_models=targets,news=[],
                     effective_at=src["cutoff"],evaluated_at=src["cutoff"],completed_gameweeks=len(src["history_gws"]))
    squad=[dict(player_id=r["id"],team_id=player_by_id[r["id"]]["team"],
                price_tenths=player_by_id[r["id"]]["now_cost"],position=r["position"]) for r in plan["squad"]]
    weeks=list(range(start,min(start+5,39)))
    projections=[dict(player_id=p["player_id"],gameweek=g,
                      gameweek_expected_points=by_id[p["player_id"],g]["analytical_xpts"])
                 for p in squad for g in weeks]
    if any(r["gameweek_expected_points"] is None for r in projections):
        raise ValueError("Selected squad has unresolved future fixtures")
    static=evaluate_static_squad(root,squad,weeks,projections,budget_tenths=budget_tenths)
    plans,picks=[],[]
    def add(scope,g,xi,bench,cap,vice):
        points={p["player_id"]:by_id[p["player_id"],g]["analytical_xpts"] for p in squad}
        if set(xi+bench)!=set(points) or len(xi)!=11 or len(bench)!=4 or not {cap,vice}<=set(xi) or cap==vice:
            raise ValueError("Invalid generic lineup")
        plans.append(dict(decision=scope,gameweek=g,captain_id=cap,vice_id=vice,
                          budget_tenths=budget_tenths,captain_adjusted_xpts=fsum(points[i] for i in xi)+points[cap]))
        picks.extend(dict(decision=scope,gameweek=g,player_id=pid,starts=pid in xi,
                          bench_order=None if pid in xi else bench.index(pid)+1,projected_xpts=points[pid])
                     for pid in sorted(points))
    add("generic_free_hit_one_week",start,[r["id"] for r in plan["starting_xi"]],
        [r["id"] for r in plan["bench"]],plan["captain"]["id"],plan["vice_captain"]["id"])
    for row in static:
        add("fixed_squad_lineup_only",row["gameweek"],row["xi"],row["bench"],row["captain"],row["vice"])
    return weekly,horizon,dict(generic_free_hit_draft=plan,plans=plans,picks=picks)


def live_wildcard_plan(root, src, f, weekly, *, budget_tenths=1000, horizon=10):
    """Acquire a separate multi-GW squad using the same fresh fixture forecasts."""
    from math import isclose, isfinite
    from ..adapters.original_wildcard_acquisition import run_wildcard, validate_weeks
    from ..adapters.original_wcfh_plan import evaluate_static_squad

    if type(horizon) is not int or not 1 <= horizon <= 10:
        raise ValueError("Wildcard horizon must be between one and ten Gameweeks")
    if type(budget_tenths) is not int or budget_tenths <= 0:
        raise ValueError("Wildcard budget must be positive integer tenths of a million")
    start = src["target_gw"]
    weeks = validate_weeks(range(start, min(start + horizon, 39)))
    boot = src["bootstrap"]
    players = {p["id"]: p for p in boot["elements"]}
    selected_weekly = [r for r in weekly if r["gameweek"] in weeks]
    index = {(r["player_id"], r["gameweek"]): r for r in selected_weekly}
    expected = {(pid, gw) for pid in players for gw in weeks}
    if set(index) != expected or len(index) != len(selected_weekly):
        raise ValueError("Incomplete or duplicate live Wildcard weekly forecast")
    if any(r["coverage"] == "pending" for r in selected_weekly):
        return dict(status="blocked_pending_schedule", analysis_gameweeks=weeks,
                    budget_tenths=budget_tenths, personalized=False)
    if any(r["gameweek_expected_points"] is None or
           not isfinite(r["gameweek_expected_points"]) for r in selected_weekly):
        raise ValueError("Nonfinite live Wildcard forecast")
    # Preserve the archived bridge's fixture-level role inputs: the first
    # scheduled fixture in the planning window, not summed double-GW minutes.
    models = []
    rows = f.loc[f.gameweek.isin(weeks)].sort_values(["gameweek", "fixture_id"])
    for pid, row in rows.drop_duplicates("player_id").set_index("player_id").iterrows():
        models.append(dict(player_id=int(pid), p_start=float(row.start_probability),
                           expected_minutes=float(row.expected_minutes)))
    result = run_wildcard(root, boot["elements"], boot["teams"],
        src["official_fixtures"], weeks, budget_tenths=budget_tenths,
        models=models, weekly_models=selected_weekly,
        completed_gameweeks=len(src["history_gws"]))
    squad = [dict(player_id=p["id"], team_id=players[p["id"]]["team"],
                  price_tenths=players[p["id"]]["now_cost"], position=p["position"])
             for p in result["squad"]]
    # Independently enumerate legal XIs within the acquired squad using
    # the original static-plan evaluator. This is not a global MILP proof.
    forecasts = [dict(player_id=p["player_id"], gameweek=gw,
                      gameweek_expected_points=index[p["player_id"], gw]["gameweek_expected_points"])
                 for p in squad for gw in weeks]
    checked = evaluate_static_squad(root, squad, weeks, forecasts,
                                   budget_tenths=budget_tenths)
    actual = result["gameweek_plans"]
    if [r["gameweek"] for r in actual] != weeks:
        raise ValueError("Wildcard solver returned a different horizon")
    for reported, verified in zip(actual, checked, strict=True):
        if not isclose(reported["captain_adjusted_xpts"], verified["xi_plus_captain_xpts"],
                       rel_tol=1e-8, abs_tol=1e-7):
            raise ValueError("Wildcard weekly XI/captain score differs from independent enumeration")
    return dict(status="ready", personalized=False, budget_tenths=budget_tenths,
                analysis_gameweeks=weeks, result=result,
                independent_weekly_xi_checks=checked,
                verification_scope="fixed acquired squad, not global acquisition optimality")


def run_live_pipeline(root, core_root, target_gw=None, *, budget_tenths=1000, wildcard_weeks=10):
    root,core_root=Path(root),Path(core_root)
    source_commit=subprocess.check_output(["git","-C",str(core_root),"rev-parse","HEAD"],text=True).strip()
    if subprocess.check_output(["git","-C",str(core_root),"status","--porcelain"],text=True).strip():
        raise ValueError("Provider checkout is modified")
    src=capture_role_inputs(include_recent_minutes=True,include_bps_history=True,
        include_phase10_availability=True,include_raw_observations=True,
        allow_pending_history=True)
    if not src["history_gws"]:
        raise ValueError("No verified settled history available for the selected model")
    if src["excluded_history_gameweeks"]:
        print("Pending history excluded from model training:", src["excluded_history_gameweeks"], flush=True)
    boot,fixtures=src["bootstrap"],src["official_fixtures"]
    gw=src["target_gw"]
    if target_gw is not None and target_gw!=gw:
        raise ValueError("Requested target does not match the upcoming official gameweek")
    season=src["day3_bps"]["season"]
    _,obs=compute(core_root,players=src["rows"],fixtures=src["settled_fixtures"],
        season=season,cutoff=src["cutoff"],settled_gameweeks=src["history_gws"],include_observations=True)
    matches,prior,previous,excluded=team_observations(core_root,boot,obs["team_matches"],season)
    roster,gws,dc,review=player_observations(src)
    team_codes={t["id"]:t["code"] for t in boot["teams"]}
    context=roster_context(boot["teams"],prior,src["cutoff"])
    injuries=[dict(team_id=p["team_id"],player_id=p["player_id"]) for p in roster if p["status"]=="i"]
    suspensions=[dict(team_id=p["team_id"],player_id=p["player_id"]) for p in roster if p["status"]=="s"]
    forecasts=calculate_predictions(notebook=None,
        team_match_rows=matches,team_context_rows=context,player_rows=roster,role_rows=obs["role_rows"],
        player_match_rows=obs["player_match_rows_raw"],gameweek_rows=gws,defcon_rows=dc,
        fixtures=src["remaining_fixtures"],team_codes=team_codes,previous_season=previous,
        current_season=season,settled_gameweeks=src["history_gws"],target_gameweek=gw,
        as_of=src["cutoff"],injuries=injuries,suspensions=suspensions,
        include_return_distributions=False)
    f=forecasts["player_fixture"]
    # Only requested mathematical quantities need to exist for every row.
    import numpy as np
    if not np.isfinite(f[["fixture_expected_points","expected_minutes"]].to_numpy(float)).all():
        raise ValueError("Nonfinite selected forecast")
    expected={(p["player_id"],x["fixture_id"]) for x in forecasts["team_forecasts"]["team_goals"]
              for p in roster if p["team_id"] in (x["home_team_id"],x["away_team_id"])}
    if set(zip(f.player_id,f.fixture_id))!=expected or len(f)!=len(expected):
        raise ValueError("Incomplete player fixture forecast")
    if datetime.now(timezone.utc)>=stamp(src["deadline"]):
        raise ValueError("Forecast crossed the target deadline")
    # JSON sanitizes optional absent metadata to null; required numeric values
    # were checked explicitly above.
    weekly,horizons,decisions=presentation_math(None,src,f,budget_tenths=budget_tenths)
    decisions['generic_wildcard_draft'] = live_wildcard_plan(None,src,f,weekly,
        budget_tenths=budget_tenths,horizon=wildcard_weeks)
    if datetime.now(timezone.utc)>=stamp(src['deadline']):
        raise ValueError('Decision calculation crossed the target deadline')
    tables={"player_fixture":json.loads(f.to_json(orient="records",double_precision=15)),
            "player_gameweek":weekly,"player_horizon":horizons}
    tables["team_fixture"]=forecasts["team_forecasts"]["team_probabilities"]
    for row in tables["team_fixture"]:
        row.update(source_name="MY-FPL-DATA",model_version=PROFILE["team_fdr"],source_timestamp=src["cutoff"])
        for side in ("home","away"):
            row["overall_fdr_"+side]=(row["attack_fdr_"+side]+row["defence_fdr_"+side])/2
    for row in tables["player_fixture"]:
        row["source_name"]="MY-FPL-DATA"
        row["analytical_xpts"]=row["fixture_expected_points"]
    return dict(metadata=dict(season=season,start_gameweek=gw,through_gameweek=38,
        review_gameweek=max(src["history_gws"]),target_deadline=src["deadline"],calculated_at=src["cutoff"],
        settled_history_gameweeks=src["history_gws"],
        excluded_history_gameweeks=src["excluded_history_gameweeks"],
        excluded_history_fixture_ids=src["excluded_history_fixture_ids"],
        selected_math=PROFILE,provider_commit=source_commit,official_source_sha256=src["source_sha256"],
        excluded_red_card_matches=excluded,scope="fresh_draft_forecast_no_model_promotion",
        limitations=["Prior season initializes team strength only; player features use current season.",
                     "Matches with unavailable red-card timing excluded from team process fit.",
                     "No future availability or transfer claims.",
                     "Incomplete gameweeks are excluded from settled model training; live roster availability and prices remain current."]),
        tables=tables,pending_fixtures=forecasts["team_forecasts"]["pending_fixtures"],
        review_player_outcomes=review,roster=roster,teams=boot["teams"],
        decisions=decisions,player_history=gws)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root",type=Path,default=Path("."))
    p.add_argument("--core-root",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--target-gw",type=int)
    p.add_argument("--budget-tenths",type=int,default=1000)
    p.add_argument("--wildcard-weeks",type=int,default=10)
    a=p.parse_args()
    doc=run_live_pipeline(a.root,a.core_root,a.target_gw,budget_tenths=a.budget_tenths,wildcard_weeks=a.wildcard_weeks)
    a.output.parent.mkdir(parents=True,exist_ok=True)
    a.output.write_bytes(canonical(doc))
    print(f"Calculated GW{doc['metadata']['start_gameweek']}–38: {len(doc['tables']['player_fixture'])} player fixtures and {len(doc['tables']['team_fixture'])} team fixtures.")
    wildcard=doc["decisions"]["generic_wildcard_draft"]
    print(f"Wildcard: {wildcard['status']}; weeks={wildcard['analysis_gameweeks']}; budget_tenths={wildcard['budget_tenths']}; independent_XI_checks={len(wildcard.get('independent_weekly_xi_checks', []))}")


if __name__=="__main__":
    main()
