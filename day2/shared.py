"""Read-only Day 2 edition inputs. No output or credentials leave the runner."""
from __future__ import annotations

import base64
from copy import deepcopy
from datetime import datetime, timedelta, timezone
import gzip
import hashlib
from .voice import VOICE, PROFILE as BODY, INTRO_PROFILE
import json
import os
from pathlib import Path
import tempfile
import re
import subprocess
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from .common import write_json_atomic

DESIGN = "6d3d595d82acf27bc6a67ea3f5155efebc3155b7"
NOTEBOOK = "1a7f06869dda9e31bdbd36694d0c1a847d701e21"
PROFILE = "design_system/premium_4k"
NOTEBOOK_PATH = "legacy_benchmarks/v1/notebooks/DAY2_source.ipynb"
PINS = {
    PROFILE + "/tokens.json": (DESIGN, "1426ddd317fc1a529ab8f470b5cbdf99744b4ae13b2fd0f795d7eb7f57a2237d"),
    PROFILE + "/fonts.json": (DESIGN, "748fa97af8c7fec6b0f16855b5a1c4a85ade9f18"),
    NOTEBOOK_PATH: (NOTEBOOK, "6725cb2e8295ded50181c71e56dca569be1f1f85"),
}
FONTS = {"Inter", "Barlow Condensed", "Bebas Neue"}
SPECS = {"draft": (854, 480, 10), "final": (3840, 2160, 30)}


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *_):
        return None


def get_bytes(url):
    headers = {"User-Agent": "FPL-Vortex-Day2", "Accept": "application/json"}
    parsed = urlsplit(url)
    if parsed.scheme == "https" and parsed.netloc == "fantasy.premierleague.com" and parsed.path.startswith("/api/"):
        headers.update({
            "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/156.0.0.0 Safari/537.36",
            "Accept": "application/json, text/plain, */*",
            "Accept-Language": "en-GB,en;q=0.9",
            "Origin": "https://fantasy.premierleague.com",
            "Referer": "https://fantasy.premierleague.com/",
            "Sec-Fetch-Dest": "empty", "Sec-Fetch-Mode": "cors",
            "Sec-Fetch-Site": "same-origin", "Cache-Control": "no-cache",
            "Pragma": "no-cache",
        })
    token = os.environ.get("FPL_DATA_READ_TOKEN")
    if token and url.startswith("https://raw.githubusercontent.com/mukundacity-glitch/MY-FPL-DATA/"):
        headers["Authorization"] = "token " + token
    opener = build_opener(NoRedirect())
    for attempt in range(3):
        try:
            with opener.open(Request(url, headers=headers), timeout=25) as response:
                data = response.read(24 * 1024 * 1024 + 1)
                if len(data) > 24 * 1024 * 1024:
                    raise ValueError("Day 2 source response exceeds its size limit")
                return data
        except HTTPError as error:
            if error.code not in (429, 500, 502, 503, 504) or attempt == 2:
                raise
        except (URLError, TimeoutError):
            if attempt == 2:
                raise
        time.sleep(2 ** attempt)


def get_json(url):
    return json.loads(get_bytes(url))


# Only these live FPL player observations enter production content.
LIVE_PLAYER_FIELDS = ("status", "news", "news_added", "chance_of_playing_this_round",
                      "chance_of_playing_next_round", "transfers_in_event", "transfers_out_event",
                      "transfers_in", "transfers_out", "now_cost", "cost_change_event",
                      "cost_change_start", "price_change_percent", "price_change_projections",
                      "price_change_calibrating", "price_change_locked_until")
HUB_ORIGIN = "https://github.com/mukundacity-glitch/MY-FPL-DATA"

def hub_revision():
    token = os.environ.get("FPL_DATA_READ_TOKEN")
    auth = []
    if token:
        basic = base64.b64encode(("x-access-token:" + token).encode()).decode()
        auth = ["-c", "http.extraHeader=Authorization: Basic " + basic]
    result = subprocess.check_output(["git", *auth, "ls-remote", HUB_ORIGIN, "refs/heads/main"],
                                     text=True, timeout=30).strip().split()
    if len(result)!=2 or result[1]!="refs/heads/main" or not re.fullmatch(r"[0-9a-f]{40}",result[0]):
        raise ValueError("Canonical MY-FPL-DATA main revision unavailable")
    return result[0]

def hub_archive(revision, now=None):
    from .data import load_repo
    # The early workflow step has only the stdlib and cryptography installed.
    # Use its existing bounded HTTPS transport, not a new dependency or secret.
    return load_repo(revision, fetch=get_bytes, now=now)

def live_updates(bootstrap):
    return [{"id": p["id"],"code":p["code"],"team":p["team"],
             **{k:p[k] for k in LIVE_PLAYER_FIELDS if k in p}} for p in bootstrap["elements"]]

