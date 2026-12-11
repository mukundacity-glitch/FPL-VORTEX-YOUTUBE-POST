"""Day 3 local forecast kernels.

Fixture ratings copied from fpl_fdr/vendor/day3_fixture_forecast.py.
Team odds and Phase 10 helpers copied from MY-FPL-DATA at
5a268e9962afeadc0bf49a54e315df16848d2bec (Day 3 odds and original Day 1 adapters).
These calculations consume the notebook's frozen match data and model inputs.
"""
import math
from math import exp, fsum, isfinite

import numpy as np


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


def _vx_phase4_clip_fdr(value):
    value = float(value)
    if not np.isfinite(value):
        raise RuntimeError(f"Non-finite FDR value: {value}")
    return float(min(5.0, max(1.0, value)))


def vx_phase4_attack_fdr(lambda_for):
    """
    Continuous attack difficulty. Lower = easier attacking fixture.
    Formula requested for V1; output boundary-clipped to the defined 1..5 scale.
    """
    lam = float(lambda_for)
    if not np.isfinite(lam) or lam <= 0:
        raise RuntimeError(f"Attack FDR requires finite positive lambda, got {lam}")
    raw = 1.0 + 4.0 * (3.2 - lam) / 2.8
    return _vx_phase4_clip_fdr(raw)


def vx_phase4_defence_fdr(clean_sheet_probability):
    """
    Continuous defensive difficulty. Lower = easier clean-sheet environment.
    """
    p_cs = float(clean_sheet_probability)
    if not np.isfinite(p_cs) or not 0.0 <= p_cs <= 1.0:
        raise RuntimeError(f"Defence FDR requires CS probability in [0,1], got {p_cs}")
    easy_cs = math.exp(-0.4)
    hard_cs = math.exp(-3.2)
    raw = 1.0 + 4.0 * (easy_cs - p_cs) / (easy_cs - hard_cs)
    return _vx_phase4_clip_fdr(raw)


def vx_phase4_fdr_colour_band(fdr_value):
    """Classify the full FDR value; rounding is only for displayed text."""
    value = float(fdr_value)
    if not np.isfinite(value) or not 0.0 <= value <= 5.0:
        raise RuntimeError(f"FDR colour band requires value in [0,5], got {value}")
    if value < 2.5:
        return "Green"
    if value < 3.0:
        return "Blue"
    if value < 4.0:
        return "Grey"
    return "Red"


def _vx_phase10_weighted_mean(values, weights):
    v = np.asarray(values, dtype=float)
    w = np.asarray(weights, dtype=float)
    mask = np.isfinite(v) & np.isfinite(w) & (w > 0)
    if not np.any(mask):
        return np.nan
    return float(np.average(v[mask], weights=w[mask]))


def _vx_phase10_expected_floor_poisson(mu, divisor, tail=30):
    mu = float(max(0.0, mu))
    probs = [math.exp(-mu)]
    for k in range(1, int(tail) + 1):
        probs.append(probs[-1] * mu / k)
    # Remaining tail is negligible for football-count means at chosen support.
    return float(sum((k // int(divisor)) * probs[k] for k in range(len(probs))))


def _vx_phase10_prob_ge_poisson(mu, threshold, tail=40):
    mu = float(max(0.0, mu))
    p = math.exp(-mu)
    cdf = p if threshold > 0 else 0.0
    for k in range(1, int(threshold)):
        p = p * mu / k
        cdf += p
    return float(np.clip(1.0 - cdf, 0.0, 1.0))


def _vx_phase10_return_stats(samples):
    a = np.asarray(samples, dtype=float)
    if a.size == 0 or not np.isfinite(a).any():
        return {
            "return_mc_mean": np.nan, "return_mc_std": np.nan,
            "return_p10": np.nan, "return_p25": np.nan, "return_p50": np.nan,
            "return_p75": np.nan, "return_p90": np.nan,
            "prob_10_plus": np.nan, "prob_15_plus": np.nan,
        }
    return {
        "return_mc_mean": float(np.mean(a)),
        "return_mc_std": float(np.std(a, ddof=0)),
        "return_p10": float(np.quantile(a, 0.10)),
        "return_p25": float(np.quantile(a, 0.25)),
        "return_p50": float(np.quantile(a, 0.50)),
        "return_p75": float(np.quantile(a, 0.75)),
        "return_p90": float(np.quantile(a, 0.90)),
        "prob_10_plus": float(np.mean(a >= 10.0)),
        "prob_15_plus": float(np.mean(a >= 15.0)),
    }
