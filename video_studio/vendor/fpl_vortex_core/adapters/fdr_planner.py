"""Build a fresh, isolated FDR planning board from an independently pinned archive."""

import argparse
from collections import defaultdict
from datetime import datetime, timedelta, timezone
import gzip
import hashlib
import json
from pathlib import Path
from statistics import mean

from .fdr import FdrResearchCandidate
from .fdr_archive import fdr_archive_evidence
from .fdr_blend import FdrVenueBlend
from ..ingestion.point_in_time import instant
from ..contracts.shared_bundle import shared_manifest

HORIZONS = (1, 3, 5, 6, 8)


def _rollup(team, start, horizon, picks, unresolved, unassigned):
    end = min(38, start + horizon - 1)
    rows = [r for r in picks if start <= r["gameweek"] <= end]
    blocked = [r for r in unresolved if start <= r["gameweek"] <= end]
    coverage = []
    for gw in range(start, end + 1):
        have = sum(1 for r in rows if r["gameweek"] == gw)
        waiting = sum(1 for r in blocked if r["gameweek"] == gw)
        status = ("partial" if have else "pending") if waiting else (
                 "scheduled" if have else ("unassigned_fixture" if unassigned else "blank_in_schedule"))
        coverage.append(dict(gameweek=gw, known_fixtures=have, pending_fixtures=waiting, status=status))
    count = len(rows)
    return {
        "team_id": team, "start_gameweek": start, "end_gameweek": end,
        "requested_horizon": horizon, "season_truncated": end-start+1 < horizon,
        "known_fixtures": count, "unassigned_fixture_ids": sorted(unassigned),
        "coverage": coverage,
        "fixture_ids": [r["fixture_id"] for r in rows],
        "mean_attack_fdr": mean(r["attack_fdr"] for r in rows) if count else None,
        "mean_defence_fdr": mean(r["defence_fdr"] for r in rows) if count else None,
        "mean_overall_fdr": mean(r["overall_fdr"] for r in rows) if count else None,
        "known_fixtures_expected_goals": sum(r["projected_goals"] for r in rows) if count else None,
        "known_fixtures_expected_clean_sheets": sum(r["cs_probability"] for r in rows) if count else None,
        "partial_schedule": bool(blocked or unassigned),
    }


