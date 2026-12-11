"""Read the FPL-FDR edition used for Day 1 fixture ratings."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path


def load_fixture_ratings(season, fixtures, gameweeks):
    """Match the published ratings to the current official fixture schedule."""
    directory = os.environ.get("VORTEX_DAY1_FDR_DIR")
    if not directory:
        return None
    root = Path(directory)
    manifest = json.loads((root / "manifest.json").read_bytes())
    raw = (root / "forecasts.json").read_bytes()
    if hashlib.sha256(raw).hexdigest() != manifest["sha256"]["forecasts.json"]:
        raise ValueError("FPL-FDR forecast checksum does not match its manifest")

    forecast = json.loads(raw)
    if (forecast["season"] != season or manifest["season"] != season
            or forecast["model_version"] != manifest["model_version"]
            or forecast["execution_mode"] != "live"):
        raise ValueError("FPL-FDR forecast does not match the live Day 1 season")

    rows = {}
    for row in forecast["rows"]:
        if row["gameweek"] not in gameweeks:
            continue
        key = (row["fixture_id"], row["team_id"])
        if key in rows:
            raise ValueError(f"Duplicate FPL-FDR rating for {key}")
        rows[key] = row

    ratings = {}
    for fixture in fixtures:
        if fixture["event"] not in gameweeks:
            continue
        home, away = fixture["team_h"], fixture["team_a"]
        for team, opponent, venue in ((home, away, "H"), (away, home, "A")):
            key = (fixture["id"], team)
            row = rows.get(key)
            if (row is None or row["gameweek"] != fixture["event"]
                    or row["opponent_id"] != opponent or row["venue"] != venue
                    or row["kickoff"] != fixture["kickoff_time"]):
                raise ValueError(f"FPL-FDR rating missing or schedule changed for {key}")
            if any(row[name] not in (1, 2, 3, 4, 5) for name in ("attack_fdr", "defence_fdr")):
                raise ValueError(f"Invalid FPL-FDR rating for {key}")
            if row["overall_fdr"] != (row["attack_fdr"] + row["defence_fdr"]) / 2:
                raise ValueError(f"Inconsistent overall FPL-FDR rating for {key}")
            ratings[key] = row
    return ratings
