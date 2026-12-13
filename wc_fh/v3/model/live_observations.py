"""Stage 4a: fresh official observations and local historical CSV normalization.

No rendering, publishing, external Git checkout, or archived forecast input.
"""
from argparse import ArgumentParser
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path

from .ingestion.original_day3_feature_evidence import capture_role_inputs
from .ingestion.point_in_time import instant
from .ingestion.local_rate_inputs import compute


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      allow_nan=False, ensure_ascii=False).encode("utf-8")


def capture_observations(*, capture=capture_role_inputs, history_root=None):
    """Use one coherent official capture and optionally normalize local CSVs.

    history_root is a data directory containing data/YYYY-YYYY/..., not a
    required Git checkout. The normalized rates are not player forecasts.
    """
    official = capture(include_recent_minutes=True, include_bps_history=True,
                       include_phase10_availability=True, include_raw_observations=True)
    cutoff = instant(official["cutoff"])
    deadline = instant(official["deadline"])
    gw = official["target_gw"]
    settled = official["history_gws"]
    if (type(gw) is not int or not 1 <= gw <= 38 or cutoff >= deadline
            or not settled or sorted(set(settled)) != settled
            or any(type(g) is not int or not 1 <= g < gw for g in settled)):
        raise ValueError("Invalid official observation gameweek or cutoff")
    if any(len(h) != 64 or any(c not in "0123456789abcdef" for c in h)
           for h in official["source_sha256"].values()):
        raise ValueError("Invalid official source digest")
    expected_routes = {"bootstrap-static/", "fixtures/"} | {
        f"event/{g}/live/" for g in settled}
    if set(official["source_sha256"]) != expected_routes:
        raise ValueError("Incomplete official observation provenance")
    season = official["day3_bps"]["season"]
    if set(int(g) for g in official["settled_events"]) != set(settled):
        raise ValueError("Incomplete official settled history")
    result = {"schema": "day1-observations-v1", "season": season,
              "target_gameweek": gw, "cutoff": official["cutoff"],
              "deadline": official["deadline"], "official": official,
              "forecast_recomputed": False, "production_enabled": False,
              "historical_rates": None}
    if history_root is not None:
        rates, evidence = compute(history_root, players=official["rows"],
                                  fixtures=official["settled_fixtures"],
                                  season=season, cutoff=official["cutoff"],
                                  settled_gameweeks=settled,
                                  include_observations=True)
        result["historical_rates"] = {"rates": rates, "evidence": evidence}
    return result


def save_observations(output, payload):
    """Exclusive content-addressed write; never overwrite evidence."""
    raw = canonical(payload)
    path = Path(output) / (sha256(raw).hexdigest() + ".json")
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with path.open("xb") as stream:
            stream.write(raw)
    except FileExistsError:
        if path.read_bytes() != raw:
            raise ValueError("Conflicting observation archive")
    return path


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--history-root", type=Path)
    args = parser.parse_args()
    result = capture_observations(history_root=args.history_root)
    path = save_observations(args.output, result)
    print(json.dumps({"snapshot": str(path), "season": result["season"],
                      "target_gameweek": result["target_gameweek"],
                      "settled_gameweeks": result["official"]["history_gws"],
                      "players": len(result["official"]["rows"]),
                      "historical_rates_normalized": result["historical_rates"] is not None,
                      "forecast_recomputed": False, "production_enabled": False}, indent=2))


if __name__ == "__main__":
    main()
