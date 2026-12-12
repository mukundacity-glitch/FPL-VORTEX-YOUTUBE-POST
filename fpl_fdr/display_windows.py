"""Presentation windows only; canonical FDR rows and rest enrichment stay intact."""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from .schedule import instant

STEMS = ("01-full-season", "02-rotation-fdr", "03-all-competitions")
ET = ZoneInfo("America/New_York")
NON_MATCH = {"BREAK", "INTERNATIONAL"}


def cutoff_for(payload):
    stamp = instant(payload.get("generated_at_utc") or payload["as_of_utc"])
    return datetime.combine(stamp.astimezone(ET).date() + timedelta(days=1),
                            datetime.min.time(), tzinfo=ET)


def rolling_view(payload, count=8):
    """Eight consecutive official GWs from tomorrow; retain DGWs and blank GWs."""
    cutoff = cutoff_for(payload)
    events = {e["id"]: e for e in payload.get("events", [])}
    future = []
    for row in payload["rows"]:
        if row.get("finished") or row.get("started") or events.get(row["gameweek"], {}).get("finished"):
            continue
        date = row.get("kickoff") or events.get(row["gameweek"], {}).get("deadline_time")
        if date and instant(date) >= cutoff:
            future.append(row)
    first = min((r["gameweek"] for r in future), default=None)
    weeks = [w for w in sorted(payload["gameweeks"]) if first is not None and first <= w < first + count]
    return {**payload, "rows": [r for r in future if r["gameweek"] in weeks],
            "display_from": cutoff.isoformat()}, weeks


def competition_view(payload, count=6):
    """First six dated, known club matches per PL team across competitions.
    International breaks are context, never counted as club matches. Undated
    PL fixtures are flagged separately, not assigned an invented kickoff/order.
    """
    cutoff = cutoff_for(payload)
    events = {e["id"]: e for e in payload.get("events", [])}
    teams = {t["id"]: t["short_name"] for t in payload["teams"]}
    by_code = {code: tid for tid, code in teams.items()}
    queue = defaultdict(list)
    pending = []
    for r in payload["rows"]:
        if r.get("finished") or r.get("started") or events.get(r["gameweek"], {}).get("finished"):
            continue
        if r.get("kickoff"):
            at = instant(r["kickoff"])
            if at >= cutoff:
                queue[r["team_id"]].append((at, "PL", str(r["fixture_id"]), r))
        else:
            deadline = events.get(r["gameweek"], {}).get("deadline_time")
            if deadline and instant(deadline) >= cutoff:
                pending.append(r)
    schedule = payload.get("supplemental_schedule", {})
    for e in schedule.get("events", []):
        at = instant(e["start_utc"])
        if at < cutoff or e["type"] in NON_MATCH:
            continue
        for code in set(e["team_codes"]):
            if code in by_code:
                queue[by_code[code]].append((at, e["type"], str(e["id"]), e))
    rows, cups, horizons = [], {}, {}
    for tid, matches in queue.items():
        unique = {}
        for item in sorted(matches, key=lambda x: x[:3]):
            unique.setdefault((item[1], item[2]), item)
        selected = list(unique.values())[:count]
        if selected:
            horizons[tid] = selected[-1][0]
        for _, kind, eid, item in selected:
            if kind == "PL":
                rows.append(item)
            else:
                cups.setdefault((kind, eid), {**item, "team_codes": []})["team_codes"].append(teams[tid])
    # Context windows only within each club's selected horizon.
    for e in schedule.get("events", []):
        if e["type"] not in NON_MATCH:
            continue
        at = instant(e["start_utc"])
        codes = [c for c in e["team_codes"] if c in by_code and cutoff <= at <= horizons.get(by_code[c], cutoff)]
        if codes:
            cups[(e["type"], str(e["id"]))] = {**e, "team_codes": codes}
    # Keep unresolved dates only inside the upcoming six-GW context; they are
    # explicitly separate from the six dated matches.
    _, pending_weeks = rolling_view(payload, count)
    rows += [r for r in pending if r["gameweek"] in pending_weeks]
    weeks = sorted({r["gameweek"] for r in rows})
    if not weeks and cups:
        weeks = pending_weeks or [min(payload["gameweeks"])]
    return {**payload, "rows": rows,
            "supplemental_schedule": {**schedule, "events": list(cups.values())},
            "display_from": cutoff.isoformat(), "display_next_matches": count}, weeks


def rotation_view(payload):
    """Next official deadline (not the currently underway GW), with all its fixtures."""
    observed = instant(payload.get("prediction_as_of_utc") or payload.get("generated_at_utc") or payload["as_of_utc"])
    events = [e for e in payload.get("events", []) if not e.get("finished")]
    future = [e["id"] for e in events if e.get("deadline_time") and instant(e["deadline_time"]) > observed]
    # Synthetic/offline legacy inputs without deadlines may use the first pending GW.
    if not future and events and all(not e.get("deadline_time") for e in events):
        future = [e["id"] for e in events]
    gw = min(future, default=None)
    rows = [r for r in payload["rows"] if r["gameweek"] == gw and not r.get("finished") and not r.get("started")]
    return {**payload, "rows": rows, "rotation_view": True, "preview_gw": gw}, [gw] if gw is not None else []
