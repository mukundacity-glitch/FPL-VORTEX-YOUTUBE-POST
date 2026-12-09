"""Day 1 shadow input adapter. Does not run the notebook or publish media."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import gzip
import hashlib
from importlib.util import module_from_spec, spec_from_file_location
import json
import os
from pathlib import Path
import tempfile
import time
from urllib.error import URLError
from urllib.parse import quote

MASTER_REPO = "mukundacity-glitch/MY-FPL-DATA"
DESIGN_REF = "6d3d595d82acf27bc6a67ea3f5155efebc3155b7"
VOICE_REF = "f8a1fe8d0ad0efcecf32790d2bac625aafb54187"
INPUTS = {
    "consumer/pull.py": "7932917efd68d2e2e75af3bc1c5bf253c8c1883fbb3ec47d371eab0b1e8a811f",
    "consumer/consumer.json": "8ec0610610dbf0632b50137e6b51495632b26894971f332167a9a25233371156",
    "design_system/premium_4k/tokens.json": "1426ddd317fc1a529ab8f470b5cbdf99744b4ae13b2fd0f795d7eb7f57a2237d",
    "configs/voice_narration.yaml": "9b94acd2166badc6549822505e74425f401f3e484f716af64f33b00355bb5240",
}
PRODUCTS = ("players", "clubs")
PLAYER_FIELDS = ("player_id", "player_code", "player", "team_id", "team", "position",
                 "availability_status", "chance_of_playing_next_round_pct", "price_gbp_m",
                 "ownership_pct", "totals", "per90", "form")
CLUB_FIELDS = ("team_id", "short_name", "name")


def verified_source(root: Path):
    for key, digest in INPUTS.items():
        path = root / key
        if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            raise ValueError(f"Missing or unpinned master input: {key}")
    # Execute only the reviewed, digest-pinned canonical reader, not a moving checkout.
    spec = spec_from_file_location("_day1_pinned_consumer", root / "consumer/pull.py")
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    design = module.strict_json((root / "design_system/premium_4k/tokens.json").read_bytes())
    # This pinned .yaml file is JSON-encoded.
    voice = module.strict_json((root / "configs/voice_narration.yaml").read_bytes())
    return module, design, voice


def identities(rows, key):
    result = set()
    for row in rows:
        value = row[key]
        if type(value) is not int or value < 1 or value in result:
            raise ValueError(f"Invalid or duplicate {key}")
        result.add(value)
    if not result:
        raise ValueError(f"No {key} rows")
    return result


def complete_view(view):
    matches = view["matches_played"]
    if type(matches) is not int or matches < 0:
        raise ValueError("Invalid club matches played")
    return {
        "matches_played": matches,
        **{
            k: {
                metric: cell["value"]
                for metric, cell in view[k].items()
                if type(cell["value"]) in (float, int)
                and type(cell["covered"]) is int and type(cell["matches"]) is int
                and cell["covered"] == cell["matches"] == matches and matches > 0
            }
            for k in ("totals", "per_match")
        },
    }


def project(player_bundle, club_bundle, season, gameweek, now):
    pm, cm = player_bundle["metadata"], club_bundle["metadata"]
    if pm["season"] != season or cm["season"] != season:
        raise ValueError("Master season does not match the Day 1 request")
    if type(pm["next_gameweek"]) is not int or pm["next_gameweek"] != gameweek:
        raise ValueError("Player snapshot does not target the Day 1 preview gameweek")
    deadline = datetime.fromisoformat(pm["next_deadline_utc"].replace("Z", "+00:00"))
    if deadline <= now:
        raise ValueError("Day 1 preview deadline has passed")
    if pm["settled_gameweeks"] != cm["settled_gameweeks"]:
        raise ValueError("Player and club settled gameweeks disagree")
    players, clubs = player_bundle["players"], club_bundle["teams"]
    identities(players, "player_id")
    club_ids = identities(clubs, "team_id")
    if len(club_ids) != 20 or cm["team_count"] != len(club_ids) or any(
        type(row["team_id"]) is not int or row["team_id"] not in club_ids for row in players
    ):
        raise ValueError("Club coverage or player-to-club join failed")
    # Explicitly omit the club future research fields and all forecast products.
    # Day 1 can present both sets of observations from this one immutable packet.
    return {
        "season": season, "planning_gameweek": gameweek,
        "settled_gameweeks": pm["settled_gameweeks"], "preview_deadline": deadline.isoformat(),
        "players": [{field: row[field] for field in PLAYER_FIELDS} for row in players],
        "clubs": [{**{field: row[field] for field in CLUB_FIELDS},
                   "views": {key: complete_view(row["views"][key])
                             for key in ("all", "home", "away")}} for row in clubs],
    }


def prepare(source, output, season, gameweek, get=None, now=None, sleep=time.sleep):
    reader, design, voice = verified_source(source)
    if type(gameweek) is not int or not 1 <= gameweek <= 38:
        raise ValueError("An explicit Day 1 planning gameweek (1–38) is required")
    if output.exists() or output.is_symlink():
        raise ValueError("Choose a new output path; never overwrite an edition")
    if get is None:
        token = os.environ.get("FPL_DATA_READ_TOKEN")
        if not token:
            raise ValueError("Set FPL_DATA_READ_TOKEN with approved MY-FPL-DATA read access")
        get = reader.requester(token)
    now = now or datetime.now(timezone.utc)
    scope = reader.CATALOG["snapshots"]

    def fetch(path):
        # Review builds retry transient transport failures only; malformed and
        # unauthorized responses from the canonical reader remain hard failures.
        for attempt in range(3):
            try:
                return get(path)
            except (TimeoutError, URLError):
                if attempt == 2:
                    raise ValueError("Master transport unavailable after three attempts") from None
                sleep(2 ** attempt)

    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".day1-shared-", dir=output.parent) as tmp:
        snapshot = Path(tmp) / "snapshot"
        commit = fetch("/branches/" + quote(scope["ref"], safe="/"))["commit"]["sha"]
        lock = reader.pull(fetch, PRODUCTS, snapshot, season, gameweek, now=now, fixed_sha=commit)
        bundles = []
        for key in PRODUCTS:
            path = snapshot / scope["products"][key]["file"]
            content = path.read_bytes()
            if hashlib.sha256(content).hexdigest() != lock["sha256"][scope["products"][key]["file"]]:
                raise ValueError("Master snapshot content digest mismatch")
            bundles.append(reader.strict_json(gzip.decompress(content) if path.suffix == ".gz" else content))
        packet = project(*bundles, season=season, gameweek=gameweek,
                         now=now)
        packet.update({"snapshot": lock, "graphics": design, "voice": voice,
                       "graphics_ref": DESIGN_REF, "voice_ref": VOICE_REF,
                       "production_release_enabled": False,
                       "prediction_status": "no_released_master_forecast"})
        stage = Path(tmp) / "edition.json"
        stage.write_text(json.dumps(packet, allow_nan=False, separators=(",", ":")) + "\n")
        stage.chmod(0o600)
        # Same filesystem; link atomically and fail if another run claimed the path.
        os.link(stage, output)
    return {"commit": lock["commit"], "validated_players": len(packet["players"]),
            "validated_clubs": len(packet["clubs"]), "production_release_enabled": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--master-source", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--season", required=True)
    parser.add_argument("--gameweek", type=int, required=True)
    args = parser.parse_args()
    try:
        # Day 1 lives in a public repo: place the packet outside this checkout.
        if args.output.resolve().is_relative_to(Path(__file__).resolve().parents[1]):
            raise ValueError("Use a private output location outside the Day 1 checkout")
        print(json.dumps(prepare(args.master_source, args.output, args.season, args.gameweek)))
    except (ValueError, OSError, TypeError, KeyError, EOFError) as exc:
        parser.exit(2, f"Day 1 shared inputs refused: {exc}\n")


if __name__ == "__main__":
    main()
