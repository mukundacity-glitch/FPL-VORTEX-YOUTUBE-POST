"""Verified master-produced player forecasts for Day 2.

Production consumes a fresh checksum-verified MY-FPL-DATA export. The legacy
local generator is retained for offline parity tests only. FPL-FDR remains the
incumbent team display model until mathematical parity is demonstrated.
"""
from argparse import ArgumentParser
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from functools import partial
from hashlib import sha256
from math import fsum, isfinite, prod, isclose
from pathlib import Path
import gzip
import json
import os
import re
import subprocess

from .data import require_results_included

MASTER_COMMIT = "99bbd5471c3224e43cb50a55d90f6d82e8aa65b6"
MODEL = "VORTEX-V3-LIVE-ROLE-VERIFIED-DEFCON"
ENV = "VORTEX_DAY2_PLAYER_EDITION"
CANONICAL_REQUIRED = "VORTEX_DAY2_CANONICAL_REQUIRED"
MAX_FORECAST_BYTES = 256 * 1024 * 1024
MASTER_ORIGIN = "https://github.com/mukundacity-glitch/MY-FPL-DATA"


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
    if os.environ.get(CANONICAL_REQUIRED) == "1":
        raise ValueError("Local recalculation is disabled for canonical production")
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
    if (doc["schema"] != "day1-live-forecast-v1" or doc["model"] != "original"
            or doc["master_source_commit"] != MASTER_COMMIT or doc["selected_player_model"] != MODEL
            or doc["consumer_scope"] != "day1_research_estimates"
            or doc["forecast_recomputed"] is not True or doc["production_enabled"] is not False
            or doc["season"] != f"{year}-{(year+1)%100:02d}" or doc["start_gameweek"] != gw
            or doc["through_gameweek"] != 38 or instant(doc["deadline"]) != deadline
            or not cutoff <= calculated <= now < deadline):
        raise ValueError("Stale or mismatched master V3 research edition")
    require_results_included(cutoff, fixtures)
    return validate_coverage(doc, bootstrap, fixtures, gw)


def validate_coverage(doc, bootstrap, fixtures, gw):
    """Verify the actual official schedule and exact player fixture/week totals."""
    cutoff = instant(doc["cutoff"])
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
        number(row["sixty_minute_probability"],"60 minutes",0,app+1e-12)  # float rounding, as Day 1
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


