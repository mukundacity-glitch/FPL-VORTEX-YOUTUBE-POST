"""Capture a minimal, read-only official FPL team snapshot for the shadow engine."""

from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
import gzip
from hashlib import sha256
import json
import re
from time import sleep
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from .point_in_time import instant

BASE = "https://fantasy.premierleague.com/api/"
ROUTES = ("bootstrap-static/", "fixtures/")
FIXTURE_FIELDS = ("id", "event", "team_h", "team_a", "team_h_score", "team_a_score",
                  "kickoff_time", "finished", "started")


def _json_bytes(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode()


def fetch(route, *, timeout=15, max_source_age=1800):
    """Return actual fresh source bytes; retry only temporary failures of official GETs."""
    if route not in ROUTES and not re.fullmatch(r"(?:event/(?:[1-9]|[12][0-9]|3[0-8])/live|element-summary/[1-9][0-9]{0,5})/",route):
        raise ValueError("Unsupported official FPL source")
    request = Request(BASE + route, headers={"User-Agent": "FPL Vortex shadow research"})
    for attempt in range(3):
        try:
            with urlopen(request, timeout=timeout) as response:
                if response.geturl() != BASE + route:
                    raise ValueError("Unexpected official FPL redirect")
                raw = response.read(8_000_001)
                observed = datetime.now(timezone.utc)
                origin = instant(parsedate_to_datetime(response.headers["Date"]).isoformat())
                age = int(response.headers.get("Age", "0"))
            break
        except (URLError, TimeoutError, ConnectionResetError) as error:
            if isinstance(error, HTTPError):
                transient = error.code in (500, 502, 503, 504) and not (error.headers and error.headers.get("Retry-After"))
            elif isinstance(error, URLError):
                transient = isinstance(error.reason, (TimeoutError, ConnectionResetError))
            else:
                transient = True
            if not transient or attempt == 2:
                raise
            sleep(1 << attempt)
    if (not raw or len(raw) > 8_000_000 or not 0 <= age <= max_source_age
            or not -60 <= (observed-origin).total_seconds() <= max_source_age):
        raise ValueError("Bad or stale official FPL source")
    source = min(origin, observed - timedelta(seconds=age))
    return raw, observed, source


MAX_SOURCE_AGE = timedelta(minutes=30)
MAX_PAIR_SKEW = timedelta(minutes=4)


def checked_response(load, route, *, now=None, max_age=MAX_SOURCE_AGE):
    """Check each response before it can enter either model, even via an injected loader."""
    raw, observed, effective = load(route)
    now = now or datetime.now(timezone.utc)
    if (not isinstance(raw, bytes) or not 0 < len(raw) <= 8_000_000
            or not all(isinstance(x, datetime) and x.utcoffset() is not None
                       for x in (effective, observed, now))
            or not effective <= observed <= now
            or now - effective > max_age):
        raise ValueError(f"Invalid or stale official FPL feed clock or bytes: {route}")
    return raw, observed, effective


def coherent_pair(load):
    boot = checked_response(load, ROUTES[0])
    fixtures = checked_response(load, ROUTES[1])
    now = datetime.now(timezone.utc)
    if (abs(boot[1] - fixtures[1]) > MAX_PAIR_SKEW
            or abs(boot[2] - fixtures[2]) > MAX_PAIR_SKEW
            or now - min(boot[2], fixtures[2]) > MAX_SOURCE_AGE):
        raise ValueError("Official FPL observations are stale or too far apart")
    return boot, fixtures


def _ids(rows, key, label):
    values = [row[key] for row in rows]
    if any(type(i) is not int or i <= 0 for i in values) or len(set(values)) != len(values):
        raise ValueError(f"Duplicate or invalid official {label} identifiers")
    return set(values)


def official_target(events, *, observed):
    if _ids(events, "id", "gameweek") != set(range(1, 39)):
        raise ValueError("Incomplete official season schedule")
    rounds = {e["id"]: e for e in events}
    deadlines = [instant(rounds[i]["deadline_time"]) for i in range(1, 39)]
    if deadlines != sorted(set(deadlines)):
        raise ValueError("Official gameweek deadlines are not strictly chronological")
    targets = [e["id"] for e in events if e["is_next"] is True]
    if len(targets) > 1:
        raise ValueError("Official FPL has multiple next gameweeks")
    first_future = next((i for i, d in enumerate(deadlines, 1) if d > observed), None)
    target = targets[0] if targets else None
    if target != first_future:
        raise ValueError("Official next gameweek does not match the earliest future deadline")
    return rounds, target


def coherent_schedule(bootstrap, fixtures, *, observed):
    """Validate identities, fixture coverage and deadline without inventing fixtures for blanks."""
    rounds, target = official_target(bootstrap["events"], observed=observed)
    teams = _ids(bootstrap["teams"], "id", "team")
    if teams != set(range(1, 21)):
        raise ValueError("Incomplete official team roster")
    _ids(fixtures, "id", "fixture")
    pairs = set()
    for row in fixtures:
        home, away, event = row["team_h"], row["team_a"], row["event"]
        if (type(home) is not int or type(away) is not int or home not in teams
                or away not in teams or home == away or (home, away) in pairs
                or (event is not None and (type(event) is not int or event not in rounds))):
            raise ValueError("Invalid or duplicate official fixture pairing or gameweek")
        pairs.add((home, away))
    if len(pairs) != len(teams) * (len(teams) - 1):
        raise ValueError("Incomplete official league fixture coverage")
    return rounds, target


def capture(*, load=fetch):
    first, second = coherent_pair(load)
    b, time1, stamp1 = first
    f, time2, stamp2 = second
    boot, fixtures = json.loads(b), json.loads(f)
    digest1, digest2 = sha256(b).hexdigest(), sha256(f).hexdigest()
    end = max(time1, time2)
    source_time = min(stamp1, stamp2)
    rounds, next_gw = coherent_schedule(boot, fixtures, observed=end)
    events = [dict(id=e["id"], deadline_time=e["deadline_time"], is_next=e["is_next"],
                   finished=e["finished"], data_checked=e["data_checked"]) for e in boot["events"]]
    teams = [dict(id=t["id"], code=t["code"], name=t["name"], short_name=t["short_name"]) for t in boot["teams"]]
    from .gameweek_clock import classify
    status = classify(rounds,next_gw,fixtures,observed=end)
    through = status["last_consecutive_complete"] or 0
    first_season_year = instant(rounds[1]["deadline_time"]).year
    actual = []
    for fixture in fixtures:
        safe = {key: fixture[key] for key in FIXTURE_FIELDS}
        safe["stats"] = [dict(identifier="red_cards", h=stat["h"], a=stat["a"])
                         for stat in fixture["stats"] if stat["identifier"] == "red_cards"]
        actual.append(safe)
    capture = dict(schema_version=1, source_kind="official_team_feed",
                   generated_at=end.isoformat(), source_snapshot_at=source_time.isoformat(),
                   through_gameweek=through, next_gameweek=next_gw,
                   gameweek_status={"last_confirmed_complete":status["last_confirmed_complete"],
                         "unfinished_after_deadline":status["unfinished_after_deadline"],
                         "forecast_windows":status["forecast_windows"]},
                   period={"season": f"{first_season_year}-{(first_season_year+1)%100:02}"},
                   bootstrap={"events": events, "teams": teams}, fixtures=actual,
                   sources={
                       "bootstrap": {"url": BASE + ROUTES[0], "sha256": digest1, "as_of": stamp1.isoformat()},
                       "fixtures": {"url": BASE + ROUTES[1], "sha256": digest2, "as_of": stamp2.isoformat()},
                   })
    return gzip.compress(_json_bytes(capture), mtime=0), capture
