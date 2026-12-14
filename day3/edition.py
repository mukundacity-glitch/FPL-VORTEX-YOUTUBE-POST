"""Verified master player forecasts, fresh observed history and incumbent FDR."""
from functools import partial
from pathlib import Path
import hashlib
import json
import os

from .model.live_observations import capture_observations
from .model.fdr.live import generate
from .master import read_master, validate_coverage, instant
from .model.ingestion.live_model_inputs import player_observations
from datetime import datetime, timezone, timedelta
from .ratings import canonical_team_projection, load_fixture_ratings


def compute(directory, *, master_directory=None):
    root = Path(directory)
    master_directory = master_directory or os.environ.get("VORTEX_DAY3_MASTER_DIRECTORY")
    if not master_directory:
        raise ValueError("Verified MY-FPL-DATA export directory is required")
    source = capture_observations()["official"]
    boot, fixtures, gw = source["bootstrap"], source["official_fixtures"], source["target_gw"]
    doc = read_master(master_directory, boot, fixtures, gw)
    # Observed roster/history are presentation evidence, not a second forecast.
    roster, history, _, _ = player_observations(source)
    directory = root/"ratings"
    def validated_v3(current_boot, current_fixtures, current_gw):
        checked = read_master(master_directory, current_boot, current_fixtures, current_gw)
        if checked["forecast_sha256"] != doc["forecast_sha256"]:
            raise ValueError("Canonical master changed within the episode")
        return checked
    generate(directory, root/"cache", gw, validated_v3=validated_v3)
    os.environ["VORTEX_DAY3_FDR_DIR"] = str(directory)
    return bind(doc, source, {"player_rows": roster, "gameweek_rows": history})


def bind(doc, source, inputs):
    gw = doc["start_gameweek"]
    boot, fixtures = source["bootstrap"], source["official_fixtures"]
    if doc["forecast_recomputed"] is not False or doc["schema"] != "day3-canonical-master-v1":
        raise ValueError("Day 3 requires a verified canonical master edition")
    now = datetime.now(timezone.utc)
    if not instant(doc["cutoff"]) <= now < instant(doc["deadline"]) or now-instant(doc["cutoff"]) > timedelta(hours=12):
        raise ValueError("Day 3 canonical edition expired")
    validate_coverage(doc, boot, fixtures, gw)
    ratings = load_fixture_ratings(doc["season"], fixtures, range(gw, 39))
    if not ratings:
        raise ValueError("Missing local fixture ratings")
    teams = []
    for row in doc["tables"]["team_fixture"]:
        display = canonical_team_projection(row, ratings)
        for side in ("home", "away"):
            key = row["fixture_id"], row[side+"_team_id"]
            display["overall_fdr_"+side] = ratings[key]["overall_fdr"]
        teams.append(display)
    result = dict(doc, tables=dict(doc["tables"], team_fixture=teams),
                  roster=inputs["player_rows"], teams=boot["teams"],
                  player_history=inputs["gameweek_rows"])
    receipt = dict(season=doc["season"], start_gameweek=gw,
                   target_deadline=doc["deadline"], calculated_at=doc["calculated_at"],
                   master_forecast_sha256=doc["forecast_sha256"], master_run_id=doc["master_run_id"],
                   master_source_commit=doc["master_source_commit"],
                   forecast_sha256=hashlib.sha256(json.dumps(
                       result, sort_keys=True, allow_nan=False).encode()).hexdigest())
    return result, receipt, boot
