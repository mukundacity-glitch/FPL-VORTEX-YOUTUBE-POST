"""Read-only Day 2 edition inputs. No output or credentials leave the runner."""
from __future__ import annotations

import base64
from copy import deepcopy
from datetime import datetime, timedelta, timezone
import gzip
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import tempfile
import time
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import HTTPRedirectHandler, Request, build_opener

from .common import write_json_atomic

REPO = "mukundacity-glitch/MY-FPL-DATA"
DESIGN = "6d3d595d82acf27bc6a67ea3f5155efebc3155b7"
VOICE = "f8a1fe8d0ad0efcecf32790d2bac625aafb54187"
NOTEBOOK = "1a7f06869dda9e31bdbd36694d0c1a847d701e21"
PROFILE = "design_system/premium_4k"
NOTEBOOK_PATH = "legacy_benchmarks/v1/notebooks/DAY2_source.ipynb"
PINS = {
    "consumer/pull.py": (DESIGN, "7932917efd68d2e2e75af3bc1c5bf253c8c1883fbb3ec47d371eab0b1e8a811f"),
    "consumer/consumer.json": (DESIGN, "8ec0610610dbf0632b50137e6b51495632b26894971f332167a9a25233371156"),
    PROFILE + "/tokens.json": (DESIGN, "1426ddd317fc1a529ab8f470b5cbdf99744b4ae13b2fd0f795d7eb7f57a2237d"),
    PROFILE + "/fonts.json": (DESIGN, "748fa97af8c7fec6b0f16855b5a1c4a85ade9f18"),
    "configs/voice_narration.yaml": (VOICE, "9b94acd2166badc6549822505e74425f401f3e484f716af64f33b00355bb5240"),
    NOTEBOOK_PATH: (NOTEBOOK, "6725cb2e8295ded50181c71e56dca569be1f1f85"),
}
FONTS = {"Inter", "Barlow Condensed", "Bebas Neue"}
SPECS = {"draft": (854, 480, 10), "final": (3840, 2160, 30)}


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *_):
        return None


def get_json(url, token=None):
    headers = {"User-Agent": "FPL-Vortex-Day2", "Accept": "application/json"}
    if token:
        headers.update(Authorization="Bearer " + token, Accept="application/vnd.github+json")
    opener = build_opener(NoRedirect())
    for attempt in range(3):
        try:
            with opener.open(Request(url, headers=headers), timeout=25) as response:
                data = response.read(24 * 1024 * 1024 + 1)
                if len(data) > 24 * 1024 * 1024:
                    raise ValueError("Day 2 source response exceeds its size limit")
                return json.loads(data)
        except HTTPError as error:
            if error.code not in (429, 500, 502, 503, 504) or attempt == 2:
                raise
        except (URLError, TimeoutError):
            if attempt == 2:
                raise
        time.sleep(2 ** attempt)


def verify(raw, digest):
    actual = hashlib.sha256(raw).hexdigest() if len(digest) == 64 else hashlib.sha1(
        f"blob {len(raw)}\0".encode() + raw
    ).hexdigest()
    if actual != digest:
        raise ValueError("Pinned Day 2 input integrity check failed")
    return raw


def stage_profile(root, fetch):
    def store(path, ref, digest):
        rec = fetch("/contents/" + quote(path, safe="/") + "?ref=" + ref)
        if rec.get("encoding") != "base64":
            raise ValueError("Unexpected GitHub file encoding")
        raw = verify(base64.b64decode(rec["content"]), digest)
        dst = root / path
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_bytes(raw)

    for path, (ref, digest) in PINS.items():
        store(path, ref, digest)
    manifest = json.loads((root / PROFILE / "fonts.json").read_bytes())["fonts"]
    for font in manifest:
        if font["family"] in FONTS:
            store(PROFILE + "/fonts/" + font["file"], DESIGN, font["git_blob"])
    font_faces(root)
    speech(root)


def speech(root, visual_type=None):
    path = "configs/voice_narration.yaml"
    obj = json.loads(verify((root / path).read_bytes(), PINS[path][1]))
    profile = "animated" if visual_type in obj["animated_visual_types"] else "default"
    if obj["voice"] != "en-GB-RyanNeural":
        raise ValueError("Day 2 requires the approved Ryan voice")
    return {"voice": obj["voice"], **{k: obj["profiles"][profile][k] for k in ("rate", "pitch", "volume")}}


