"""Independent Phase 4 team-odds/FDR replay from frozen Phase 3 lambdas.

Standard-library implementation. No model fitting, live data or publication.
"""
from math import exp, fsum, isfinite, isclose


def _marginal(rate):
    if isinstance(rate, bool) or not isinstance(rate, (int, float)) or not isfinite(rate) or not 0 < rate <= 40:
        raise ValueError("outside supported team-goals domain (0,40]")
    p = [exp(-rate)]
    while len(p) < 9 or fsum(p) < 1 - 5e-15:
        if len(p) >= 180:
            raise ValueError("Poisson tail did not converge")
        p.append(p[-1] * rate / len(p))
    return p


def project(home, away):
    h, a = _marginal(home), _marginal(away)
    mass = fsum(h)*fsum(a)
    out = {"home_win_probability": fsum(x*fsum(a[:i]) for i,x in enumerate(h))/mass,
           "away_win_probability": fsum(x*fsum(h[:i]) for i,x in enumerate(a))/mass,
           "draw_probability": fsum(x*y for x,y in zip(h,a))/mass,
           "poisson_matrix_covered_mass_0_to_8": fsum(h[:9])*fsum(a[:9]),
           "both_teams_score_probability": (1-h[0])*(1-a[0])}
    total = home + away
    for k in (1,2):
        out[f"over_{k}_5_goals_probability"] = 1-exp(-total)*(1+total+(total**2/2 if k==2 else 0))
    clip = lambda x: max(1., min(5., x))
    for side, goals, opp, rate in (("home",h,a,home),("away",a,h,away)):
        out[side+"_scores_probability"] = 1-goals[0]
        out[side+"_scores_2plus_probability"] = 1-fsum(goals[:2])
        out[side+"_clean_sheet_probability"] = opp[0]
        for kind, value in (("attack", 1+4*(3.2-rate)/2.8),
                            ("defence", 1+4*(exp(-.4)-opp[0])/(exp(-.4)-exp(-3.2)))):
            key = kind+"_fdr_"+side
            v = out[key] = clip(value)
            out[key+"_colour_band"] = "Green" if v<2.5 else "Blue" if v<3 else "Grey" if v<4 else "Red"
    return out


def replay(goals, probabilities, fdr):
    def indexed(rows):
        result = {r["fixture_id"]:r for r in rows}
        if not result or len(result)!=len(rows):
            raise ValueError("empty or duplicate fixture")
        return result
    projections, odds, ratings = map(indexed, (goals,probabilities,fdr))
    if not projections.keys()==odds.keys()==ratings.keys():
        raise ValueError("inconsistent fixture coverage")
    max_error = 0.
    checked = 0
    for fid, row in projections.items():
        for field in ("gameweek","home_team_id","away_team_id","forecast_timestamp","data_snapshot_timestamp",
                      "is_pre_deadline_data","model_lambda_home","model_lambda_away"):
            if not row[field]==odds[fid][field]==ratings[fid][field]:
                raise ValueError(f"{fid}: mixed identity ({field})")
        for field, expected in project(row["model_lambda_home"],row["model_lambda_away"]).items():
            for record in ([ratings[fid]] if "_fdr_" in field else
                           [odds[fid],ratings[fid]] if "_clean_sheet_" in field else [odds[fid]]):
                observed=record[field]
                if isinstance(expected,str):
                    if observed != expected: raise ValueError(f"{fid}: {field} mismatch")
                else:
                    if not isclose(expected,observed,rel_tol=0,abs_tol=1e-10):
                        raise ValueError(f"{fid}: {field} mismatch")
                    max_error=max(max_error,abs(expected-observed))
                checked+=1
    return {"fixtures":len(projections),"comparisons":checked,"max_absolute_error":max_error}
