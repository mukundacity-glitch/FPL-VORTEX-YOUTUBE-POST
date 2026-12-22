"""Day 2's read-only, pinned MY-FPL-DATA archive boundary."""
from __future__ import annotations

import argparse
import gzip
import hashlib
import io
import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
import time


HUB = "mukundacity-glitch/MY-FPL-DATA"
REPO = f"https://raw.githubusercontent.com/{HUB}/"
SETTINGS = Path(__file__).with_name("freshness.json")
MAX_UNCOMPRESSED = 64 * 1024 * 1024
SHA = re.compile(r"[a-f0-9]{40}\Z")


class DataError(RuntimeError):
    pass


def get(url, session=None, tries=5, sleep=time.sleep):
    """Retry only bounded transient failures."""
    import requests
    session = requests if session is None else session
    for attempt in range(tries):
        try:
            r = session.get(url, timeout=30, headers={"User-Agent": "FPL-Vortex-Day2"})
            if r.status_code != 429 and r.status_code < 500:
                r.raise_for_status()
                return r.content
            problem = f"HTTP {r.status_code}"
        except (requests.ConnectionError, requests.Timeout) as e:
            problem = type(e).__name__
        except requests.HTTPError as e:
            raise DataError(f"{url}: {e}") from e
        if attempt < tries - 1:
            sleep(2 ** attempt)
    raise DataError(f"{url}: {problem} after {tries} tries")


def _timestamp(value):
    result = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if result.utcoffset() is None:
        raise DataError("Hub timestamp has no timezone")
    return result


def _unique(rows, key, label):
    values = [row[key] for row in rows]
    if not values or len(set(values)) != len(values):
        raise DataError(f"{label}: missing or duplicate IDs")
    return set(values)


def require_results_included(calculated, fixtures):
    """A forecast of any age is current if it was calculated after every finished match."""
    settle = timedelta(minutes=json.loads(SETTINGS.read_text())["match_settle_minutes"])
    ends = [_timestamp(f["kickoff_time"]) + settle for f in fixtures
            if (f.get("finished") or f.get("finished_provisional")) and f.get("kickoff_time")]
    if ends and calculated < max(ends):
        raise ValueError(
            f"MY-FPL-DATA forecast was calculated {calculated.isoformat()}, before the latest finished match. "
            "Refresh the MY-FPL-DATA forecast, then start a new Day 2 run.")


