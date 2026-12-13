"""Research-only 0 / 1–59 / 60+ minute distribution for one FPL fixture.

This module never updates the selected forecast, xPts or publishing pointer.
It consumes already-admitted, chronological same-club minutes, newest last.
Missing minutes are not a verified zero. No claims about starts or injuries
are inferred from the three buckets.
"""
from dataclasses import dataclass
from math import isfinite
from numbers import Real

STATES = ("no_appearance", "under_60", "at_least_60")
DEFAULT_CENTERS = (0.0, 24.0, 82.0)


def bucket(minutes):
    if (isinstance(minutes, bool) or not isinstance(minutes, Real)
            or not isfinite(minutes) or not 0 <= minutes <= 90 or int(minutes) != minutes):
        raise ValueError("Expected verified integral single-fixture minutes in [0, 90]")
    return 0 if minutes == 0 else 1 if minutes < 60 else 2


@dataclass(frozen=True)
class MinutesDistribution:
    p_no_appearance: float
    p_under_60: float
    p_at_least_60: float
    x_minutes: float

    @property
    def probabilities(self):
        return (self.p_no_appearance, self.p_under_60, self.p_at_least_60)


def estimate(history, *, prior_probabilities, centers=DEFAULT_CENTERS,
             decay=0.85, prior_weight=0.5, availability=None):
    """Return a coherent conditional estimate or None when evidence is missing.

    Availability, if explicitly supplied from current evidence, represents a
    probability of being available conditional on which the role model applies;
    it is not fitted or used in the historical replay. A verified zero forces
    no appearance, even when the player has no usable role history.
    """
    if not (isfinite(decay) and 0 < decay <= 1 and isfinite(prior_weight) and prior_weight > 0):
        raise ValueError("Invalid minutes shrinkage or recency")
    if len(prior_probabilities) != 3 or any(not isfinite(p) or not 0 < p < 1 for p in prior_probabilities):
        raise ValueError("Require three positive prior probabilities")
    if abs(sum(prior_probabilities) - 1) > 1e-10:
        raise ValueError("Minutes prior must sum to one")
    if not (len(centers) == 3 and centers[0] == 0 and 1 <= centers[1] <= 59 and 60 <= centers[2] <= 90):
        raise ValueError("Invalid prior bucket centers")
    if availability is not None and (isinstance(availability, bool) or not isinstance(availability, Real)
                                     or not isfinite(availability) or not 0 <= availability <= 1):
        raise ValueError("Invalid availability probability")
    observations = [(bucket(minutes), minutes) for minutes in history]
    if availability == 0:
        return MinutesDistribution(1.0, 0.0, 0.0, 0.0)
    if not observations:
        return None
    state_weights = [p * prior_weight for p in prior_probabilities]
    state_total_minutes = [w * m for w, m in zip(state_weights, centers)]
    for age, (state, minutes) in enumerate(reversed(observations)):
        weight = decay ** age
        state_weights[state] += weight
        state_total_minutes[state] += weight * minutes
    total = sum(state_weights)
    p0, p_lt60, p60 = (w / total for w in state_weights)
    avail = 1.0 if availability is None else availability
    return MinutesDistribution((1 - avail) + avail * p0, avail * p_lt60, avail * p60,
                               avail * sum(state_total_minutes) / total)
