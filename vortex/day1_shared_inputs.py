"""Day 1 shadow input adapter. Does not run the notebook or publish media."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
from math import isfinite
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
                 "ownership_pct", "transfers_in_event", "transfers_out_event", "totals", "per90", "form")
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
        "market_as_of": pm.get("market_as_of", pm.get("generated_at")),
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



def bootstrap_market(packet, bootstrap, *, gameweek):
    """Use shared observations for existing Market Outlook, not forecast data."""
    if packet["planning_gameweek"] != gameweek:
        raise ValueError("Shared market gameweek does not match Day 1")
    selected = {r["player_id"]: r for r in packet["players"]}
    if len(selected) != len(packet["players"]) or set(selected) != {r["id"] for r in bootstrap["elements"]}:
        raise ValueError("Shared market player coverage differs from Day 1")
    elements = []
    for row in bootstrap["elements"]:
        src = selected[row["id"]]
        if src["player_code"] != row["code"] or src["team_id"] != row["team"]:
            raise ValueError("Shared market player or club changed")
        inbound, outbound = src["transfers_in_event"], src["transfers_out_event"]
        if any(type(n) is not int or n < 0 for n in (inbound, outbound)):
            raise ValueError("Invalid official transfer counts")
        price = src["price_gbp_m"]
        if type(price) not in (int, float) or not isfinite(price) or not 0 < price <= 100:
            raise ValueError("Invalid shared market price")
        elements.append(dict(row, transfers_in_event=inbound, transfers_out_event=outbound,
                             now_cost=round(10*price), selected_by_percent=src["ownership_pct"],
                             status=src["availability_status"],
                             chance_of_playing_next_round=src["chance_of_playing_next_round_pct"]))
    return dict(bootstrap, elements=elements)


def materialize_source(root, token, request=None, *, voice_only=False, design_only=False):
    """Retrieve the existing private, pinned source; never print credentials."""
    from urllib.request import Request, build_opener, HTTPRedirectHandler
    from urllib.error import HTTPError
    import base64
    if not token and request is None:
        raise ValueError("Set FPL_DATA_READ_TOKEN with approved MY-FPL-DATA read access")
    class NoRedirect(HTTPRedirectHandler):
        def redirect_request(self, *_):
            return None
    opener = build_opener(NoRedirect())
    if request is None:
        def request(path):
            uri = "https://api.github.com/repos/" + MASTER_REPO + path
            req = Request(uri, headers={"Authorization": "Bearer " + token,
                                       "Accept": "application/vnd.github+json"})
            try:
                with opener.open(req, timeout=25) as response:
                    body = response.read(4*1024*1024+1)
            except HTTPError as exc:
                raise ValueError(f"Cannot read pinned MY-FPL-DATA file (HTTP {exc.code})") from None
            if len(body) > 4*1024*1024:
                raise ValueError("Pinned MY-FPL-DATA response too large")
            return json.loads(body)
    def put(path, sha, ref, algorithm="sha256"):
        row = request("/contents/" + quote(path, safe="/") + "?ref=" + ref)
        if row.get("type") != "file" or row.get("path") != path or row.get("encoding") != "base64":
            raise ValueError("Wrong pinned MY-FPL-DATA file")
        raw = base64.b64decode("".join(row["content"].split()), validate=True)
        digest = (hashlib.sha1(f"blob {len(raw)}\0".encode()+raw).hexdigest()
                  if algorithm == "git" else hashlib.sha256(raw).hexdigest())
        if row.get("size") != len(raw) or digest != sha:
            raise ValueError("Pinned MY-FPL-DATA file failed digest comparison")
        p = root / path
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(raw)
    if voice_only:
        path = "configs/voice_narration.yaml"
        put(path, INPUTS[path], VOICE_REF)
        return
    for path, sha in INPUTS.items():
        if not design_only or path.startswith("design_system/"):
            put(path, sha, VOICE_REF if path.startswith("configs/") else DESIGN_REF)
    from .day1_master_presentation import FONT_MANIFEST, FONT_FAMILIES
    prefix = "design_system/premium_4k/"
    put(prefix+"fonts.json",FONT_MANIFEST,DESIGN_REF,"git")
    fonts=json.loads((root/prefix/"fonts.json").read_bytes())["fonts"]
    for font in fonts:
        if font["family"] in FONT_FAMILIES:
            put(prefix+"fonts/"+font["file"],font["git_blob"],DESIGN_REF,"git")

def workflow_packet(*, now=None):
    """Load only this run's admitted packet. Unset means the documented legacy route."""
    path = os.environ.get("VORTEX_DAY1_SHARED_PACKET")
    if not path:
        return None
    from datetime import timedelta
    def stamp(value):
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    packet = json.loads(Path(path).read_bytes())
    expected_deadline = stamp(os.environ["VORTEX_DAY1_PREVIEW_DEADLINE"])
    target = int(os.environ["VORTEX_DAY1_PREVIEW_GW"])
    expected_season = os.environ["VORTEX_DAY1_SHARED_SEASON"]
    checked = now or datetime.now(timezone.utc)
    if packet["graphics_ref"] != DESIGN_REF or packet["voice_ref"] != VOICE_REF:
        raise ValueError("Day 1 shared design/voice revision differs from reviewed source")
    if (packet["season"] != expected_season or packet["planning_gameweek"] != target
            or stamp(packet["preview_deadline"]) != expected_deadline or checked >= expected_deadline):
        raise ValueError("Day 1 shared packet differs from the official preview")
    captured = stamp(packet["market_as_of"])
    if captured > checked + timedelta(minutes=5) or checked - captured > timedelta(hours=30):
        raise ValueError("Day 1 shared market snapshot is stale")
    if packet["production_release_enabled"] is not False:
        raise ValueError("Day 1 observed stats packet must not be treated as a forecast release")
    return packet

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--master-source", type=Path)
    source.add_argument("--from-github", action="store_true")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--profile-output", type=Path)
    parser.add_argument("--season", required=True)
    parser.add_argument("--gameweek", type=int, required=True)
    args = parser.parse_args()
    try:
        # Day 1 lives in a public repo: place the packet outside this checkout.
        if args.output.resolve().is_relative_to(Path(__file__).resolve().parents[1]):
            raise ValueError("Use a private output location outside the Day 1 checkout")
        if args.profile_output is not None:
            if not args.from_github or args.profile_output.resolve().is_relative_to(Path(__file__).resolve().parents[1]):
                raise ValueError("Profile output requires --from-github and a private destination")
            args.profile_output.mkdir(mode=0o700)
            materialize_source(args.profile_output, os.environ.get("FPL_DATA_READ_TOKEN"))
            result = prepare(args.profile_output, args.output, args.season, args.gameweek)
        elif args.from_github:
            with tempfile.TemporaryDirectory(prefix=".day1-profile-") as tmp:
                root = Path(tmp)
                materialize_source(root, os.environ.get("FPL_DATA_READ_TOKEN"))
                result = prepare(root, args.output, args.season, args.gameweek)
        else:
            result = prepare(args.master_source, args.output, args.season, args.gameweek)
        print(json.dumps(result))
    except (ValueError, OSError, TypeError, KeyError, EOFError) as exc:
        parser.exit(2, f"Day 1 shared inputs refused: {exc}\n")


if __name__ == "__main__":
    main()
