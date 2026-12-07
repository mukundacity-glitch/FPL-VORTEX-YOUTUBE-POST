"""Read verified MY-FPL-DATA archives locally without exposing private contents."""
from __future__ import annotations

import gzip
import hashlib
import json
from pathlib import Path

from .snapshot import instant, index, rows


def load_history(archive_path, status_path):
    """Historical replay only: freshness is not waived for production forecasts.

    The private source must be supplied through an authorized local checkout or
    private storage. Never commit the archive or its manager/forecast data.
    """
    raw = Path(archive_path).read_bytes()
    status = json.loads(Path(status_path).read_bytes())
    if status.get("schema_version") != 1 or status.get("complete") is not True:
        raise ValueError("Incomplete/unsupported history receipt")
    if hashlib.sha256(raw).hexdigest() != status.get("sha256"):
        raise ValueError("History checksum mismatch")
    archive = json.loads(gzip.decompress(raw))
    if archive.get("schema_version") != 1:
        raise ValueError("Unsupported history schema")
    generated = instant(archive["generated_at"])
    if (generated != instant(status["generated_at"])
            or instant(archive["source_snapshot_at"]) > generated
            or archive["source_commit"] != status["source_commit"]):
        raise ValueError("History provenance mismatch")
    through = archive["through_gameweek"]
    if type(through) is not int or through < 1 or archive["next_gameweek"] != through + 1:
        raise ValueError("History gameweek mismatch")
    if through != status["through_gameweek"] or archive["next_gameweek"] != status["next_gameweek"]:
        raise ValueError("History receipt gameweek mismatch")
    fixtures = index(archive["fixtures"], "archive fixtures")
    events = index(archive["bootstrap"]["events"], "archive events")
    if through not in events or through + 1 not in events:
        raise ValueError("Missing archive gameweek")
    relevant = {fid: f for fid, f in fixtures.items()
                if type(f.get("event")) is int and 1 <= f["event"] <= through}
    timelines = {}
    for row in rows(archive["timelines"], "archive timelines"):
        fid = row.get("fixture_id")
        if type(fid) is not int or fid in timelines:
            raise ValueError("Duplicate or invalid timeline")
        timelines[fid] = row
    if set(timelines) != set(relevant) or len(relevant) != status["verified_fixtures"] or len(relevant) != status["expected_fixtures"]:
        raise ValueError("Missing historical timelines")
    if set(archive["live"]) != {str(gw) for gw in range(1, through + 1)}:
        raise ValueError("Missing historical gameweek statistics")
    for fid, fixture in relevant.items():
        timeline = timelines[fid]
        if not (fixture.get("finished") or fixture.get("finished_provisional")):
            raise ValueError("Unfinished historical fixture")
        score = [fixture["team_h_score"], fixture["team_a_score"]]
        if (score != timeline["score"] or
                (fixture["team_h"], fixture["team_a"], fixture["kickoff_time"]) !=
                (timeline["home"], timeline["away"], timeline["kickoff"])):
            raise ValueError("History fixture identity/score mismatch")
        if any(type(n) is not int or n < 0 for n in score) or not timeline.get("provenance"):
            raise ValueError("Invalid historical score/provenance")
        actual, previous = [0, 0], 0
        for goal in timeline["goals"]:
            minute, side = goal["minute"], goal["side"]
            if type(minute) not in (int, float) or not previous <= minute <= 90 or side not in ("h", "a"):
                raise ValueError("Invalid historical goal chronology")
            actual[0 if side == "h" else 1] += 1
            previous = minute
        if actual != score:
            raise ValueError("Historical goals do not reconcile")
    teams = index(archive["bootstrap"]["teams"], "archive teams")
    if len(archive["game_state"]) != len(teams):
        raise ValueError("Missing historical team report")
    for row in archive["game_state"]:
        if abs(sum(row[key] for key in ("winning", "drawing", "losing")) - 100) > 1e-6:
            raise ValueError("Invalid historical team time shares")
    return archive
