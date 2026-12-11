"""Observed effective ownership from a settled, explicit FPL cohort.

This is not a pre-deadline projection, a data collector, or a production feed.
The caller must verify the official settlement and the sample's provenance.
Only aggregate scoring exposure leaves the calculation.
"""
import argparse
import json
from pathlib import Path
import re

from ..ingestion.point_in_time import instant

CHIPS = (None, "wildcard", "freehit", "bboost", "3xc")


def _id(value):
    return type(value) is int and value > 0


def aggregate(*, season, gameweek, cohort, settlement, observed_at, sample):
    """Return ownership, scoring share and EO separately for each player."""
    match = re.fullmatch(r"(20[0-9]{2})-([0-9]{2})", season) if isinstance(season, str) else None
    if (not match or (int(match[1]) + 1) % 100 != int(match[2])
            or not _id(gameweek) or gameweek > 38 or not isinstance(cohort, str)
            or not cohort.strip() or len(cohort) > 120):
        raise ValueError("Invalid season, gameweek or cohort")
    clock = instant(observed_at)
    if (settlement["season"] != season or settlement["gameweek"] != gameweek
            or settlement["finished"] is not True or settlement["data_checked"] is not True):
        raise ValueError("Expected an independently settled gameweek")
    settled_at = instant(settlement["observed_at"])
    if not instant(settlement["deadline_at"]) < settled_at <= clock:
        raise ValueError("Invalid settlement or sample chronology")
    if not isinstance(sample, list) or not 0 < len(sample) <= 200_000:
        raise ValueError("A nonempty bounded cohort sample is required")

    handles, totals = set(), {}
    for entry in sample:
        key = entry["sample_id"]
        chip = entry["active_chip"]
        picks = entry["picks"]
        if (entry["season"] != season or entry["gameweek"] != gameweek
                or not settled_at <= instant(entry["observed_at"]) <= clock
                or not isinstance(key, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", key)
                or key in handles or chip not in CHIPS or not isinstance(picks, list) or len(picks) != 15):
            raise ValueError("Duplicate or invalid cohort entry")
        handles.add(key)
        ids, scoring, bonuses = set(), 0, 0
        permitted_boost = 3 if chip == "3xc" else 2
        for pick in picks:
            player, multiplier = pick["player_id"], pick["multiplier"]
            if (not _id(player) or player in ids or type(multiplier) is not int
                    or multiplier not in (0, 1, permitted_boost)):
                raise ValueError("Duplicate player or invalid FPL multiplier")
            ids.add(player)
            scoring += multiplier > 0
            bonuses += multiplier > 1
            counts = totals.setdefault(player, [0, 0, 0])
            counts[0] += 1
            counts[1] += multiplier > 0
            counts[2] += multiplier
        if bonuses > 1 or scoring > (15 if chip == "bboost" else 11):
            raise ValueError("Impossible scoring lineup or captaincy")
    n = len(handles)
    return dict(schema_version="fpl_observed_cohort_eo_v1", scope="settled_cohort_only",
                production_release_enabled=False, season=season, gameweek=gameweek, cohort=cohort,
                observed_at=clock.isoformat(), sample_size=n,
                players=[dict(player_id=p, selected_count=owned, scoring_count=scoring,
                    scoring_multiplier_sum=multiplier, ownership_percent=100*owned/n,
                    scoring_lineup_percent=100*scoring/n, effective_ownership_percent=100*multiplier/n)
                    for p,(owned,scoring,multiplier) in sorted(totals.items())])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("anonymized_cohort", type=Path)
    args = parser.parse_args()
    with args.anonymized_cohort.open("rb") as source:
        raw = source.read(32_000_001)
    if len(raw) > 32_000_000:
        raise ValueError("Ownership sample file is too large")
    print(json.dumps(aggregate(**json.loads(raw)), indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
