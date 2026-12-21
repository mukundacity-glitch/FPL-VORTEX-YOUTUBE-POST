"""One fresh, master-selected V3 analytical research edition for Day 1.

Same player model and observation provider as MY-FPL-DATA, recalculated locally.
No private cross-repository checkout, archived forecast or release-gate override.
The separate FPL-FDR team display edition remains authoritative for team boards.
"""
from argparse import ArgumentParser
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from functools import partial
from hashlib import sha256
from math import fsum, isfinite, prod, isclose
from pathlib import Path
import json
import os

MASTER_COMMIT = "99bbd5471c3224e43cb50a55d90f6d82e8aa65b6"
MODEL = "VORTEX-V3-LIVE-ROLE-VERIFIED-DEFCON"
ENV = "VORTEX_WC_FH_PLAYER_EDITION"


def instant(value):
    x = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    if x.tzinfo is None:
        raise ValueError("Unzoned master forecast timestamp")
    return x


def absent(value):
    return value is None or str(value) in ("nan", "NaT", "<NA>")


def number(value, name, lo=None, hi=None):
    if type(value) not in (int, float) or not isfinite(value):
        raise ValueError("Nonfinite master forecast " + name)
    if (lo is not None and value < lo) or (hi is not None and value > hi):
        raise ValueError("Out-of-range master forecast " + name)
    return float(value)


