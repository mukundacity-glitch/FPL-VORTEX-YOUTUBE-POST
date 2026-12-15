"""Strict horizon totals. Blank rounds contribute no fixture, doubles contribute both."""
from math import isfinite, fsum


def total(rows, field):
    """No forecasts => unknown; never substitute zero for a missing estimate."""
    if not rows:
        return None
    values = [r.get(field) for r in rows]
    if any(type(v) not in (int, float) or not isfinite(v) or v < 0
           or (field == "cs_probability" and v > 1) for v in values):
        return None
    return fsum(values)
