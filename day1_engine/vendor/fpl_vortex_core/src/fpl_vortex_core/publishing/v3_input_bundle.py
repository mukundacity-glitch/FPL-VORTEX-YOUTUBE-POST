"""Capture canonical V3 input components once, privately. Never a forecast."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
from math import isfinite
from pathlib import Path
import re
import tempfile

from ..benchmark.fdr_cycle import canonical
from ..ingestion.official_team_feed import MAX_SOURCE_AGE
from ..ingestion.original_day3_feature_evidence import capture_role_inputs
from ..ingestion.point_in_time import instant
from .day3_bps_shadow import evaluate
from .remaining_fixture_inputs import build as build_fixture_inputs

SCHEMA = "v3-official-input-bundle-v3"
FILES = ("players.json", "bonus_inputs.json", "target_fixtures.json", "remaining_fixture_inputs.json", "settled_fixtures.json")
PIN = re.compile(r"[0-9a-f]{64}")


def digest(data):
    return sha256(data).hexdigest()


def assemble(src, *, season, gameweek, now=None):
    now = now or datetime.now(timezone.utc)
    if (src["stage"] != "OFFICIAL_DAY3_ROLE_INPUTS_ONLY"
            or type(gameweek) is not int or not 1 <= gameweek <= 38
            or src["target_gw"] != gameweek or src["day3_bps"]["season"] != season
            or not instant(src["cutoff"]) <= now < instant(src["deadline"])):
        raise ValueError("Requested V3 edition differs from the official pre-deadline capture")
    if now - instant(src["cutoff"]) > MAX_SOURCE_AGE:
        raise ValueError("Stale V3 input capture")
    if not PIN.fullmatch(src["snapshot_id"]) or any(
        not isinstance(v, str) or not PIN.fullmatch(v) for v in src["source_sha256"].values()
    ):
        raise ValueError("Missing official source identities")
    if not {"bootstrap-static/", "fixtures/"} <= src["source_sha256"].keys():
        raise ValueError("Missing official roster or fixture source")
    players = src["rows"]
    if not players or len({p["player_id"] for p in players}) != len(players):
        raise ValueError("Missing or duplicate player in the canonical capture")
    clubs = {p["team_id"] for p in players}
    for p in players:
        probability = p["phase10_availability_probability"]
        if type(probability) not in (int, float) or not isfinite(probability) or not 0 <= probability <= 1:
            raise ValueError("Invalid Phase 10 model probability")
    fixtures = src["target_fixtures"]
    if len({f["id"] for f in fixtures}) != len(fixtures):
        raise ValueError("Duplicate target fixture")
    if any(f["team_h"] == f["team_a"] or not {f["team_h"], f["team_a"]} <= clubs
           or instant(f["kickoff_time"]) < instant(src["deadline"]) for f in fixtures):
        raise ValueError("Invalid target fixture or player-to-fixture join")
    bps, bps_report = evaluate(src)
    if set(json.loads(bps)) != {str(p["player_code"]) for p in players}:
        raise ValueError("Bonus evidence and model availability use different rosters")
    remaining = build_fixture_inputs(players, src["remaining_fixtures"], fixtures,
                                     gameweek=gameweek, deadline=src["deadline"])
    settled = src["settled_fixtures"]
    if (len({f["fixture_id"] for f in settled}) != len(settled)
            or {f["gameweek"] for f in settled} != set(src["history_gws"])
            or any(instant(f["kickoff_time"]) >= instant(src["cutoff"]) for f in settled)):
        raise ValueError("Invalid settled fixture identities")
    files = {"players.json": canonical(players), "bonus_inputs.json": bps,
             "target_fixtures.json": canonical(fixtures),
             "remaining_fixture_inputs.json": canonical(remaining),
             "settled_fixtures.json": canonical(settled)}
    receipt = {
        "schema_version": SCHEMA, "scope": "private_input_capture_only",
        "season": season, "gameweek": gameweek, "cutoff": src["cutoff"], "deadline": src["deadline"],
        "snapshot_id": src["snapshot_id"], "source_sha256": src["source_sha256"],
        "players": len(players), "fixtures": len(fixtures), "settled_gameweeks": src["history_gws"],
        "bps_input_rows": bps_report["input_rows"], "unknown_role_count": src["unknown_role_count"],
        "settled_fixture_count": len(settled),
        "through_gameweek": 38, "remaining_confirmed_fixtures": len(remaining["confirmed"]),
        "remaining_pending_fixtures": len(remaining["pending"]),
        "remaining_player_fixture_rows": len(remaining["player_fixtures"]),
        "forecast_recomputed": False, "production_release_enabled": False,
        "sha256": {name: digest(data) for name, data in files.items()},
    }
    return files, receipt


def verify(path, *, season, gameweek, now=None):
    path = Path(path)
    receipt = json.loads((path / "receipt.json").read_bytes())
    if (receipt["schema_version"] != SCHEMA or receipt["scope"] != "private_input_capture_only"
            or receipt["season"] != season or receipt["gameweek"] != gameweek
            or receipt["forecast_recomputed"] is not False or receipt["production_release_enabled"] is not False
            or set(receipt["sha256"]) != set(FILES)):
        raise ValueError("Wrong V3 input handoff")
    clock = now or datetime.now(timezone.utc)
    cutoff, deadline = instant(receipt["cutoff"]), instant(receipt["deadline"])
    if not cutoff <= clock < deadline or clock - cutoff > MAX_SOURCE_AGE:
        raise ValueError("Stale V3 input capture")
    for name, count in (("players.json", receipt["players"]), ("bonus_inputs.json", receipt["players"]),
                        ("target_fixtures.json", receipt["fixtures"]),
                        ("settled_fixtures.json", receipt["settled_fixture_count"])):
        member = path / name
        if member.is_symlink() or not member.is_file():
            raise ValueError("Unsafe V3 input member")
        raw = member.read_bytes()
        if digest(raw) != receipt["sha256"][name] or len(json.loads(raw)) != count:
            raise ValueError("V3 input contents changed")
    member = path / "remaining_fixture_inputs.json"
    if member.is_symlink() or not member.is_file():
        raise ValueError("Unsafe remaining fixture input member")
    raw = member.read_bytes()
    if digest(raw) != receipt["sha256"]["remaining_fixture_inputs.json"]:
        raise ValueError("Remaining fixture input contents changed")
    remaining = json.loads(raw)
    rebuilt = build_fixture_inputs(
        json.loads((path / "players.json").read_bytes()),
        remaining["confirmed"] + remaining["pending"],
        json.loads((path / "target_fixtures.json").read_bytes()),
        gameweek=gameweek, deadline=receipt["deadline"],
    )
    if (remaining != rebuilt or receipt["through_gameweek"] != 38
            or receipt["remaining_confirmed_fixtures"] != len(remaining["confirmed"])
            or receipt["remaining_pending_fixtures"] != len(remaining["pending"])
            or receipt["remaining_player_fixture_rows"] != len(remaining["player_fixtures"])):
        raise ValueError("Remaining fixture input coverage or identity changed")
    return receipt


def generate(output, *, season=None, gameweek=None, capture=capture_role_inputs):
    output = Path(output)
    if output.exists() or output.is_symlink():
        raise ValueError("Choose a new snapshot directory")
    if (season is None) != (gameweek is None):
        raise ValueError("Specify both season and gameweek, or derive both from the same capture")
    src = capture(include_recent_minutes=True, include_bps_history=True, include_phase10_availability=True)
    if season is None:
        season, gameweek = src["day3_bps"]["season"], src["target_gw"]
    files, receipt = assemble(src, season=season, gameweek=gameweek)
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent, prefix=".v3-inputs-") as tmp:
        stage = Path(tmp) / "capture"
        stage.mkdir(mode=0o700)
        for name, raw in files.items():
            (stage / name).write_bytes(raw)
        (stage / "receipt.json").write_bytes(canonical(receipt))
        verify(stage, season=season, gameweek=gameweek)
        stage.rename(output)
    return receipt


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--season")
    cli.add_argument("--gameweek", type=int)
    cli.add_argument("--auto", action="store_true", help="Derive the edition from the one coherent official capture")
    cli.add_argument("--output", required=True, type=Path)
    cli.add_argument("--verify-only", action="store_true")
    args = cli.parse_args()
    if args.auto:
        if args.verify_only or args.season is not None or args.gameweek is not None:
            cli.error("--auto is for generation without an explicit edition")
    elif args.season is None or args.gameweek is None:
        cli.error("Specify --season and --gameweek, or --auto")
    function = verify if args.verify_only else generate
    result = function(args.output, season=args.season, gameweek=args.gameweek)
    print(f"Verified {result['players']} player input rows for GW{result['gameweek']}. No forecast or release was produced.")
