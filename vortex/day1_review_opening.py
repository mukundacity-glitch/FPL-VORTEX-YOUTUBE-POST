"""Day 1 transition from the Market Outlook into the retrospective."""
from numbers import Integral


def review_handoff(gameweek, points, *, partial=False):
    if isinstance(gameweek, bool) or not isinstance(gameweek, Integral) or not 1 <= gameweek <= 38:
        raise ValueError("Review handoff requires the actual review Gameweek")
    if points is not None and (isinstance(points, bool) or not isinstance(points, Integral)):
        raise ValueError("Review handoff points must be verified whole FPL points")
    if partial:
        lead = f"Right, how's my Gameweek {gameweek} shaping up?"
        return lead + (f" I'm on {points} points so far." if points is not None else
                       " The points aren't confirmed yet.")
    lead = f"Right, how did my Gameweek {gameweek} actually go?"
    if points is None:
        return lead + " The score isn't available, so let's start with the lineup."
    return lead + f" I finished on {points} {'point' if points == 1 else 'points'}. Let's see where they came from."
