"""Day 2 VDS and METS ranking layer. No I/O or notebook execution.
Requires explicit prepared, same-edition cohorts. Does not derive FSE, EO or xPts.
Source: legacy_benchmarks/v1/notebooks/DAY2_source.ipynb, code cell 4.
"""
from math import isclose, isfinite

SOURCE_SHA256 = "fe4ee65ca3ff71dc6adbd2aa04aaa0a76d6cf1ef2d6df65da37200ce88c29965"

def _value(r, k, lo=None, hi=None):
    v = r[k]
    if isinstance(v, bool) or not isinstance(v,(int,float)) or not isfinite(v):
        raise ValueError(f"Invalid numeric field: {k}")
    if (lo is not None and v < lo) or (hi is not None and v > hi):
        raise ValueError(f"Out of bounds: {k}")
    return float(v)

def _cohort(rows):
    rows = list(rows)
    if not rows or any(type(r["id"]) is not int or r["id"] < 1 for r in rows) or len({r["id"] for r in rows}) != len(rows):
        raise ValueError("Expected nonempty cohort with unique FPL ids")
    return rows

def _normalize(rows, k, exposure=False):
    vals = [_value(r,k) for r in rows]
    if exposure:
        vals = [max(0.,v) for v in vals]
    lo, hi = min(vals), max(vals)
    if isclose(lo,hi):
        return [(100. if hi > 0 else 0.) if exposure else 50.] * len(rows)
    return [100.*((v-lo)/(hi-lo)) if not exposure else 100.*(v-lo)/(hi-lo) for v in vals]

def differential_ranking(qualified):
    """Already-qualified cohort; same hard-football tie order and stable sort as original."""
    rows = _cohort(qualified)
    xpts, leverage = _normalize(rows,"xpts_5gw"), _normalize(rows,"differential_leverage")
    output = []
    for r,x,u in zip(rows,xpts,leverage):
        m,f,b,h = (_value(r,k,0,100) for k in ("minutes_security_score","fixture_score","underlying_score","role_score_raw"))
        own = _value(r,"overall_ownership",0,8)
        if r["xpts_5gw"] <= 0 or f < 30 or b < 15:
            raise ValueError("Unqualified differential cohort")
        vds = round(.30*x+.20*m+.15*f+.15*b+.10*h+.10*u,1)
        output.append(dict(r,vds=vds,differential_score=vds,ownership_band=(
            "ULTRA DIFFERENTIAL" if own < 1 else "AGGRESSIVE DIFFERENTIAL" if own < 4 else "STANDARD DIFFERENTIAL")))
    return sorted(output,key=lambda r:(r["vds"],r["xpts_5gw"],r["minutes_security_score"],r["fixture_score"],r["underlying_score"]),reverse=True)

def exposure_scores(enriched):
    """Apply METS to the full enriched pool, not a prefiltered watchlist."""
    rows = _cohort(enriched)
    eo,gap,disagree = (_normalize(rows,k,True) for k in ("eo_excess_raw","projection_gap_raw","projection_disagreement_raw"))
    out=[]
    for r,e,g,d in zip(rows,eo,gap,disagree):
        start,p60 = (_value(r,k,0,100) for k in ("start_probability","p60_probability"))
        mins = _value(r,"expected_minutes_raw",0,90)
        risk = min(100.,max(0.,100.-(.45*start+.35*p60+.20*(mins/90.*100.))))
        f,h = (100.-_value(r,k,0,100) for k in ("fixture_score","role_support_score"))
        mets=.25*e+.25*g+.20*risk+.15*f+.10*h+.05*d
        out.append(dict(r,eo_excess_score=round(e,1),projection_weakness_score=round(g,1),
            minutes_risk_score=round(risk,1),fixture_risk_score=round(f,1),role_risk_score=round(h,1),
            model_disagreement_score=round(d,1),trap_score=round(max(0.,min(100.,mets)),1)))
    return out