def canonical_view(raw, receipt, bootstrap, fixtures, gw, *, now=None, picked=None):
    """Validate a master-produced draft; never relabel it as a local calculation."""
    now = now or datetime.now(timezone.utc)
    if len(raw) > MAX_FORECAST_BYTES or sha256(raw).hexdigest() != receipt["forecast_sha256"]:
        raise ValueError("Canonical master forecast checksum mismatch")
    if receipt["schema_version"] != 1 or receipt["scope"] != "verified_live_draft_no_consumer_activation":
        raise ValueError("Unsupported master receipt scope")
    doc = json.loads(raw, parse_constant=lambda v: (_ for _ in ()).throw(ValueError("Nonfinite master JSON: "+v)))
    m, tables = doc["metadata"], doc["tables"]
    if m["scope"] != "fresh_draft_forecast_no_model_promotion":
        raise ValueError("Unsupported master forecast scope")
    for key in ("season","start_gameweek","through_gameweek","calculated_at",
                "target_deadline","provider_commit","selected_math"):
        if receipt[key] != m[key]:
            raise ValueError("Master receipt mismatch: "+key)
    if m["official_source_sha256"] != receipt["source_sha256"]:
        raise ValueError("Master official source mismatch")
    if not re.fullmatch(r"[0-9a-f]{40}",receipt["engine_commit"]):
        raise ValueError("Invalid master engine commit")
    if m["selected_math"]["player_forecast"] != MODEL:
        raise ValueError("Master selected player model changed; review required")
    if set(tables) != {"player_fixture","player_gameweek","player_horizon","team_fixture"} or receipt["rows"] != {k:len(v) for k,v in tables.items()}:
        raise ValueError("Master forecast row counts mismatch")
    events = {int(e["id"]): e for e in bootstrap["events"]}
    year = int(events[1]["deadline_time"][:4])
    cutoff = instant(m["calculated_at"])
    deadline = instant(events[gw]["deadline_time"])
    if (m["season"] != f"{year}-{(year+1)%100:02d}" or m["start_gameweek"] != gw
            or m["through_gameweek"] != 38 or instant(m["target_deadline"]) != deadline
            or not cutoff <= now < deadline):
        raise ValueError("Canonical master forecast does not match the current FPL season, gameweek or deadline")
    require_results_included(cutoff, fixtures)
    roster = {p["player_id"]: (p["player_code"],p["team_id"]) for p in doc["roster"]}
    official = {p["id"]: (p["code"],p["team"]) for p in bootstrap["elements"]}
    if len(roster)!=len(doc["roster"]):
        raise ValueError("Canonical master roster changed")
    if roster!=official:
        if picked is None:
            raise ValueError("Canonical master roster changed")
        # Pasted-script video: only the picked players must be unchanged. Everyone else
        # who differs is left out, never estimated.
        same = {pid for pid in roster if official.get(pid)==roster[pid]}
        lost = sorted(set(picked)-same)
        if lost:
            names = {p["id"]: p.get("web_name", p["id"]) for p in bootstrap["elements"]}
            raise ValueError("No current forecast for "+", ".join(str(names.get(i,i)) for i in lost))
        print("Player list changed since the forecast; left out",len(set(roster)|set(official))-len(same),
              "players, none of them picked.",flush=True)
        bootstrap = {**bootstrap,"elements":[p for p in bootstrap["elements"] if p["id"] in same]}
        tables = {name:(rows if name=="team_fixture" else [r for r in rows if int(r["player_id"]) in same])
                  for name,rows in tables.items()}
    # These are presentation aliases only; numerical values remain untouched.
    view = dict(schema="day2-canonical-master-v1", season=m["season"],
                start_gameweek=gw,through_gameweek=38,cutoff=m["calculated_at"],
                calculated_at=m["calculated_at"],deadline=m["target_deadline"],
                master_source_commit=receipt["engine_commit"],selected_player_model=MODEL,
                selected_team_fdr_model=m["selected_math"].get("team_fdr"),
                consumer_scope="day2_research_estimates",forecast_recomputed=False,
                production_enabled=False,forecast_sha256=receipt["forecast_sha256"],
                master_run_id=receipt["run_id"],
                excluded_history_gameweeks=m.get("excluded_history_gameweeks",[]),
                tables={**tables,"pending_fixtures":doc["pending_fixtures"]})
    return validate_coverage(view,bootstrap,fixtures,gw)


def verify_master_checkout(directory, receipt):
    """Authenticate the trusted main Contents handoff using pinned Git lineage.

    The master evaluation job publishes these two files together only after
    validating its successful forecast artifact. This deliberately needs
    Contents read access, not the cross-repo Actions API or a new secret.
    """
    directory = Path(directory).resolve()
    root = directory.parents[1]
    expected = root / "exports" / "topic3_current"
    if directory not in (expected,root/"exports"/"metrics_current"):
        raise ValueError("Unexpected master export path")
    def git(*args):
        try:
            return subprocess.check_output(["git","-C",str(root),*args],text=True,
                                           stderr=subprocess.DEVNULL).strip()
        except subprocess.CalledProcessError as exc:
            raise ValueError("Master export Git provenance unavailable: "+args[0]) from exc
    if Path(git("rev-parse","--show-toplevel")).resolve()!=root:
        raise ValueError("Master export must be in its own Git checkout")
    if git("remote","get-url","origin").removesuffix(".git") != MASTER_ORIGIN:
        raise ValueError("Unexpected master repository origin")
    engine=receipt["engine_commit"]
    if not re.fullmatch(r"[0-9a-f]{40}",engine):
        raise ValueError("Invalid master engine commit")
    for key in ("run_id","run_attempt"):
        if not re.fullmatch(r"[1-9][0-9]*",str(receipt[key])):
            raise ValueError("Invalid master run identity")
    paths=[f"exports/{directory.name}/{name}" for name in ("receipt.json","current-predictions.json.gz")]
    git("ls-files","--error-unmatch","--",*paths)
    if git("status","--porcelain","--",*paths):
        raise ValueError("Master export working tree changed")
    publications=[git("log","-1","--format=%H","--",p) for p in paths]
    if not publications[0] or publications[0]!=publications[1]:
        raise ValueError("Master receipt and forecast were not published together")
    publication=publications[0]
    subject = ("Publish provisional FPL metrics [skip ci]" if directory.name == "metrics_current"
               else "Archive selected FPL forecast and settled evaluation [skip ci]")
    if git("show","-s","--format=%s",publication)!=subject:
        raise ValueError("Master export was not published by the expected archive workflow")
    if git("show","-s","--format=%ae",publication)!="41898282+github-actions[bot]@users.noreply.github.com":
        raise ValueError("Unexpected master export commit author")
    if publication==engine:
        raise ValueError("Master publication must follow its engine commit")
    git("merge-base","--is-ancestor",engine,publication)
    return publication


