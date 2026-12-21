"""Headless original Day3 phase-10 rate component, not a complete forecast.

Inputs are provider match observations already mapped from season IDs to stable
player codes and a complete shot ledger. Coverage is explicit so that missing
shot files cannot masquerade as zero penalties. Source capture/admission is
the caller's responsibility; this component never declares a snapshot fresh.
"""
from datetime import datetime
from math import isfinite
from collections import defaultdict

POSITIONS = {"GOALKEEPER":"GK","DEFENDER":"DEF","MIDFIELDER":"MID","FORWARD":"FWD",
             "GK":"GK","DEF":"DEF","MID":"MID","FWD":"FWD"}
FIELDS = ("npxg","xa","penalty_xg","saves")

def _num(n):
    if isinstance(n,bool) or not isfinite(float(n)) or float(n)<0:
        raise ValueError("expected finite nonnegative measurement")
    return float(n)

def _time(v):
    d=datetime.fromisoformat(v.replace("Z","+00:00"))
    if d.utcoffset() is None:
        raise ValueError("timestamp must include timezone")
    return d

def player_rates(matches, shots, *, shot_coverage, roster, cutoff):
    """Original 90-day weighted per-90 rates with 900-minute position shrinkage.

    shot_coverage contains (season_label, match_id) pairs attested by the
    upstream loader, including matches with no penalties. Role changes retain
    historical positions when computing priors and current position for shrinkage.
    """
    limit=_time(cutoff)
    coverage=set(shot_coverage)
    penalty=defaultdict(float)
    shot_keys=set()
    for r in shots:
        season,match=r["season_label"],r["match_id"]
        if "-prem-" not in match.lower():
            continue
        key=(season,match,r["shot_index"])
        if key in shot_keys or (season,match) not in coverage:
            raise ValueError("duplicate or unverified shot")
        shot_keys.add(key)
        if str(r["situation"]).lower()=="penalty":
            penalty[season,match,r["player_code"]]+=_num(r["xg"])
    observed=set()
    def blank(): return [0.0]*5
    by_player,by_position=defaultdict(blank),defaultdict(blank)
    for r in matches:
        season,match,p=r["season_label"],r["match_id"],r["player_code"]
        if "-prem-" not in match.lower():
            continue
        key=(season,match,p)
        delta=(limit-_time(r["match_date"])).total_seconds()
        if key in observed or (season,match) not in coverage or delta <= 0:
            raise ValueError("duplicate, not pre-cutoff, or missing shot coverage")
        observed.add(key)
        w=0.5**(delta/(86400*90))
        pen=penalty.get(key,0.)
        values=(_num(r["minutes_played"]),max(0.,_num(r["xg"])-pen),_num(r["xa"]),pen,_num(r["saves"]))
        for bucket in (by_player[p],by_position[POSITIONS[r["historical_position"].upper()]]):
            for i,v in enumerate(values): bucket[i]+=w*v
    if not observed or set(penalty)-observed:
        raise ValueError("empty league inputs or penalty without matching player observation")
    out={}
    for p,raw_pos in roster.items():
        pos=POSITIONS[raw_pos.upper()]
        obs=by_player[p]; prior=by_position[pos]
        if prior[0]<=0:
            raise ValueError("missing historical position cohort")
        rel=obs[0]/(obs[0]+900.)
        row={"effective_minutes":obs[0],"reliability":rel}
        for i,name in enumerate(FIELDS,1):
            mean=90*prior[i]/prior[0]
            sample=90*obs[i]/obs[0] if obs[0] else mean
            row[name+"_per90"]=0. if name=="saves" and pos!="GK" else rel*sample+(1-rel)*mean
        out[p]=row
    return out
