"""Research handoff for main Day 1 consumers, not Value Board or production."""
from collections import defaultdict
from math import fsum, isfinite


def unique(rows, keys):
    out={}
    for r in rows:
        k=tuple(r[x] for x in keys)
        if k in out:
            raise ValueError("Duplicate forecast identity")
        out[k]=r
    return out


def finite(v):
    if v is None or isinstance(v,bool) or not isfinite(float(v)):
        raise ValueError("Missing forecast metric")
    return float(v)


def build(doc):
    if (doc["schema"]!="day1-live-forecast-v1" or doc["forecast_recomputed"] is not True
            or doc["production_enabled"] is not False):
        raise ValueError("Expected fresh research forecast")
    start=doc["start_gameweek"]
    tables=doc["tables"]
    by_player=defaultdict(dict)
    weekly=[]
    for (pid,gw),r in unique(tables["player_gameweek"],("player_id","gameweek")).items():
        if not start<=gw<=38:
            raise ValueError("Unexpected forecast horizon")
        status=r["coverage"]
        if status not in ("pending","complete","blank"):
            raise ValueError("Unknown coverage state")
        xp=None if status=="pending" else finite(r["analytical_xpts"])
        mins=None if status=="pending" else finite(r["expected_minutes"])
        if status=="blank" and (xp!=0 or mins!=0 or r["fixture_count"]!=0):
            raise ValueError("Nonzero blank gameweek")
        row=dict(r,gameweek_expected_points=xp)
        weekly.append(row)
        by_player[pid][gw]=row
    horizon={}
    for pid,weeks in by_player.items():
        if set(weeks)!=set(range(start,39)):
            raise ValueError("Incomplete player forecast horizon")
        nxt=weeks[start]
        h=dict(player_id=pid,team_id=nxt["team_id"],
               next_gw_xpts=nxt["gameweek_expected_points"],
               expected_minutes_next_gw=nxt["expected_minutes"] if nxt["coverage"]!="pending" else None)
        for n in (3,5,6,8,10):
            values=[weeks[g]["gameweek_expected_points"] for g in range(start,min(39,start+n))]
            h[f"next_{n}_xpts"]=fsum(values) if all(v is not None for v in values) else None
        horizon[pid]=h
    fdr=[]
    for (_,),r in unique(tables["team_fixture"],("fixture_id",)).items():
        for side in ("home","away"):
            fdr.append(dict(fixture_id=r["fixture_id"],gameweek=r["gameweek"],
                team_id=r[side+"_team_id"],attack_fdr_model=finite(r["attack_fdr_"+side]),
                defence_fdr_model=finite(r["defence_fdr_"+side]),
                overall_fdr_model=finite(r["overall_fdr_"+side])))
    return dict(schema="day1-main-content-shadow-v1",season=doc["season"],gameweek=start,
        cutoff=doc["cutoff"],model=doc["model"],production_enabled=False,
        player_gameweek=weekly,player_horizon=list(horizon.values()),fixture_fdr=fdr,
        player_fixture=tables["player_fixture"],team_fixture=tables["team_fixture"],
        pending_fixtures=tables["pending_fixtures"],
        limitations=["Analytical research values; no return distributions or promotion.",
                     "Separate from production notebook and Value Board; no renderer invoked."])
