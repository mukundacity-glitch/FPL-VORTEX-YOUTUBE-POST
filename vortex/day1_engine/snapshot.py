"""Independent FPL snapshot contract. No video, publication or model approximations."""
from __future__ import annotations

import hashlib
import json
import os
import tempfile
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable

SCHEMA_VERSION = 1
API = "https://fantasy.premierleague.com/api"


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
                      allow_nan=False).encode("utf-8")


def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def instant(value):
    if not isinstance(value, str):
        raise ValueError("Expected an offset-aware ISO timestamp")
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        raise ValueError("Timestamp must include timezone")
    return dt.astimezone(timezone.utc)


def rows(value, label, *, allow_empty=False):
    if (not isinstance(value, list) or (not value and not allow_empty)
            or any(not isinstance(row, dict) for row in value)):
        raise ValueError(f"{label}: expected records")
    return value


def index(value, label, *, allow_empty=False):
    result = {}
    for row in rows(value, label, allow_empty=allow_empty):
        key = row.get("id")
        if type(key) is not int or key <= 0 or key in result:
            raise ValueError(f"{label}: invalid or duplicate identifier")
        result[key] = row
    return result


def validate_official(bootstrap, fixtures, live):
    if not isinstance(bootstrap, dict) or not isinstance(live, dict):
        raise ValueError("Invalid official payload")
    events = index(bootstrap.get("events"), "events")
    teams = index(bootstrap.get("teams"), "teams")
    players = index(bootstrap.get("elements"), "players")
    positions = index(bootstrap.get("element_types"), "positions")
    matches = index(fixtures, "fixtures", allow_empty=True)
    for player in players.values():
        if (type(player.get("team")) is not int or player["team"] not in teams
                or type(player.get("element_type")) is not int
                or player["element_type"] not in positions):
            raise ValueError("Unknown player team or position")
    for f in matches.values():
        home, away, gw = f.get("team_h"), f.get("team_a"), f.get("event")
        if (type(home) is not int or type(away) is not int or home == away
                or home not in teams or away not in teams):
            raise ValueError("Invalid fixture teams")
        if gw is not None and (type(gw) is not int or gw not in events):
            raise ValueError("Unknown fixture gameweek")
        if f.get("kickoff_time") is not None:
            instant(f["kickoff_time"])
        if f.get("finished") is True:
            for field in ("team_h_score", "team_a_score"):
                if type(f.get(field)) is not int or f[field] < 0:
                    raise ValueError("Finished fixture has missing/invalid score")
    for key, payload in live.items():
        if not isinstance(key, str) or not key.isdecimal() or str(int(key)) != key or int(key) not in events:
            raise ValueError("Unknown live gameweek")
        if not isinstance(payload, dict):
            raise ValueError("Invalid live payload")
        elements = index(payload.get("elements"), "live players")
        if not set(elements).issubset(players):
            raise ValueError("Unknown live player")
        for row in elements.values():
            if not isinstance(row.get("stats"), dict):
                raise ValueError("Missing live statistics")
    deadlines = {key: instant(event.get("deadline_time")) for key, event in events.items()}
    # Same deadline-year convention used by the authoritative fpl_fdr.pipeline.season_of.
    year = min(dt.year for dt in deadlines.values())
    if any(dt.year not in (year, year + 1) for dt in deadlines.values()):
        raise ValueError("Events span incompatible seasons")
    return f"{year}-{str(year + 1)[-2:]}"