def stage_master(directory, output, target_gw):
    """Read one checked-out master export commit, verify run and official identity."""
    from .shared import frozen, rebind_archive
    directory,output = Path(directory),Path(output)
    metrics = directory.with_name("metrics_current")
    if directory.name == "topic3_current" and (metrics/"receipt.json").is_file():
        directory = metrics
    receipt = json.loads((directory/"receipt.json").read_bytes())
    with gzip.open(directory/"current-predictions.json.gz","rb") as stream:
        raw = stream.read(MAX_FORECAST_BYTES+1)
    publication=verify_master_checkout(directory,receipt)
    revision=subprocess.check_output(["git","-C",str(directory.resolve().parents[1]),"rev-parse","HEAD"],text=True).strip()
    rebind_archive(Path(os.environ["DAY2_SHARED_ROOT"]),revision)
    boot,fixtures = frozen("bootstrap"),frozen("fixtures")
    view = canonical_view(raw,receipt,boot,fixtures,target_gw)
    output.parent.mkdir(parents=True,exist_ok=True)
    with output.open("xb") as stream:
        stream.write(raw)
    with output.with_suffix(".receipt.json").open("x") as stream:
        json.dump(receipt,stream,sort_keys=True)
    with output.with_suffix(".sha256").open("x") as stream:
        stream.write(receipt["forecast_sha256"]+"\n")
    print("Verified MY-FPL-DATA player edition:", receipt["season"], "GW",target_gw,
          "run",receipt["run_id"],"export commit",publication,"sha256",receipt["forecast_sha256"],flush=True)
    return view


def load_edition(bootstrap, fixtures, gw, *, now=None):
    path = os.environ.get(ENV)
    if not path:
        if os.environ.get("VORTEX_DAY2_MASTER_REQUIRED") == "1" or os.environ.get(CANONICAL_REQUIRED) == "1":
            raise ValueError("Fresh master player edition is required")
        return None
    path = Path(path)
    raw = path.read_bytes()
    if sha256(raw).hexdigest() != path.with_suffix(".sha256").read_text().strip():
        raise ValueError("Master player edition checksum mismatch")
    receipt_path = path.with_suffix(".receipt.json")
    if receipt_path.exists():
        return canonical_view(raw,json.loads(receipt_path.read_bytes()),bootstrap,fixtures,gw,now=now)
    if os.environ.get(CANONICAL_REQUIRED) == "1":
        raise ValueError("Verified canonical master receipt is required")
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
    sources = p.add_mutually_exclusive_group(required=True)
    sources.add_argument("--history-cache", type=Path)
    sources.add_argument("--master-directory", type=Path)
    p.add_argument("--target-gw", type=int, required=True)
    a = p.parse_args()
    if a.master_directory:
        stage_master(a.master_directory,a.output,a.target_gw)
    else:
        if os.environ.get(CANONICAL_REQUIRED) == "1":
            p.error("Local recalculation is disabled for canonical production")
        generate(a.output,a.history_cache,a.target_gw)


if __name__ == "__main__":
    main()
