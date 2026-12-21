"""Original notebook regulation-time calculation; verified scoring events required."""
import numpy as np

def _timeline_from_verified_goals(goals: list[dict], expected: tuple[int, int]) -> dict[str, float]:
    if any(goal.get("side") not in ("h", "a") for goal in goals):
        raise ValueError("Invalid archived scoring side")
    if (sum(goal["side"] == "h" for goal in goals),
            sum(goal["side"] == "a" for goal in goals)) != expected:
        raise ValueError("Archived goal totals do not match FPL score")
    totals = {"winning": 0.0, "drawing": 0.0, "losing": 0.0}
    home_score = away_score = 0
    previous = 0.0
    for goal in goals:
        minute = float(goal["minute"])
        if not np.isfinite(minute) or not previous <= minute <= 90:
            raise ValueError("Archived goals are not chronological within regulation")
        state = "winning" if home_score > away_score else "losing" if home_score < away_score else "drawing"
        totals[state] += minute - previous
        if goal["side"] == "h":
            home_score += 1
        elif goal["side"] == "a":
            away_score += 1
        else:
            raise ValueError("Invalid archived scoring side")
        previous = minute
    state = "winning" if home_score > away_score else "losing" if home_score < away_score else "drawing"
    totals[state] += 90.0 - previous
    if abs(sum(totals.values()) - 90.0) > 1e-7:
        raise ValueError("Goal states did not total 90 minutes")
    return totals
