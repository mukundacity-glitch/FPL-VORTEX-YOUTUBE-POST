"""Presentation windows only; canonical FDR rows and rest enrichment stay intact."""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from .schedule import instant

from .fixture_swing import VIEWS as SWING_VIEWS
STEMS = ("01-full-season", "02-rotation-fdr", "03-all-competitions", "04-pl-six-gw", "05-market-intelligence") + tuple(v[0] for v in SWING_VIEWS)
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
    rows, cups, horizons, match_counts = [], {}, {}, {}
    for tid, matches in queue.items():
        unique = {}
        for item in sorted(matches, key=lambda x: x[:3]):
            unique.setdefault((item[1], item[2]), item)
        selected = list(unique.values())[:count]
        match_counts[tid] = len(selected)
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
    for r in sorted(pending, key=lambda row: (row["gameweek"], str(row["fixture_id"]))):
        tid = r["team_id"]
        if r["gameweek"] in pending_weeks and match_counts.get(tid, 0) < count:
            rows.append(r)
            match_counts[tid] = match_counts.get(tid, 0) + 1
    weeks = sorted({r["gameweek"] for r in rows})
    if not weeks and cups:
        weeks = pending_weeks or [min(payload["gameweeks"])]
    return {**payload, "rows": rows,
            "supplemental_schedule": {**schedule, "events": list(cups.values())},
            "display_from": cutoff.isoformat(), "display_next_matches": count}, weeks


def club_fixture_view(payload, count):
    """Select exactly the next count dated PL fixtures per club from tomorrow ET.

    Blank and double gameweeks do not change the match-count limit. Unknown
    kickoffs are not assigned a fictional date or counted as dated fixtures.
    """
    cutoff = cutoff_for(payload)
    events = {e["id"]: e for e in payload.get("events", [])}
    by_team = defaultdict(dict)
    for r in payload["rows"]:
        if (r.get("finished") or r.get("started") or
                events.get(r["gameweek"], {}).get("finished") or not r.get("kickoff")):
            continue
        at = instant(r["kickoff"])
        if at >= cutoff:
            by_team[r["team_id"]][r["fixture_id"]] = r
    rows = []
    for matches in by_team.values():
        rows.extend(sorted(matches.values(), key=lambda r: (
            instant(r["kickoff"]), str(r["fixture_id"])))[:count])
    weeks = sorted({r["gameweek"] for r in rows})
    return {**payload, "rows": rows, "display_from": cutoff.isoformat(),
            "display_next_matches": count}, weeks


def rotation_view(payload):
    """Original multi-gameweek rotation board; eight future PL matches per club."""
    view, weeks = club_fixture_view(payload, 8)
    return {**view, "rotation_view": True}, weeks

def six_gameweek_view(payload):
    """Next six official deadline GWs, not six matches; never include cup fixtures."""
    stamp = instant(payload.get("prediction_as_of_utc") or payload["as_of_utc"])
    deadlines = [e["id"] for e in payload.get("events", [])
                 if not e.get("finished") and e.get("deadline_time")
                 and instant(e["deadline_time"]) > stamp]
    first = min(deadlines, default=None)
    weeks = [w for w in sorted(payload["gameweeks"])
             if first is not None and first <= w < first + 6]
    rows = [r for r in payload["rows"] if r["gameweek"] in weeks
            and not r.get("finished") and not r.get("started")]
    return {**payload, "rows": rows, "pl_six_view": True}, weeks