def merge_live_updates(bootstrap, updates):
    archive=index(bootstrap["elements"],"id"); live=index(updates,"id")
    if set(archive)!=set(live):
        raise ValueError("Master roster changed; refresh MY-FPL-DATA before Day 2")
    merged=deepcopy(bootstrap)
    for p in merged["elements"]:
        update=live[p["id"]]
        if (p["code"],p["team"])!=(update["code"],update["team"]):
            raise ValueError("Master roster identity changed; refresh MY-FPL-DATA before Day 2")
        for k in LIVE_PLAYER_FIELDS:
            if k in update:
                if k.startswith("transfers_") and (type(update[k]) is not int or update[k]<0):
                    raise ValueError("Invalid live transfer observation")
                if k=="now_cost" and (type(update[k]) is not int or update[k]<=0):
                    raise ValueError("Invalid live price observation")
                p[k]=update[k]
    return merged

def late_flags(before, after):
    """Players whose availability worsened after the forecast was made."""
    from .math_alignment import _status_factor
    old=index(before["elements"],"id")
    return sorted(p["id"] for p in after["elements"] if _status_factor(p)<_status_factor(old[p["id"]]))

def rebind_archive(root,revision,now=None):
    """Reconcile the earlier runner snapshot with the exact checked-out hub revision."""
    now=now or datetime.now(timezone.utc)
    root=Path(root)
    receipt=json.loads((root/"edition.json").read_bytes())
    if receipt.get("hub_revision")==revision:
        return
    archive=hub_archive(revision,now)
    season,gw,deadline=edition(archive["bootstrap"],archive["fixtures"],now)
    if (season,gw,deadline.isoformat())!=(receipt["season"],receipt["gameweek"],receipt["deadline"]):
        raise ValueError("Master archive moved to a different edition during Day 2 setup")
    updated=merge_live_updates(archive["bootstrap"],json.loads((root/"live_updates.json").read_bytes()))
    write_json_atomic(root/"bootstrap.json",updated)
    write_json_atomic(root/"fixtures.json",archive["fixtures"])
    receipt.update(hub_revision=revision,hub_archive_sha256=archive["manifest"]["sha256"],
                   hub_source_snapshot_at=archive["manifest"]["source_snapshot_at"])
    write_json_atomic(root/"edition.json",receipt)


def verify(raw, digest):
    actual = hashlib.sha256(raw).hexdigest() if len(digest) == 64 else hashlib.sha1(
        f"blob {len(raw)}\0".encode() + raw
    ).hexdigest()
    if actual != digest:
        raise ValueError("Pinned Day 2 input integrity check failed")
    return raw


def stage_profile(root):
    """Authenticate the local private source before writing any notebook files."""
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    key = base64.b64decode(os.environ["DAY2_PROFILE_KEY"], validate=True)
    blob = Path(__file__).with_name("profile.enc").read_bytes()
    files = json.loads(gzip.decompress(AESGCM(key).decrypt(blob[:12], blob[12:], b"day2-v1")))

    def store(path, digest):
        raw = verify(base64.b64decode(files[path], validate=True), digest)
        dst = root / path
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_bytes(raw)

    for path, (_, digest) in PINS.items():
        store(path, digest)
    manifest = json.loads((root / PROFILE / "fonts.json").read_bytes())["fonts"]
    for font in manifest:
        if font["family"] in FONTS:
            store(PROFILE + "/fonts/" + font["file"], font["git_blob"])
    font_faces(root)


def speech(root, visual_type=None):
    return {"voice": VOICE, **(INTRO_PROFILE if visual_type == "intro" else BODY)}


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


def stage_run(root):
    def official(name):
        return get_json("https://fantasy.premierleague.com/api/" + name)
    root = root.resolve()
    if root.exists():
        raise RuntimeError("Day 2 requires a new private input directory")
    with tempfile.TemporaryDirectory(dir=root.parent, prefix=".day2-input-") as tmp:
        stage = Path(tmp) / "snapshot"
        stage.mkdir()
        stage_profile(stage)
        revision=hub_revision()
        archive=hub_archive(revision)
        updates=live_updates(official("bootstrap-static/"))
        now = datetime.now(timezone.utc)
        bootstrap=merge_live_updates(archive["bootstrap"],updates)
        fixtures=archive["fixtures"]
        season, gw, deadline = edition(bootstrap, fixtures, now)
        receipt = {"season": season, "gameweek": gw, "deadline": deadline.isoformat(),
                   "captured_at": now.isoformat(), "design": DESIGN, "voice": VOICE,
                   "observations": "MY-FPL-DATA; live FPL price, availability and transfers only",
                   "forecast": "Verified MY-FPL-DATA master V3 and team forecast",
                   "fixtures": "MY-FPL-DATA",
                   "hub_revision":revision,"hub_archive_sha256":archive["manifest"]["sha256"],
                   "hub_source_snapshot_at":archive["manifest"]["source_snapshot_at"]}
        write_json_atomic(stage / "edition.json", receipt)
        write_json_atomic(stage / "live_updates.json", updates)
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
    stage_run(args.directory)
