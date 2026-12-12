"""Headless Day 3 2026/27 BPS residual features (not a bonus/xPts forecast).

Coefficients and estimation follow the owner's pinned Day 3 Phase 10 proxy.
They describe the original research model, not a new authority for all FPL
scoring seasons. The caller must supply verified settled GW totals exclusively.
"""
from collections import defaultdict
from math import sqrt

import numpy as np

SEASON = "2026-27"
WEIGHTS = {
    "assists": 9, "saves": 2, "penalties_saved": 7, "penalties_missed": -6,
    "yellow_cards": -3, "red_cards": -9, "own_goals": -6,
}
POSITIONS = {
    "GK": (12,12,-4), "DEF": (12,12,-4), "MID": (18,0,0), "FWD": (24,0,0),
}
FIELDS = ("minutes","bps","goals_scored","clean_sheets","goals_conceded",*WEIGHTS)
PRIOR_APPEARANCES = 12.0
SD_FLOOR = 2.0


def observed_proxy(position, stats):
    if position not in POSITIONS:
        raise ValueError("Unknown Day 3 bonus position")
    values = {k:stats[k] for k in FIELDS}
    if not all(type(v) is int and (v>=0 or k=="bps") for k,v in values.items()):
        raise ValueError("Invalid settled BPS measurement")
    if values["minutes"] >270:
        raise ValueError("Invalid gameweek minutes")
    goal, clean, conceded=POSITIONS[position]
    minutes=values["minutes"]
    # The original proxy uses 1–60 inclusive here, not FPL appearance points.
    appearance = 6 if minutes>60 else 3 if minutes else 0
    return appearance+goal*values["goals_scored"]+clean*values["clean_sheets"]+conceded*values["goals_conceded"]+sum(
        weight*values[k] for k,weight in WEIGHTS.items())


def profiles(rows, *, roster, season, settled_gameweeks, target_gw):
    if season!=SEASON or type(target_gw) is not int or not 1<=target_gw<=38:
        raise ValueError("Unsupported Day 3 bonus season or target")
    permitted=set(settled_gameweeks)
    if not permitted or len(permitted)!=len(settled_gameweeks) or not all(type(g) is int and 1<=g<target_gw for g in permitted):
        raise ValueError("BPS history must be explicitly settled and prior to target")
    seen, observations, games=set(), [], set()
    for row in rows:
        code,gw,position,stats=(row[k] for k in ("player_code","gameweek","position","stats"))
        if type(code) is not int or code<1 or gw not in permitted or (code,gw) in seen or roster.get(code)!=position:
            raise ValueError("Conflicting BPS observation identity")
        seen.add((code,gw)); games.add(gw)
        proxy=observed_proxy(position,stats)
        mins=stats["minutes"]
        if mins:
            residual=stats["bps"]-proxy
            observations.append((gw,code,position,mins,residual))
    if games!=permitted or not observations or {p for _,_,p,_,_ in observations}!=set(POSITIONS):
        raise ValueError("Incomplete BPS history or position cohort")
    max_gw=max(row[0] for row in observations)
    per90=np.asarray([90*r/max(15,m) for _,_,_,m,r in observations],float)
    lower,upper=np.quantile(per90,[.01,.99])
    if upper>lower:
        per90=np.clip(per90,lower,upper)
    pos_buckets,players=defaultdict(list),defaultdict(list)
    for (gw,code,position,mins,residual), norm in zip(observations,per90):
        line=(.85**(max_gw-gw),mins,residual,float(norm))
        pos_buckets[position].append(line)
        players[code].append(line)
    def rate(lines):
        return 90*sum(w*r for w,_,r,_ in lines)/sum(w*m for w,m,_,_ in lines)
    priors={p:(rate(lines),max(SD_FLOOR,float(np.std([x[3] for x in lines],ddof=0)))) for p,lines in pos_buckets.items()}
    out={}
    for code,position in roster.items():
        prior,prior_sd=priors[position]
        lines=players.get(code,[])
        n=sum(w*min(m/90,1.) for w,m,_,_ in lines)
        raw=rate(lines) if lines else prior
        variance=prior_sd**2
        if n>=2:
            total=sum(w for w,*_ in lines)
            loc=sum(w*x for w,_,_,x in lines)/total
            weighted=sum(w*(x-loc)**2 for w,_,_,x in lines)/total
            variance=(n*weighted+PRIOR_APPEARANCES*variance)/(n+PRIOR_APPEARANCES)
        out[code]={"bps_residual_per90":(n*raw+PRIOR_APPEARANCES*prior)/(n+PRIOR_APPEARANCES),
                   "bps_residual_sd_per90":max(SD_FLOOR,sqrt(variance)),
                   "bps_evidence_reliability":n/(n+PRIOR_APPEARANCES)}
    return out