def tokens(root):
    path = PROFILE + "/tokens.json"
    return json.loads(verify((root / path).read_bytes(), PINS[path][1]))


def font_faces(root):
    path = PROFILE + "/fonts.json"
    manifest = json.loads(verify((root / path).read_bytes(), PINS[path][1]))["fonts"]
    result = []
    families = set()
    for item in manifest:
        family = item["family"]
        if family not in FONTS:
            continue
        families.add(family)
        path = root / PROFILE / "fonts" / item["file"]
        data = base64.b64encode(verify(path.read_bytes(), item["git_blob"])).decode("ascii")
        result.append("@font-face{font-family:" + json.dumps("Day2 Shared " + family) +
                      ";font-weight:" + item["weight"] +
                      ";font-display:block;src:url(data:font/ttf;base64," + data + ") format('truetype')}")
    if families != FONTS:
        raise ValueError("The approved Day 2 font set is incomplete")
    return "\n".join(result)


def timestamp(value):
    stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if stamp.tzinfo is None:
        raise ValueError("Missing source timezone")
    return stamp.astimezone(timezone.utc)


def index(rows, key):
    indexed = {}
    for row in rows:
        i = row[key]
        if type(i) is not int or i <= 0 or i in indexed:
            raise ValueError("Invalid or duplicate Day 2 record identity")
        indexed[i] = row
    if not indexed:
        raise ValueError("Day 2 data product has no records")
    return indexed


def edition(bootstrap, fixtures, now):
    events = index(bootstrap["events"], "id")
    if set(events) != set(range(1, 39)):
        raise ValueError("Incomplete official gameweek schedule")
    nxt = [row for row in events.values() if row.get("is_next") is True]
    if len(nxt) != 1:
        raise ValueError("Expected exactly one upcoming official gameweek")
    deadline = timestamp(nxt[0]["deadline_time"])
    if deadline <= now:
        raise ValueError("Official Day 2 deadline has already passed")
    start = timestamp(events[1]["deadline_time"]).year
    club_ids = set(index(bootstrap["teams"], "id"))
    if len(club_ids) != 20:
        raise ValueError("Incomplete official club roster")
    if any(p["team"] not in club_ids for p in index(bootstrap["elements"], "id").values()):
        raise ValueError("Official player without a valid club")
    by_club = {team: set() for team in club_ids}
    for row in index(fixtures, "id").values():
        h, a, gw = row["team_h"], row["team_a"], row["event"]
        if h not in club_ids or a not in club_ids or a == h or (gw is not None and gw not in events):
            raise ValueError("Invalid official fixture identity")
        for team, opponent in ((h, a), (a, h)):
            pair = (opponent, team == h)
            if pair in by_club[team]:
                raise ValueError("Repeated official fixture matchup")
            by_club[team].add(pair)
    return f"{start}-{str(start + 1)[-2:]}", nxt[0]["id"], deadline


def overlay_observed(bootstrap, players, clubs, season, gameweek, deadline, now):
    pm, cm = players["metadata"], clubs["metadata"]
    if (pm["season"] != season or cm["season"] != season or pm["next_gameweek"] != gameweek
            or timestamp(pm["next_deadline_utc"]) != deadline
            or pm["settled_gameweeks"] != cm["settled_gameweeks"]):
        raise ValueError("Master observations do not describe this official edition")
    source_time = timestamp(pm.get("market_as_of") or pm["generated_at"])
    if not now - timedelta(hours=30) <= source_time <= now + timedelta(minutes=5):
        raise ValueError("Master observations are outside their freshness window")
    pindex = index(players["players"], "player_id")
    cindex = index(clubs["teams"], "team_id")
    if set(cindex) != set(index(bootstrap["teams"], "id")) or set(pindex) != set(index(bootstrap["elements"], "id")):
        raise ValueError("Master and official roster coverage differ")
    result = deepcopy(bootstrap)
    fields = {
        "now_cost": ("price_gbp_m", lambda v: round(v * 10)),
        "selected_by_percent": ("ownership_pct", lambda v: str(v)),
        "transfers_in_event": ("transfers_in_event", int),
        "transfers_out_event": ("transfers_out_event", int),
    }
    for row in result["elements"]:
        p = pindex[row["id"]]
        if row["code"] != p["player_code"] or row["team"] != p["team_id"]:
            raise ValueError("Master player/club identity differs from live FPL")
        for field in ("total_points", "minutes", "starts", "goals_scored", "assists",
                      "expected_goals", "expected_assists", "expected_goal_involvements",
                      "defensive_contribution", "clean_sheets"):
            if field not in row:
                continue
            observed = p.get("totals", {}).get(field)
            if (type(observed) not in (int, float) or not -float("inf") < observed < float("inf")
                    or abs(float(row[field]) - observed) > 0.005):
                raise ValueError("Official totals and settled export do not reconcile")
            # Preserve official field types expected by the Day 2 notebook.
            row[field] = str(observed) if isinstance(row[field], str) else type(row[field])(observed)
        for target, (key, cast) in fields.items():
            v = p[key]
            if type(v) not in (int, float) or not 0 <= v < float("inf"):
                raise ValueError("Missing or invalid master observation")
            if target == "selected_by_percent" and v > 100:
                raise ValueError("Invalid master ownership")
            # A snapshot is not more authoritative than newer official values.
            # Select a single observed market source for the whole episode.
            candidate = cast(v)
            if float(row[target]) != float(candidate):
                raise ValueError("Live market moved since the master observations")
            row[target] = candidate
    return result