def generate(output, history_cache, target_gw):
    from .model.forecast import calculate_predictions
    from .model.stage4c import run_live_pipeline
    # Use the current master-selected extracted source, not the legacy notebook
    # as an executable source. The notebook exists only for parity tests.
    doc = run_live_pipeline(history_cache=history_cache, target_gw=target_gw,
                            predict=partial(calculate_predictions, notebook=None))
    doc.update(master_source_commit=MASTER_COMMIT, selected_player_model=MODEL,
               consumer_scope="day1_research_estimates")
    raw = json.dumps(doc, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("xb") as f:
        f.write(raw)
    with output.with_suffix(".sha256").open("x") as f:
        f.write(sha256(raw).hexdigest()+"\n")
    print("Fresh master V3 player edition:", doc["season"], doc["start_gameweek"],
          "fixture rows", len(doc["tables"]["player_fixture"]), "sha256", sha256(raw).hexdigest())
    return doc


def validate_edition(doc, bootstrap, fixtures, gw, *, now=None):
    now = now or datetime.now(timezone.utc)
    events = {int(e["id"]): e for e in bootstrap["events"]}
    year = min(int(e["deadline_time"][:4]) for e in events.values())
    deadline = instant(events[gw]["deadline_time"])
    cutoff, calculated = instant(doc["cutoff"]), instant(doc["calculated_at"])
    hub = (doc["schema"] == "hub-inputs-v1" and doc["forecast_recomputed"] is False
           and len(doc.get("hub_digest","")) == 64 and len(doc["master_source_commit"]) == 40)
    local = (doc["schema"] == "day1-live-forecast-v1" and doc["forecast_recomputed"] is True
             and doc["master_source_commit"] == MASTER_COMMIT)
    if (not (hub or local) or doc["model"] != "original"
            or doc["selected_player_model"] != MODEL
            or doc["consumer_scope"] != "day1_research_estimates"
            or doc["production_enabled"] is not False
            or doc["season"] != f"{year}-{(year+1)%100:02d}" or doc["start_gameweek"] != gw
            or doc["through_gameweek"] != 38 or instant(doc["deadline"]) != deadline
            or not cutoff <= calculated <= now < deadline
            or now-cutoff > timedelta(hours=12)):
        raise ValueError("Stale or mismatched master V3 research edition")
    players = {int(p["id"]): p for p in bootstrap["elements"]}
    if len(players) != len(bootstrap["elements"]):
        raise ValueError("Duplicate official player ID")
    # Match the current official future schedule including unresolved assignments.
    def normalized(f):
        return (None if absent(f.get("event")) else int(f["event"]),
                int(f["team_h"]), int(f["team_a"]),
                None if absent(f.get("kickoff_time")) else instant(f["kickoff_time"]))
    live = {int(f["id"]): normalized(f) for f in fixtures
            if absent(f.get("event")) or int(f["event"]) >= gw}
    tables = doc["tables"]
    teams = {}
    for row in tables["team_fixture"]:
        fid = int(row["fixture_id"])
        if fid in teams:
            raise ValueError("Duplicate master team fixture")
        teams[fid] = (int(row["gameweek"]), int(row["home_team_id"]), int(row["away_team_id"]),
                      instant(row["kickoff_time"]))
    pending = {}
    for row in tables["pending_fixtures"]:
        fid = int(row["id"])
        if fid in teams or fid in pending:
            raise ValueError("Duplicate pending master fixture")
        pending[fid] = normalized(row)
    if {**teams, **pending} != live:
        raise ValueError("Master player forecast official schedule changed")
    known_by_club = defaultdict(set)
    pending_by_club = defaultdict(set)
    for fid, (week,h,a,_) in teams.items():
        for club in (h,a):
            known_by_club[club,week].add(fid)
    for fid, (week,h,a,_) in pending.items():
        for g in (range(gw,39) if week is None else (week,)):
            for club in (h,a):
                pending_by_club[club,g].add(fid)
    groups = defaultdict(list)
    seen = set()
    for row in tables["player_fixture"]:
        pid, fid = int(row["player_id"]), int(row["fixture_id"])
        p = players.get(pid)
        fx = teams.get(fid)
        if (p is None or fx is None or (pid,fid) in seen
                or (row["player_code"], row["team_id"]) != (p["code"], p["team"])
                or row["gameweek"] != fx[0] or p["team"] not in fx[1:3]
                or row["calculation_status"] != "READY" or row["model_version"] != MODEL
                or instant(row["forecast_timestamp"]) != cutoff):
            raise ValueError("Master player fixture identity or source mismatch")
        seen.add((pid,fid))
        xp = number(row["fixture_expected_points"],"xPts")
        if xp != number(row["analytical_xpts"],"analytical xPts"):
            raise ValueError("Master player xPts alias mismatch")
        number(row["expected_minutes"],"minutes",0,90)
        app = number(row["appearance_probability"],"appearance",0,1)
        number(row["start_probability"],"start",0,1)
        number(row["sixty_minute_probability"],"60 minutes",0,app)
        groups[pid,fx[0]].append(row)
    week_index = {}
    for row in tables["player_gameweek"]:
        pid, week = int(row["player_id"]), int(row["gameweek"])
        p = players.get(pid)
        key = pid,week
        if p is None or key in week_index or not gw <= week <= 38 or row["team_id"] != p["team"]:
            raise ValueError("Master weekly player identity mismatch")
        part = groups[key]
        planned = known_by_club[p["team"],week]
        missing = pending_by_club[p["team"],week]
        status = "pending" if missing else "complete" if planned else "blank"
        if ({x["fixture_id"] for x in part} != planned or len(part)!=len(planned)
                or row["fixture_count"] != len(planned) or row["coverage"] != status):
            raise ValueError("Master weekly coverage mismatch")
        for dest,src in (("analytical_xpts","fixture_expected_points"),("expected_minutes","expected_minutes")):
            if missing:
                if row[dest] is not None:
                    raise ValueError("Pending master forecast is not unknown")
            elif not isclose(number(row[dest],dest),fsum(x[src] for x in part),rel_tol=0,abs_tol=1e-10):
                raise ValueError("Master weekly forecast does not reconcile")
        week_index[key] = row
    if set(week_index) != {(pid,g) for pid in players for g in range(gw,39)}:
        raise ValueError("Incomplete master weekly forecast")
    return doc


def load_edition(bootstrap, fixtures, gw, *, now=None):
    path = os.environ.get(ENV)
    if not path:
        if os.environ.get("VORTEX_WC_FH_MASTER_REQUIRED") == "1":
            raise ValueError("Fresh master player edition is required")
        return None
    path = Path(path)
    raw = path.read_bytes()
    if sha256(raw).hexdigest() != path.with_suffix(".sha256").read_text().strip():
        raise ValueError("Master player edition checksum mismatch")
    return validate_edition(json.loads(raw), bootstrap, fixtures, gw, now=now)


def fixture_index(doc, weeks):
    """Exact fixture xPts and xMins; never admit an unresolved weekly total."""
    if doc is None:
        return None
    weeks = set(weeks)
    pending = {r["player_id"] for r in doc["tables"]["player_gameweek"]
               if r["gameweek"] in weeks and r["coverage"] == "pending"}
    return {(r["player_id"],r["player_code"],r["team_id"],r["gameweek"],r["fixture_id"]):
            (r["fixture_expected_points"],r["expected_minutes"])
            for r in doc["tables"]["player_fixture"]
            if r["gameweek"] in weeks and r["player_id"] not in pending}


def presentation_frames(doc):
    """Use the same unrounded analytical totals for all Day 1 presentation consumers."""
    import pandas as pd
    start = doc["start_gameweek"]
    fixture = doc["tables"]["player_fixture"]
    weekly = doc["tables"]["player_gameweek"]
    by_id = defaultdict(dict)
    next_rows = defaultdict(list)
    for row in weekly:
        by_id[row["player_id"]][row["gameweek"]] = row
    for row in fixture:
        if row["gameweek"] == start:
            next_rows[row["player_id"]].append(row)
    horizon = []
    for pid, weeks in by_id.items():
        def total(n):
            window = [weeks[g] for g in range(start,min(39,start+n))]
            return (fsum(r["analytical_xpts"] for r in window)
                    if all(r["coverage"] != "pending" for r in window) else None)
        # Older narration readers coerce missing values to zero; do not hand
        # them incomplete next-GW or five-GW estimates as valid forecasts.
        if total(1) is None or total(5) is None:
            continue
        part = next_rows[pid]
        horizon.append(dict(player_id=pid,next_gw_xpts=total(1),xpts_3gw=total(3),
            xpts_5gw=total(5),xpts_6gw=total(6),xpts_8gw=total(8),xpts_10gw=total(10),
            p_start_next_gw=1-prod(1-r["start_probability"] for r in part),
            p_appear_next_gw=1-prod(1-r["appearance_probability"] for r in part),
            p_60_next_gw=1-prod(1-r["sixty_minute_probability"] for r in part),
            expected_minutes_next_gw=weeks[start]["expected_minutes"]))
    return pd.DataFrame(fixture), pd.DataFrame(horizon)


def main():
    p = ArgumentParser(description=__doc__)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--history-cache", type=Path, required=True)
    p.add_argument("--target-gw", type=int, required=True)
    a = p.parse_args()
    generate(a.output,a.history_cache,a.target_gw)


if __name__ == "__main__":
    main()
