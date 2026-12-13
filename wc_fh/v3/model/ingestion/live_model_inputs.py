"""Observation adapters ported from pinned original live runner.
No forecasting, decisions, rendering, or publication.
"""
from pathlib import Path
import pandas as pd
from ..adapters.day3_bps import FIELDS
from .settled_player_lines import fixture_lines
from .local_rate_inputs import stamp, integer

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



