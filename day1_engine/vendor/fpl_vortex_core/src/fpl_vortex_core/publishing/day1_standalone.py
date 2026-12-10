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
from .day1_value_board import select_day1_value_board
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
    roster=[]
    for p in official.values():
        pos=positions[p["element_type"]]
        if pos not in ("GK","DEF","MID","FWD"):
            raise ValueError("Unsupported official roster position")
        roster.append(dict(player_id=p["id"],player_code=p["code"],team_id=p["team"],
            team_name=teams[p["team"]]["name"],player_name=p["web_name"],position=pos,
            price=p["now_cost"]/10,ownership_percent=float(p["selected_by_percent"]),
            transfers_in_event=p["transfers_in_event"],
            status=p["status"],chance_of_playing_next_round=p["chance_of_playing_next_round"],
            starts=p["starts"],minutes=p["minutes"],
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

def rolling_tables(src, f):
    """Roll up the unchanged player fixture forecasts.

    A generic model squad is not a personal manager recommendation.
    """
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
        for n,key in ((1,"final_gameweek_xpts"),(3,"next_3_xpts"),(5,"next_5_xpts"),(6,"next_6_xpts")):
            values=[by_id[pid,g]["analytical_xpts"] for g in range(start,min(39,start+n))]
            row[key]=fsum(values) if all(v is not None for v in values) else None
        horizon.append(row)
    return weekly,horizon


def run_live_pipeline(root, core_root, target_gw=None):
    root,core_root=Path(root),Path(core_root)
    source_commit=subprocess.check_output(["git","-C",str(core_root),"rev-parse","HEAD"],text=True).strip()
    if subprocess.check_output(["git","-C",str(core_root),"status","--porcelain"],text=True).strip():
        raise ValueError("Provider checkout is modified")
    src=capture_role_inputs(include_recent_minutes=True,include_bps_history=True,
        include_phase10_availability=True,include_raw_observations=True)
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
    forecasts=calculate_predictions(notebook=root/"legacy_benchmarks/v1/notebooks/DAY3_source.ipynb",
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
    weekly,horizons=rolling_tables(src,f)
    decisions={"generic_day1_value_board": select_day1_value_board(roster, weekly, gameweek=gw)}
    if datetime.now(timezone.utc)>=stamp(src['deadline']):
        raise ValueError('Decision calculation crossed the target deadline')
    tables={"player_fixture":json.loads(f.to_json(orient="records",double_precision=15)),
            "player_gameweek":weekly,"player_horizon":horizons}
    tables["team_fixture"]=forecasts["team_forecasts"]["team_probabilities"]
    for row in tables["team_fixture"]:
        row.update(source_name="Day 1 Vortex",model_version=PROFILE["team_fdr"],source_timestamp=src["cutoff"])
        for side in ("home","away"):
            row["overall_fdr_"+side]=(row["attack_fdr_"+side]+row["defence_fdr_"+side])/2
    for row in tables["player_fixture"]:
        row["source_name"]="Day 1 Vortex"
        row["analytical_xpts"]=row["fixture_expected_points"]
    return dict(metadata=dict(season=season,start_gameweek=gw,through_gameweek=38,
        review_gameweek=max(src["history_gws"]),target_deadline=src["deadline"],calculated_at=src["cutoff"],
        selected_math=PROFILE,provider_commit=source_commit,official_source_sha256=src["source_sha256"],
        excluded_red_card_matches=excluded,scope="fresh_draft_forecast_no_model_promotion",
        limitations=["Prior season initializes team strength only; player features use current season.",
                     "Matches with unavailable red-card timing excluded from team process fit.",
                     "No future availability or transfer claims."]),
        tables=tables,pending_fixtures=forecasts["team_forecasts"]["pending_fixtures"],
        review_player_outcomes=review,roster=roster,teams=boot["teams"],
        decisions=decisions,player_history=gws)
