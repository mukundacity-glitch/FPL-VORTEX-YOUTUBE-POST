"""Independent Day3 notebook cell 10 Phase3 goal projection, without notebook I/O.

Input: point-in-time component baselines, venue-specific strengths and context.
The structural range can consume already-frozen uncertainty; that mode does not
independently validate the underlying team's uncertainty or estimate accuracy.
"""
from math import exp, hypot, isfinite, sqrt


def number(value, name, *, zero=False):
    if isinstance(value,bool) or not isinstance(value,(int,float)) or not isfinite(value) or value<0 or (value==0 and not zero):
        raise ValueError(f"invalid {name}")
    return value


def team_uncertainty(*, prior_weight, current_season_weight, prior_uncertainty,
                     recency_effective_sample_size, completed_matches):
    """Independent implementation of the original phase-2 state → uncertainty."""
    for k,v in (("prior_weight",prior_weight),("current_season_weight",current_season_weight)):
        if number(v,k,zero=True)>1: raise ValueError(k)
    u=number(prior_uncertainty,"prior_uncertainty",zero=True)
    sample_u=0.
    if current_season_weight>0:
        n=recency_effective_sample_size
        if n is None or not isfinite(n) or n<=0: n=completed_matches
        sample_u=1/sqrt(max(1,number(n,"completed_matches",zero=True)))
    return hypot(prior_weight*u,current_season_weight*sample_u)


def project(row, *, fixture_uncertainty):
    u=number(fixture_uncertainty,"fixture_uncertainty",zero=True)
    result={"model_confidence":exp(-u)}
    for side,opp in (("home","away"),("away","home")):
        def x(field,allow_zero=False):
            return number(row[field],field,zero=allow_zero)
        baseline=x(f"league_{side}_nonpenalty_baseline")
        pen_base=x(f"league_{side}_penalty_baseline",True)
        npg=baseline*x(f"{side}_attack_strength")*x(f"{opp}_defensive_weakness")*x(f"context_{side}_multiplier")
        pen=pen_base*x(f"{side}_penalty_attack_signal")*x(f"{opp}_penalty_defence_signal")*x(f"context_{side}_penalty_multiplier")
        total=npg+pen
        prefix=f"model_lambda_{side}"
        result.update({f"league_{side}_scoring_baseline":baseline+pen_base,prefix:total,
                       prefix+"_nonpenalty":npg,prefix+"_penalty":pen,
                       prefix+"_low":total*exp(-u),prefix+"_high":total*exp(u)})
    return result
