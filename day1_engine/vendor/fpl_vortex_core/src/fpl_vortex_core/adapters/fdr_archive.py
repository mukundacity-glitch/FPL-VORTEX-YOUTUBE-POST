"""Run archived raw FDR math on the next GW actually observed by a pinned archive.

This is an execution/integrity check. A current archive cannot establish what was
known before older deadlines and this function never reconstructs those folds.
"""

import gzip
import hashlib
import json
import re
from pathlib import Path

from .fdr import FdrResearchCandidate
from ..ingestion.point_in_time import instant


def fdr_archive_evidence(path, *, expected_sha256, allow_pending=False):
    raw = Path(path).read_bytes()
    if not re.fullmatch(r"[0-9a-f]{64}", expected_sha256) or hashlib.sha256(raw).hexdigest() != expected_sha256:
        raise ValueError("Independent archive checksum mismatch")
    archive = json.loads(gzip.decompress(raw))
    if archive["schema_version"] != 1:
        raise ValueError("Unsupported independent archive version")
    observed = instant(archive["generated_at"])
    fetched = instant(archive["source_snapshot_at"])
    target = archive["next_gameweek"]
    tags = archive["bootstrap"]["events"]
    targets = [row for row in tags if row["id"] == target]
    if (type(target) is not int or not 1 <= target <= 38 or len(targets) != 1
            or targets[0]["is_next"] is not True or fetched > observed):
        raise ValueError("Invalid target or archive chronology")
    deadline = instant(targets[0]["deadline_time"])
    if sum(row["is_next"] is True for row in tags) != 1:
        raise ValueError("Archive must identify exactly one next gameweek")
    future_deadlines = [instant(row["deadline_time"]) for row in tags if instant(row["deadline_time"]) > observed]
    if future_deadlines and deadline != min(future_deadlines):
        raise ValueError("Next gameweek skips an earlier open deadline")
    if observed >= deadline:
        raise ValueError("No pre-deadline archive evidence")
    season = archive["period"]["season"].replace("–", "-")
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}", season) or int(season[5:]) != (int(season[:4])+1) % 100:
        raise ValueError("Invalid archive season")
    if not observed.year in (int(season[:4]), int(season[:4]) + 1):
        raise ValueError("Archive timestamp outside season")
    teams = [row["id"] for row in archive["bootstrap"]["teams"]]
    timings = {"source_as_of_utc": None, "fetched_at_utc": fetched.isoformat(),
               "available_at_utc": observed.isoformat()}
    history, fixtures, seen = [], [], set()
    for row in archive["fixtures"]:
        fid = row["id"]
        if type(fid) is not int or fid <= 0 or fid in seen:
            raise ValueError("Invalid or duplicate archived fixture identity")
        seen.add(fid)
        event = row["event"]
        home, away = row["team_h"], row["team_a"]
        if any(type(team) is not int or team not in teams for team in (home, away)) or home == away:
            raise ValueError("Invalid archived fixture teams")
        kickoff = row["kickoff_time"]
        if event == target:
            if (row["finished"] is not False or row["team_h_score"] is not None
                    or row["team_a_score"] is not None or (kickoff and instant(kickoff) < deadline)
                    or (not kickoff and not allow_pending)):
                raise ValueError("Target fixture has result, missing kickoff or mismatched deadline")
            if not kickoff:
                continue
            fixtures.append(dict(id=fid, event=target, kickoff=kickoff, deadline=deadline.isoformat(),
                                 home=home, away=away, **timings))
        elif type(event) is int and 1 <= event < target and row["finished"] is True:
            values = [row["team_h_score"], row["team_a_score"]]
            if not kickoff or instant(kickoff) >= fetched or any(type(v) is not int or v < 0 for v in values):
                raise ValueError("Invalid completed historical fixture")
            red = [stat for stat in row["stats"] if stat["identifier"] == "red_cards"]
            if len(red) != 1:
                raise ValueError("Missing or ambiguous historical red-card evidence")
            history.append(dict(id=fid, season=season, home=home, away=away, kickoff=kickoff,
                                home_goals=values[0], away_goals=values[1],
                                home_xg=None, away_xg=None,
                                red_card=bool(red[0]["h"] or red[0]["a"]), **timings))
    if (not fixtures and not allow_pending) or not history:
        raise ValueError("Archive does not contain target fixtures and completed history")
    return {"evidence_class": "point_in_time", "observed_at": observed.isoformat(),
            "effective_at": fetched.isoformat(), "archive_sha256": expected_sha256,
            "payload": {"season": season, "target_gameweek": target, "target_deadline": deadline.isoformat(),
                        "fdr_team_ids": teams, "fdr_target_gameweek": target,
                        "fdr_history": history, "fdr_fixtures": fixtures}}


def run_archived_fdr(root, snapshot, *, expected_sha256):
    evidence = fdr_archive_evidence(snapshot, expected_sha256=expected_sha256)
    candidate = FdrResearchCandidate(root)
    source = Path(root) / "legacy_benchmarks/v1/youtube/fpl_fdr"
    for module in (candidate.strength, candidate.prob, candidate.temporal):
        if Path(module.__file__).resolve() != (source / (module.__name__.rsplit(".", 1)[-1] + ".py")).resolve():
            raise ValueError("FDR math was loaded from an unexpected archive")
    rows = candidate.predict(evidence)
    return {"purpose": "shadow_inference_not_a_backtest",
            "archive_sha256": expected_sha256,
            "history_rows": len(evidence["payload"]["fdr_history"]),
            "predictions": rows}
