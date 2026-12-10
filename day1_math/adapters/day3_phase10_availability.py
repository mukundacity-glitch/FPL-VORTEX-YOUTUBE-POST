"""Original Day 3 Phase 10 availability feature for the canonical input builder.

The pinned model uses the official next-round chance when present. With no
chance it maps the roster status using the model's original probabilities.
These are model inputs, not FPL confirmations, and do not constitute a released
forecast. This differs intentionally from the evidence-only availability view,
which uses null for unconfirmed information.
"""
from __future__ import annotations

from math import isfinite

_STATUS_WEIGHT = {"a": 1.0, "d": 0.75, "i": 0.0, "s": 0.0, "u": 0.0}


def model_probability(row):
    """Apply the pinned Phase 10 formula to validated official FPL fields."""
    status = row["status"]
    if not isinstance(status, str) or not status.strip():
        raise ValueError("Missing official availability status")
    chance = row["chance_of_playing_next_round"]
    if chance is not None:
        if type(chance) not in (int, float) or not isfinite(chance) or not 0 <= chance <= 100:
            raise ValueError("Invalid official chance of playing")
        return float(chance) / 100.0
    return _STATUS_WEIGHT.get(status.strip().lower(), 0.75)


def inputs(bootstrap):
    """Return one availability row per official player; fail on identity drift."""
    rows = bootstrap["elements"]
    if not isinstance(rows, list) or not rows:
        raise ValueError("Missing official player roster")
    result = {}
    codes = set()
    for row in rows:
        pid, code, team = row["id"], row["code"], row["team"]
        if any(type(n) is not int or n < 1 for n in (pid, code, team)) or pid in result or code in codes:
            raise ValueError("Invalid or duplicate official player identity")
        result[pid] = {
            "player_id": pid,
            "player_code": code,
            "team_id": team,
            "availability_probability": model_probability(row),
        }
        codes.add(code)
    return result