def validate_archive(status, compressed, *, revision, now=None):
    """Return verified observed data. Never admit the embedded forecast."""
    if not SHA.fullmatch(revision):
        raise DataError("A full immutable hub revision is required")
    now = now or datetime.now(timezone.utc)
    try:
        if hashlib.sha256(compressed).hexdigest() != status["sha256"]:
            raise DataError("Hub archive checksum mismatch")
        if status["schema_version"] != 1 or status["complete"] is not True:
            raise DataError("Hub archive schema unsupported or archive incomplete")
        if _timestamp(status["generated_at"]) > now:
            raise DataError("Hub archive is future-dated")
        with gzip.GzipFile(fileobj=io.BytesIO(compressed)) as stream:
            payload = stream.read(MAX_UNCOMPRESSED + 1)
        if len(payload) > MAX_UNCOMPRESSED:
            raise DataError("Hub archive exceeds decompression limit")
        doc = json.loads(payload)
        if (doc["schema_version"] != 1 or doc["source_repository"] != "olbauday/FPL-Core-Insights"
                or doc["generated_at"] != status["generated_at"]
                or doc["source_commit"] != status["source_commit"]
                or not SHA.fullmatch(doc["source_commit"])):
            raise DataError("Hub status and payload provenance do not match")
        if _timestamp(doc["source_snapshot_at"]) > now:
            raise DataError("Hub source snapshot is future-dated")
        through, target = doc["through_gameweek"], doc["next_gameweek"]
        period = doc["period"]
        if (not 1 <= through < 38 or target != through + 1
                or (through, target) != (status["through_gameweek"], status["next_gameweek"])
                or period["gameweek"] != through):
            raise DataError("Inconsistent Gameweek horizon")
        match = re.fullmatch(r"(\d{4})[-–](\d{2})", period["season"])
        if not match or (int(match[1]) + 1) % 100 != int(match[2]):
            raise DataError("Invalid season")
        bootstrap = doc["bootstrap"]
        fixture_ids = _unique(doc["fixtures"], "id", "fixtures")
        team_ids = _unique(bootstrap["teams"], "id", "teams")
        if len(team_ids) != 20:
            raise DataError("Expected 20 teams")
        _unique(bootstrap["elements"], "id", "players")
        if any(p["team"] not in team_ids for p in bootstrap["elements"]):
            raise DataError("Player references unknown team")
        if any({f["team_h"], f["team_a"]} - team_ids for f in doc["fixtures"]):
            raise DataError("Fixture references unknown team")
        events = bootstrap["events"]
        _unique(events, "id", "events")
        deadlines = sorted((_timestamp(e["deadline_time"]), e["id"]) for e in events)
        if min(d for d, _ in deadlines).year != int(match[1]):
            raise DataError("Season does not match schedule")
        next_event = next(((d, g) for d, g in deadlines if d > now), None)
        if next_event is None or next_event[1] != target:
            raise DataError("Archive no longer targets the next deadline")
        by_gw = doc["live"]
        if set(by_gw) != {str(g) for g in range(1, through + 1)}:
            raise DataError("Hub history missing Gameweeks")
        for rows in by_gw.values():
            _unique(rows["elements"], "id", "historical players")
        pending = set(period["pending_fixture_ids"])
        if pending != set(status["pending_fixture_ids"]) or not pending <= fixture_ids:
            raise DataError("Hub pending fixture metadata mismatch")
        completed = set()
        for fixture in doc["fixtures"]:
            gw = fixture["event"]
            if not gw or gw > through:
                continue
            if ((fixture["finished"] or fixture["finished_provisional"])
                    and fixture["team_h_score"] is not None and fixture["team_a_score"] is not None):
                completed.add(fixture["id"])
            elif (gw != through or fixture["id"] not in pending or fixture.get("started")
                  or fixture["team_h_score"] is not None or fixture["team_a_score"] is not None
                  or not fixture.get("kickoff_time")
                  or _timestamp(fixture["kickoff_time"]) <= _timestamp(doc["source_snapshot_at"])):
                raise DataError("Unsettled fixture outside the declared pre-kickoff provisional coverage")
        if (completed & pending or _unique(doc["timelines"], "fixture_id", "timelines") != completed
                or status["verified_fixtures"] != len(completed)
                or status["expected_fixtures"] != len(completed)
                or period["fixture_count"] != len(completed)
                or (pending and (period["provisional"] is not True or status["review_complete"]))):
            raise DataError("Hub observed fixture coverage is inconsistent")
        if any(_timestamp(f["kickoff_time"]) <= now for f in doc["fixtures"] if f["id"] in pending):
            raise DataError("A match kicked off after the hub update; its result is missing from MY-FPL-DATA")
        finished = sorted(e["id"] for e in events if e["finished"] and e["id"] <= through)
        if not finished or finished != list(range(1, max(finished) + 1)):
            raise DataError("Completed Gameweeks are not contiguous")
        if ((finished[-1] == through and pending) or
                (finished[-1] != through and (finished[-1] != through - 1 or period["provisional"] is not True))):
            raise DataError("Completed Gameweeks do not agree with fixture settlement")
        return {
            "bootstrap": bootstrap, "fixtures": doc["fixtures"],
            "history": {g: by_gw[str(g)]["elements"] for g in finished},
            "manifest": {
                "hub_revision": revision, "source_commit": doc["source_commit"],
                "upstream_provider": doc["source_repository"],
                "generated_at": status["generated_at"], "sha256": status["sha256"],
                "source_snapshot_at": doc["source_snapshot_at"], "target_deadline": next_event[0].isoformat(),
                "season": period["season"], "next_gameweek": target, "finished_gameweeks": finished,
                "pending_fixture_ids": sorted(pending), "embedded_forecast_admitted": False,
            },
        }
    except (KeyError, ValueError, OverflowError, OSError, TypeError, AttributeError) as e:
        raise DataError(f"Invalid canonical archive: {e}") from e


def load_repo(revision, fetch=get, now=None):
    if not SHA.fullmatch(revision):
        raise DataError("A full immutable hub revision is required")
    base = f"{REPO}{revision}/independent_data/archive/"
    try:
        status = json.loads(fetch(base + "status.json"))
    except (ValueError, TypeError) as e:
        raise DataError("Invalid hub status document") from e
    return validate_archive(status, fetch(base + "latest.json.gz"), revision=revision, now=now)


def run(out, revision, *, fetch=get, now=None, updates=None):
    data = load_repo(revision, fetch, now)
    if updates is not None:
        # Price, transfers and injury news come from the FPL API pulled in this run.
        from .shared import late_flags, merge_live_updates
        merged = merge_live_updates(data["bootstrap"], updates)
        data["manifest"]["late_flags"] = late_flags(data["bootstrap"], merged)
        data["bootstrap"] = merged
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    if (out / "model.json").exists():
        raise DataError("Use a clean output directory; a legacy model.json is present")
    manifest = data.pop("manifest")
    files = {}
    for name, value in data.items():
        raw = json.dumps(value, sort_keys=True).encode()
        (out / f"{name}.json").write_bytes(raw)
        files[name] = hashlib.sha256(raw).hexdigest()
    (out / "data_manifest.json").write_text(json.dumps({**manifest, "files": files}, indent=2))
    return manifest


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--hub-revision", required=True)
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    try:
        print(json.dumps(run(args.out, args.hub_revision), indent=2))
    except DataError as e:
        cli.exit(1, f"Hub validation failed: {e}\n")