def stage_run(root, token):
    if not token:
        raise RuntimeError("Missing existing Day 2 FPL_DATA_READ_TOKEN")
    def fetch(path):
        return get_json("https://api.github.com/repos/" + REPO + path, token)
    def official(name):
        return get_json("https://fantasy.premierleague.com/api/" + name)
    root = root.resolve()
    if root.exists():
        raise RuntimeError("Day 2 requires a new private input directory")
    with tempfile.TemporaryDirectory(dir=root.parent, prefix=".day2-input-") as tmp:
        stage = Path(tmp) / "snapshot"
        stage.mkdir()
        stage_profile(stage, fetch)
        bootstrap, fixtures = official("bootstrap-static/"), official("fixtures/")
        now = datetime.now(timezone.utc)
        season, gw, deadline = edition(bootstrap, fixtures, now)
        spec = importlib.util.spec_from_file_location("_day2_master_reader", stage / "consumer/pull.py")
        reader = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(reader)
        catalog = reader.CATALOG["snapshots"]
        receipt = {"season": season, "gameweek": gw, "deadline": deadline.isoformat(),
                   "captured_at": now.isoformat(), "design": DESIGN, "voice": VOICE,
                   "observations": "Official FPL (frozen runner snapshot)",
                   "forecast": "Day 1 Value Board live research xPts/minutes and verified FPL-FDR; no unapproved V3",
                   "fixtures": "Official FPL (frozen runner snapshot)"}
        # Do not execute or admit research forecasts. A rejected observed
        # dataset cannot change any values used by the episode.
        try:
            bundle = stage / "observed"
            lock = reader.pull(fetch, ("players", "clubs"), bundle, season, gw, now=now)
            def read(key):
                path = catalog["products"][key]["file"]
                raw = verify((bundle / path).read_bytes(), lock["sha256"][path])
                return reader.strict_json(gzip.decompress(raw) if path.endswith(".gz") else raw)
            bootstrap = overlay_observed(bootstrap, read("players"), read("clubs"), season, gw, deadline, now)
            receipt.update(observations="MY-FPL-DATA observed fields, reconciled to official FPL",
                           observations_commit=lock["commit"])
        except (OSError, ValueError, RuntimeError, KeyError, TypeError, OverflowError) as err:
            receipt["observation_fallback"] = ("Observed export unavailable, stale, incomplete "
                                               "or different from frozen official FPL (" + type(err).__name__ + ")")
        write_json_atomic(stage / "edition.json", receipt)
        write_json_atomic(stage / "bootstrap.json", bootstrap)
        write_json_atomic(stage / "fixtures.json", fixtures)
        stage.rename(root)
    return receipt


def frozen(name):
    if name not in {"bootstrap", "fixtures"}:
        raise ValueError("Unknown Day 2 frozen input")
    directory = Path(os.environ["DAY2_SHARED_ROOT"])
    return json.loads((directory / (name + ".json")).read_bytes())


if __name__ == "__main__":
    import argparse
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("directory", type=Path)
    args = cli.parse_args()
    stage_run(args.directory, os.environ.get("FPL_DATA_READ_TOKEN"))
