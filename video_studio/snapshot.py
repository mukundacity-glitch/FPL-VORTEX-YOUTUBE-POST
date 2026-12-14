"""Stage an immutable local edition before rendering; never change upstream repos."""
from __future__ import annotations

import gzip
import hashlib
import json
import os
import shutil
import subprocess
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

from vortex.day1_master_xpts import (
    MAX_FORECAST_BYTES, MASTER_ORIGIN, canonical_view, instant, verify_master_checkout,
)
from vortex.day1_preflight import fetch_json


def next_gameweek(bootstrap, now):
    events = bootstrap["events"]
    ids = [event["id"] for event in events]
    if len(ids) != len(set(ids)) or any(type(gw) is not int or not 1 <= gw <= 38 for gw in ids):
        raise ValueError("Invalid official Gameweek IDs")
    future = [(instant(e["deadline_time"]), e["id"]) for e in events
              if instant(e["deadline_time"]) > now]
    if not future:
        raise ValueError("No upcoming official Gameweek")
    return min(future)[1]


def completed_gameweeks(bootstrap, fixtures):
    """Require checked official results; future or unfinished matches are not history."""
    result = set()
    for event in bootstrap["events"]:
        gw = event["id"]
        matches = [f for f in fixtures if f.get("event") == gw]
        if (event.get("finished") is True and event.get("data_checked") is True
                and matches and all(f.get("finished") is True for f in matches)):
            result.add(gw)
    return result


def validate_history(document):
    rows = document.get("elements") if isinstance(document, dict) else None
    if not isinstance(rows, list) or not rows:
        raise ValueError("Official history is empty")
    ids = set()
    for row in rows:
        if (not isinstance(row, dict) or type(row.get("id")) is not int
                or row["id"] <= 0 or row["id"] in ids
                or not isinstance(row.get("stats"), dict)
                or type(row["stats"].get("total_points")) is not int):
            raise ValueError("Invalid or duplicate official historical player record")
        ids.add(row["id"])
    return document


def checkout_master(destination):
    """One read-only main checkout with full ancestry for the existing provenance gate."""
    destination = Path(destination)
    if destination.exists():
        raise FileExistsError(destination)
    for attempt in range(3):
        try:
            subprocess.run(
                ["git", "clone", "--filter=blob:none", "--no-tags", "--single-branch",
                 "--branch", "main", MASTER_ORIGIN, str(destination)],
                check=True, timeout=240, capture_output=True,
                env={**os.environ, "GIT_TERMINAL_PROMPT": "0"},
            )
            return destination / "exports" / "topic3_current"
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
            if destination.exists():
                shutil.rmtree(destination)
            if attempt == 2:
                raise RuntimeError("Unable to obtain current MY-FPL-DATA checkout") from None
            time.sleep(2 ** attempt)


def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, allow_nan=False,
                              separators=(",", ":")), encoding="utf-8")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def stage(destination, *, forecast=True, review_gameweeks=(), fetch=fetch_json,
          master_directory=None):
    """Build a complete local edition or leave no output. Historical-only runs need no master."""
    destination = Path(destination).resolve()
    if destination.exists():
        raise FileExistsError(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".studio-stage-", dir=destination.parent) as temp:
        work = Path(temp) / "edition"
        work.mkdir()
        # Obtain the master checkout first, then one official snapshot to validate against it.
        export = None
        if forecast:
            export = (Path(master_directory) if master_directory is not None
                      else checkout_master(Path(temp) / "master"))
        bootstrap = fetch("/bootstrap-static/")
        fixtures = fetch("/fixtures/")
        if (not isinstance(bootstrap, dict) or not bootstrap.get("elements")
                or not bootstrap.get("teams") or not isinstance(fixtures, list) or not fixtures):
            raise ValueError("Official FPL snapshot missing roster, teams or fixtures")
        now = datetime.now(timezone.utc)
        settled = completed_gameweeks(bootstrap, fixtures)
        weeks = (set(sorted(settled)[-6:]) if review_gameweeks is None else set(review_gameweeks))
        if any(type(gw) is not int or gw not in settled for gw in weeks):
            raise ValueError("Requested historical Gameweek is not officially settled")
        write_json(work / "bootstrap.json", bootstrap)
        write_json(work / "fixtures.json", fixtures)
        for gw in sorted(weeks):
            write_json(work / f"gw{gw}-actual.json",
                       validate_history(fetch(f"/event/{gw}/live/")))
        manifest = {"schema": 1, "official_captured_at": now.isoformat(),
                    "history_gameweeks": sorted(weeks), "forecast": None}
        if forecast:
            gw = next_gameweek(bootstrap, now)
            receipt = json.loads((export / "receipt.json").read_bytes())
            publication = verify_master_checkout(export, receipt)
            with gzip.open(export / "current-predictions.json.gz", "rb") as stream:
                raw = stream.read(MAX_FORECAST_BYTES + 1)
            verified_at = datetime.now(timezone.utc)
            canonical_view(raw, receipt, bootstrap, fixtures, gw, now=verified_at)
            (work / "forecast.json").write_bytes(raw)
            write_json(work / "receipt.json", receipt)
            manifest["forecast"] = {
                "gameweek": gw, "publication_commit": publication,
                "engine_commit": receipt["engine_commit"], "run_id": receipt["run_id"],
                "calculated_at": receipt["calculated_at"], "deadline": receipt["target_deadline"],
                "verified_at": verified_at.isoformat(),
            }
        manifest["sha256"] = {p.name: digest(p) for p in sorted(work.iterdir())}
        write_json(work / "manifest.json", manifest)
        # Atomic publication on the same filesystem. No network is needed to read the edition.
        if destination.exists():
            raise FileExistsError(destination)
        work.rename(destination)
    return manifest


def verify_local(directory):
    """Detect incomplete or changed staged inputs before any render."""
    directory = Path(directory)
    manifest = json.loads((directory / "manifest.json").read_bytes())
    checksums = manifest["sha256"]
    expected = {"bootstrap.json", "fixtures.json"}
    expected.update(f"gw{gw}-actual.json" for gw in manifest["history_gameweeks"])
    if manifest["forecast"] is not None:
        expected.update({"forecast.json", "receipt.json"})
    if set(checksums) != expected or manifest["schema"] != 1:
        raise ValueError("Incomplete local edition manifest")
    for name, checksum in checksums.items():
        if digest(directory / name) != checksum:
            raise ValueError("Local edition checksum mismatch: " + name)
    return manifest
