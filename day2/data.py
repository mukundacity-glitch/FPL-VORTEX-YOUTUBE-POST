"""Stage 2: fetch, validate and record the Day 2 inputs."""
import gzip
import hashlib
import json
import logging
import time
from datetime import datetime, timezone
from pathlib import Path

import requests

API = "https://fantasy.premierleague.com/api/"
REPO = "https://raw.githubusercontent.com/mukundacity-glitch/MY-FPL-DATA/main/independent_data/archive/"
CONTRACT = Path(__file__).resolve().parents[1] / "contracts" / "fpl_schema.json"
MAX_AGE = 28800
log = logging.getLogger("day2.data")


class DataError(RuntimeError):
    pass


def get(url, session=requests, tries=5, sleep=time.sleep):
    """GET bytes, backing off on timeouts, 429 and 5xx."""
    for attempt in range(tries):
        try:
            r = session.get(url, timeout=30, headers={"User-Agent": "Mozilla/5.0"})
            if r.status_code != 429 and r.status_code < 500:
                r.raise_for_status()
                return r.content
            problem = f"HTTP {r.status_code}"
        except (requests.ConnectionError, requests.Timeout) as e:
            problem = type(e).__name__
        except requests.HTTPError as e:
            raise DataError(f"{url}: {e}") from e
        log.warning("%s: %s (try %d/%d)", url, problem, attempt + 1, tries)
        if attempt < tries - 1:
            sleep(2 ** attempt)
    raise DataError(f"{url}: {problem} after {tries} tries")


def check_contract(bootstrap, fixtures, contract=None):
    contract = contract or json.loads(CONTRACT.read_text())
    for name, fields in contract.items():
        rows = fixtures if name == "fixtures" else bootstrap.get(name.split(".")[1])
        if not rows:
            raise DataError(f"{name}: empty or missing")
        missing = sorted({f for row in rows for f in fields if f not in row})
        if missing:
            raise DataError(f"{name}: missing fields {missing}")


def finished_gameweeks(events):
    return [e["id"] for e in events if e["finished"]]


def validate(bootstrap, fixtures, history):
    check_contract(bootstrap, fixtures)
    teams = {t["id"] for t in bootstrap["teams"]}
    if len(teams) != 20:
        raise DataError(f"expected 20 teams, got {len(teams)}")
    ids = [e["id"] for e in bootstrap["elements"]]
    if len(ids) != len(set(ids)):
        raise DataError("duplicate player ids")
    if any({f["team_h"], f["team_a"]} - teams for f in fixtures):
        raise DataError("fixture with unknown team")
    absent = [g for g in finished_gameweeks(bootstrap["events"]) if not history.get(g)]
    if absent:
        raise DataError(f"history missing for GWs {absent}")


def load_repo(fetch=get, now=None):
    """Verified repo archive: checksum and age must both pass."""
    status = json.loads(fetch(REPO + "status.json"))
    blob = fetch(REPO + "latest.json.gz")
    if hashlib.sha256(blob).hexdigest() != status["sha256"]:
        raise DataError("repo archive checksum mismatch")
    made = datetime.fromisoformat(status["generated_at"])
    age = ((now or datetime.now(timezone.utc)) - made).total_seconds()
    if not status["complete"] or age > MAX_AGE:
        raise DataError(f"repo archive stale or incomplete (age {age:.0f}s)")
    return json.loads(gzip.decompress(blob)), status


def run(out, fetch=get, now=None):
    now = now or datetime.now(timezone.utc)
    bootstrap = json.loads(fetch(API + "bootstrap-static/"))
    fixtures = json.loads(fetch(API + "fixtures/"))
    check_contract(bootstrap, fixtures)
    history = {g: json.loads(fetch(f"{API}event/{g}/live/"))["elements"]
               for g in finished_gameweeks(bootstrap["events"])}
    validate(bootstrap, fixtures, history)
    archive, status = load_repo(fetch, now)
    upcoming = next((e["id"] for e in bootstrap["events"] if e["is_next"]), None)
    if upcoming and archive["model"]["targetGw"] != upcoming:
        raise DataError(f"repo forecast is GW{archive['model']['targetGw']}, API next is GW{upcoming}")
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    payload = {"bootstrap": bootstrap, "fixtures": fixtures, "history": history, "model": archive["model"]}
    files = {}
    for name, value in payload.items():
        raw = json.dumps(value, sort_keys=True).encode()
        (out / f"{name}.json").write_bytes(raw)
        files[name] = hashlib.sha256(raw).hexdigest()
    manifest = {"fetched_at": now.isoformat(), "next_gameweek": upcoming,
                "finished_gameweeks": sorted(history), "repo_commit": status["source_commit"],
                "repo_generated_at": status["generated_at"], "sha256": files}
    (out / "data_manifest.json").write_text(json.dumps(manifest, indent=1))
    return manifest


if __name__ == "__main__":
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    Path("day2/logs").mkdir(parents=True, exist_ok=True)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s",
                        handlers=[logging.StreamHandler(), logging.FileHandler(f"day2/logs/day2_{stamp}.log")])
    try:
        log.info("PASS %s", run("day2/out"))
    except DataError as e:
        log.error("FAIL %s", e)
        raise SystemExit(1)
