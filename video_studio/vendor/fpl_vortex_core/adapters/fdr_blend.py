"""Alternate research candidate with fixed shrinkage to earlier venue totals."""

from .fdr import FdrResearchCandidate

VENUE_WEIGHT = .5


def mix_scores(strength, venue, venue_weight):
    """Blend two whole score distributions; all reported metrics stay coherent."""
    import numpy as np
    if type(venue_weight) not in (int, float) or not 0 <= venue_weight <= 1:
        raise ValueError("Invalid venue probability weight")
    shape = max(len(strength), len(venue))
    result = np.zeros((shape, shape), dtype=float)
    for matrix, weight in ((strength, 1-venue_weight), (venue, venue_weight)):
        if (matrix.shape != (len(matrix), len(matrix)) or not np.isfinite(matrix).all() or
                (matrix < 0).any() or not np.isclose(matrix.sum(), 1, rtol=0, atol=1e-9)):
            raise ValueError("Invalid input score distribution")
        result[:len(matrix), :len(matrix)] += weight*matrix
    return result


class FdrVenueBlend(FdrResearchCandidate):
    model_id = "shadow_fdr_venue_shrinkage_fixed_half_v1"

    def predict_many(self, evidence, target_gameweeks):
        return super().predict_many(evidence, target_gameweeks, venue_weight=VENUE_WEIGHT)