@dataclass(frozen=True)
class Snapshot:
    """Immutable canonical bytes; callers receive detached decoded dictionaries."""
    _payload: bytes

    @property
    def data(self):
        return json.loads(self._payload)

    @property
    def snapshot_id(self):
        return self.data["snapshot_id"]

    def entity_key(self, kind, identifier):
        if kind not in ("player", "team", "fixture", "gameweek") or type(identifier) is not int or identifier <= 0:
            raise ValueError("Invalid entity identity")
        data = self.data
        records = {
            "player": data["bootstrap"]["elements"],
            "team": data["bootstrap"]["teams"],
            "fixture": data["fixtures"],
            "gameweek": data["bootstrap"]["events"],
        }[kind]
        if not any(row["id"] == identifier for row in records):
            raise ValueError("Unknown entity identity")
        return (data["season"], kind, identifier)

    def require_fresh(self, now=None, *, max_age=timedelta(minutes=30)):
        now = now or datetime.now(timezone.utc)
        if now.tzinfo is None or max_age <= timedelta(0):
            raise ValueError("Invalid freshness policy")
        for receipt in self.data["sources"].values():
            if not timedelta(0) <= now - instant(receipt["retrieved_at"]) <= max_age:
                raise ValueError("Stale or future-dated official snapshot")
        return self


def create_snapshot(bootstrap, fixtures, live, *, observed_at, source_times):
    season = validate_official(bootstrap, fixtures, live)
    sources = {"/bootstrap-static/": bootstrap, "/fixtures/": fixtures}
    sources.update({f"/event/{gw}/live/": value for gw, value in live.items()})
    if set(sources) != set(source_times):
        raise ValueError("Endpoint timestamps do not match snapshot contents")
    observed = instant(observed_at)
    receipts = {}
    for path, value in sources.items():
        at = instant(source_times[path])
        if at > observed:
            raise ValueError("Source timestamp after snapshot")
        receipts[path] = {"url": API + path, "retrieved_at": at.isoformat(), "sha256": digest(value)}
    data = {"schema_version": SCHEMA_VERSION, "season": season, "observed_at": observed.isoformat(),
            "bootstrap": bootstrap, "fixtures": fixtures, "live": live, "sources": receipts}
    data["snapshot_id"] = digest(data)
    return Snapshot(canonical(data))


def load_snapshot(path):
    data = json.loads(Path(path).read_bytes())
    if data.get("schema_version") != SCHEMA_VERSION:
        raise ValueError("Unsupported snapshot schema")
    original = create_snapshot(data["bootstrap"], data["fixtures"], data["live"],
                               observed_at=data["observed_at"],
                               source_times={k: v["retrieved_at"] for k, v in data["sources"].items()})
    if canonical(data) != original._payload:
        raise ValueError("Snapshot content or provenance mismatch")
    return original


def save_immutable(snapshot, directory):
    """Content-addressed storage; atomic no-overwrite publication, no latest alias."""
    root = Path(directory)
    root.mkdir(parents=True, exist_ok=True)
    target = root / (snapshot.snapshot_id + ".json")
    fd, temporary = tempfile.mkstemp(dir=root, prefix=".snapshot-")
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(snapshot._payload)
            stream.flush()
            os.fsync(stream.fileno())
        try:
            os.link(temporary, target)
        except FileExistsError:
            if target.read_bytes() != snapshot._payload:
                raise ValueError("Existing immutable snapshot differs")
    finally:
        Path(temporary).unlink(missing_ok=True)
    return target


def refresh(fetch: Callable, *, clock=lambda: datetime.now(timezone.utc), gameweeks=()):
    """Fetch official facts once per endpoint. No publication or editorial decisions."""
    times = {}
    def get(path):
        data = fetch(path)
        times[path] = clock().isoformat()
        return data
    bootstrap = get("/bootstrap-static/")
    fixtures = get("/fixtures/")
    # Validate bootstrap/fixtures before using IDs to form endpoint paths.
    validate_official(bootstrap, fixtures, {})
    available = {e["id"] for e in bootstrap["events"]}
    selected = set(gameweeks)
    if not selected.issubset(available) or any(type(gw) is not int for gw in selected):
        raise ValueError("Unknown requested live gameweek")
    live = {str(gw): get(f"/event/{gw}/live/") for gw in sorted(selected)}
    return create_snapshot(bootstrap, fixtures, live, observed_at=clock().isoformat(), source_times=times)
