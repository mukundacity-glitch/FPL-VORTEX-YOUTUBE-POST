"""Official FPL's next-update price-change watch, not confirmed price changes."""
from datetime import datetime, time, timedelta, timezone
from math import isfinite
from zoneinfo import ZoneInfo

SOURCE = "https://fantasy.premierleague.com/api/bootstrap-static/"
SCHEDULE_SOURCE = "https://www.premierleague.com/en/news/4680462"
LONDON = ZoneInfo("Europe/London")
MAX_PLAYERS = 2000
MAX_DEADLINES = 32
MAX_PROJECTIONS = 32
TOP_COUNT = 5


def _instant(value):
    if not isinstance(value, str) or len(value) > 48:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if parsed.utcoffset() is not None:
            return parsed.astimezone(timezone.utc)
    except (ValueError, OverflowError):
        pass
    return None


def _number(value):
    if type(value) not in (str, int, float) or (type(value) is str and len(value) > 32):
        return None
    try:
        result = float(value)
        return result if isfinite(result) else None
    except (ValueError, OverflowError):
        return None


def _object(value):
    return value if isinstance(value, dict) else {}


def _series(value, limit):
    return value if isinstance(value, list) and len(value) <= limit else []


def _text(value):
    return value.strip() if isinstance(value, str) and len(value) <= 96 else ""


def _clock(bootstrap, now):
    config = _object(bootstrap.get("game_config"))
    snapshot = _instant(_object(config.get("status")).get("price_change_last_updated"))
    raw = _series(_object(config.get("settings")).get("price_change_deadlines"), MAX_DEADLINES)
    times = [_instant(item) for item in raw]
    deadline = (
        times[0] if times and all(item is not None for item in times)
        and times == sorted(set(times))
        and timedelta(0) < times[0] - now <= timedelta(hours=26) else None
    )
    fresh = snapshot is not None and -timedelta(minutes=2) <= now - snapshot <= timedelta(minutes=45)
    return deadline, snapshot, fresh


def _row(player, clubs, deadline):
    pid = player.get("id")
    price = player.get("now_cost")
    team = player.get("team")
    name = _text(player.get("web_name"))
    if (type(pid) is not int or pid <= 0 or type(price) is not int or price <= 0
            or type(player.get("element_type")) is not int or player["element_type"] not in (1, 2, 3, 4)
            or type(team) is not int or not name or player.get("can_transact") is not True
            or player.get("price_change_calibrating") is not False):
        return None
    locked = player.get("price_change_locked_until")
    if locked is not None:
        unlocked_at = _instant(locked)
        if unlocked_at is None or unlocked_at > deadline:
            return None
    projections = _series(player.get("price_change_projections"), MAX_PROJECTIONS)
    d0 = [p for p in projections if isinstance(p, dict) and type(p.get("offset")) is int and p["offset"] == 0]
    if len(d0) != 1:
        return None
    progress = _number(player.get("price_change_percent"))
    expected = _number(d0[0].get("projected_percent"))
    likelihood = d0[0].get("likelihood")
    if progress is None or expected is None or type(likelihood) is not int or not -5 <= likelihood <= 5:
        return None
    return {
        "id": pid, "name": name, "team": clubs.get(team), "price": price / 10,
        "progress": progress, "expected_progress": expected, "likelihood": likelihood,
        "delta": None, "trend": None,
    }


def load_price_watch(bootstrap, *, now, fetch_json=None):
    """Return up to five calibrated candidates per direction at feed offset 0.

    Day 1 supplies its already-fetched official bootstrap so this path performs no I/O.
    An optional caller-owned bounded loader may retry once when no verified board is
    available; it receives the fixed official URL and must return already-decoded JSON.
    Progress percentages are signed threshold progress, not probabilities. Likelihood
    is an official ordinal band, never a percent. No money change/ownership series are
    present in the verified predictor, so those fields deliberately remain null.
    """
    if not isinstance(now, datetime) or now.utcoffset() is None:
        raise ValueError("Price watch requires a timezone-aware run clock")
    now = now.astimezone(timezone.utc)
    watch = _snapshot(_object(bootstrap), now)
    if fetch_json is not None and not watch["available"]:
        try:
            fresh_board = _snapshot(_object(fetch_json(SOURCE)), now)
        except (OSError, ValueError, TypeError):
            return watch
        if fresh_board["available"] or (watch["timing_source"] == "official_schedule"
                                         and fresh_board["timing_source"] == "official_api"):
            return fresh_board
    return watch


def _snapshot(bootstrap, now):
    deadline, source_updated_at, fresh = _clock(bootstrap, now)
    local = now.astimezone(LONDON)
    scheduled = datetime.combine(local.date() + timedelta(days=1), time.min, tzinfo=LONDON)
    target = deadline or scheduled
    output = {
        "available": False, "reason": "clock_unavailable", "source": SOURCE,
        "snapshot_at": source_updated_at.isoformat() if source_updated_at else None,
        "next_update_at": target.isoformat(),
        "seconds_until_update": int((target - now).total_seconds()),
        "timing_source": "official_api" if deadline else "official_schedule",
        "schedule_source": SCHEDULE_SOURCE, "status": "Official price predictions unavailable",
        "risers": [], "fallers": [],
    }
    if deadline is None:
        return output
    if not fresh:
        output["reason"] = "snapshot_stale_or_missing"
        return output

    teams = {t["id"]: _text(t.get("short_name")) or _text(t.get("name"))
             for t in _series(bootstrap.get("teams"), 128)
             if isinstance(t, dict) and type(t.get("id")) is int}
    elements = _series(bootstrap.get("elements"), MAX_PLAYERS)
    if not elements:
        output["reason"] = "players_unavailable"
        return output
    seen = set()
    rows = []
    for player in elements:
        if not isinstance(player, dict):
            continue
        pid = player.get("id")
        if type(pid) is int:
            if pid in seen:
                output["reason"] = "duplicate_player"
                return output
            seen.add(pid)
        row = _row(player, teams, deadline)
        if row is not None:
            rows.append(row)
    if not rows:
        output["reason"] = "predictions_unavailable"
        return output

    rising = sorted((r for r in rows if r["expected_progress"] > 0),
                    key=lambda r: (-r["expected_progress"], -r["progress"], r["id"]))
    falling = sorted((r for r in rows if r["expected_progress"] < 0),
                     key=lambda r: (r["expected_progress"], r["progress"], r["id"]))
    output.update(available=True, reason=None,
                  status="Official FPL price projections" if rising or falling else "No directional projections",
                  risers=rising[:TOP_COUNT], fallers=falling[:TOP_COUNT])
    return output