def plan(root, path, *, expected_sha256, now=None, historical_replay=False, venue_blend=False, through_gameweek=None):
    """Return team rollups; never treat an unknown kickoff or unassigned match as a result."""
    path = Path(path)
    evidence = fdr_archive_evidence(path, expected_sha256=expected_sha256, allow_pending=True)
    src_bytes = path.read_bytes()
    if hashlib.sha256(src_bytes).hexdigest() != expected_sha256:
        raise ValueError("Archive changed while opening the planner")
    source = json.loads(gzip.decompress(src_bytes))
    payload = evidence["payload"]
    observed = instant(evidence["observed_at"])
    fetched = instant(evidence["effective_at"])
    now = instant(now) if now is not None else datetime.now(timezone.utc)
    start = payload["fdr_target_gameweek"]
    if through_gameweek is not None and (type(through_gameweek) is not int
                                         or not start <= through_gameweek <= 38):
        raise ValueError("Invalid final forecast gameweek")
    end = through_gameweek or min(start + max(HORIZONS) - 1, 38)
    deadline = instant(payload["target_deadline"])
    if now < observed:
        raise ValueError("Archive comes from the future")
    if not historical_replay and (now >= deadline or now - fetched > timedelta(hours=12)):
        raise ValueError("No fresh pre-deadline archive for the current target")
    teams = payload["fdr_team_ids"]
    events = {}
    for row in source["bootstrap"]["events"]:
        gw = row["id"]
        if type(gw) is not int or not 1 <= gw <= 38 or gw in events:
            raise ValueError("Invalid or duplicate schedule round")
        events[gw] = instant(row["deadline_time"])
    targets = range(start, end + 1)
    if any(gw not in events or observed >= events[gw] for gw in targets):
        raise ValueError("Missing or incorrect upcoming round deadline")
    if any(events[gw] >= events[gw+1] for gw in range(start, end)):
        raise ValueError("Round deadlines are not increasing")
    fixtures, pending, unassigned, seen = [], defaultdict(list), defaultdict(list), set()
    kickoff_by_team = set()
    for row in source["fixtures"]:
        fid, gw = row["id"], row["event"]
        if type(fid) is not int or fid <= 0 or fid in seen:
            raise ValueError("Invalid or duplicate schedule fixture")
        seen.add(fid)
        if gw is not None and (type(gw) is not int or gw not in events):
            raise ValueError("Unknown fixture gameweek assignment")
        if gw is not None and gw not in targets:
            continue
        home, away = row["team_h"], row["team_a"]
        if any(type(t) is not int or t not in teams for t in (home, away)) or home == away:
            raise ValueError("Invalid club fixture identity")
        if row["finished"] is not False or any(row[key] is not None for key in ("team_h_score", "team_a_score")):
            raise ValueError("Unexpected result in future fixture schedule")
        when = row["kickoff_time"]
        if gw is None or when is None:
            for side in (home, away):
                if gw is None:
                    unassigned[side].append(fid)
                else:
                    pending[side].append(dict(fixture_id=fid, gameweek=gw))
            continue
        when = instant(when)
        if when < events[gw]:
            raise ValueError("Forecast fixture predates its own deadline")
        for side in (home, away):
            if (side, when) in kickoff_by_team:
                raise ValueError("Club double-booked at the same kickoff")
            kickoff_by_team.add((side, when))
        fixtures.append(dict(id=fid, event=gw, home=home, away=away,
                             deadline=events[gw].isoformat(), kickoff=when.isoformat(),
                             source_as_of_utc=None, fetched_at_utc=fetched.isoformat(),
                             available_at_utc=observed.isoformat()))
    payload["fdr_fixtures"] = fixtures
    candidate = (FdrVenueBlend if venue_blend else FdrResearchCandidate)(root)
    expected_modules = Path(root) / "legacy_benchmarks/v1/youtube/fpl_fdr"
    for module in (candidate.strength, candidate.prob, candidate.temporal):
        if Path(module.__file__).resolve().parent != expected_modules.resolve():
            raise ValueError("FDR source is outside the pinned local archive directory")
    predictions = candidate.predict_many(evidence, targets) if fixtures else []
    by_team = defaultdict(list)
    by_fixture = {f["id"]: f for f in fixtures}
    for row in predictions:
        row["kickoff_utc"] = by_fixture[row["fixture_id"]]["kickoff"]
        by_team[row["team_id"]].append(row)
    if len(predictions) != 2*len(fixtures):
        raise RuntimeError("Schedule does not match forecast coverage")
    return {
        "mode": "historical_replay" if historical_replay else "fresh_shadow",
        "model_id": candidate.model_id, "production_release_enabled": False,
        "shared_contract_sha256": shared_manifest(root)["contract_sha256"],
        "season": payload["season"], "start_gameweek": start,
        "source_observed_at": observed.isoformat(), "source_fetched_at": fetched.isoformat(),
        "generated_at": now.isoformat(),
        "target_deadline": deadline.isoformat(), "archive_sha256": expected_sha256,
        "predictions": predictions,
        "horizons": [_rollup(team, start, horizon, by_team[team], pending[team], unassigned[team])
                     for horizon in HORIZONS for team in sorted(teams)],
    }


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, default=Path("."))
    cli.add_argument("--archive", type=Path, required=True)
    cli.add_argument("--sha256", required=True)
    cli.add_argument("--historical-replay", action="store_true")
    cli.add_argument("--venue-blend", action="store_true", help="alternate research candidate, never production")
    args = cli.parse_args()
    print(json.dumps(plan(args.root, args.archive, expected_sha256=args.sha256,
                         historical_replay=args.historical_replay, venue_blend=args.venue_blend), indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
