"""Conditional score-outcome intervals from the exact final forecast distribution."""
import numpy as np


def score_intervals(matrix, level=.8):
    """Equal-tail discrete prediction intervals; not parameter confidence intervals."""
    matrix = np.asarray(matrix, dtype=float)
    if (matrix.ndim != 2 or not matrix.size or not np.isfinite(matrix).all()
            or (matrix < 0).any() or abs(matrix.sum()-1) > 1e-8
            or not 0 < level < 1):
        raise ValueError("Invalid score distribution or interval level")
    alpha = (1-level)/2
    def interval(marginal):
        cumulative = np.cumsum(marginal)
        lower = int(np.searchsorted(cumulative, alpha))
        upper = int(np.searchsorted(cumulative, 1-alpha))
        return {"lower":lower, "upper":upper,
                "mass":float(marginal[lower:upper+1].sum())}
    return {"level":level, "kind":"conditional discrete score-outcome prediction interval",
            "home":interval(matrix.sum(axis=1)), "away":interval(matrix.sum(axis=0)),
            "calibration":"not independently validated; excludes parameter uncertainty"}


def interval_coverage(rows):
    n = hits = 0
    for row in rows:
        for side in ("home","away"):
            info = row.get("score_intervals") or {}
            bounds = info.get(side) or {}
            lo, hi = bounds.get("lower"), bounds.get("upper")
            if (info.get("level") != .8 or type(lo) is not int or type(hi) is not int
                    or not 0 <= lo <= hi):
                continue
            n += 1
            hits += lo <= row[side+"_goals"] <= hi
    return {"nominal_level":.8, "team_observations":n, "covered":hits,
            "empirical_coverage":hits/n if n else None,
            "status":"descriptive coverage of original forecast intervals" if n else "no archived intervals scored"}
