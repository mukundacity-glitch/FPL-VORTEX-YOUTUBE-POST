"""Download only necessary historical CSV observations at one immutable commit."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from time import sleep
from urllib.error import HTTPError
from urllib.parse import quote
from urllib.request import Request, urlopen

SOURCE = "https://github.com/olbauday/FPL-Core-Insights"
HEAD = "https://api.github.com/repos/olbauday/FPL-Core-Insights/git/ref/heads/main"
RAW = "https://raw.githubusercontent.com/olbauday/FPL-Core-Insights/"


def read_url(url):
    req = Request(url, headers={"User-Agent": "FPL Vortex historical observations"})
    for attempt in range(3):
        try:
            with urlopen(req, timeout=25) as res:
                if res.geturl() != url:
                    raise ValueError("Unexpected historical source redirect")
                raw = res.read(12_000_001)
            break
        except HTTPError as exc:
            if attempt == 2 or exc.code not in (500, 502, 503, 504):
                raise
            sleep(2**attempt)
    if not raw or len(raw) > 12_000_000:
        raise ValueError("Empty or oversized historical source")
    return raw


def source_revision(load=read_url):
    try:
        revision = json.loads(load(HEAD))["object"]["sha"]
    except HTTPError as error:
        if error.code not in (403, 429):
            raise
        # Resolve the same public branch via Git when the REST quota is spent.
        # The data downloader still pins every file to a validated immutable SHA.
        import subprocess
        result = subprocess.run(
            ["git", "ls-remote", "--exit-code", SOURCE, "refs/heads/main"],
            capture_output=True, text=True, check=True, timeout=30)
        revision, ref = result.stdout.split()
        if ref != "refs/heads/main":
            raise ValueError("Unexpected FPL Core branch")
    return validate_revision(revision)


def validate_revision(revision):
    if not isinstance(revision, str) or not re.fullmatch(r"[0-9a-f]{40}", revision):
        raise ValueError("Invalid source commit")
    return revision


def required_paths(season, settled):
    if not re.fullmatch(r"20[0-9]{2}-[0-9]{2}", season):
        raise ValueError("Invalid season")
    year = int(season[:4])
    if int(season[-2:]) != (year + 1) % 100:
        raise ValueError("Invalid season sequence")
    settled = list(settled)
    if not settled or any(type(g) is not int or not 1 <= g <= 38 for g in settled):
        raise ValueError("Invalid settled gameweeks")
    if sorted(set(settled)) != settled:
        raise ValueError("Duplicate or unsorted gameweeks")
    now = f"data/{year}-{year+1}"
    prior = f"data/{year-1}-{year}"
    return [f"{now}/players.csv", f"{prior}/teams.csv"] + [
        f"{now}/By Gameweek/GW{g}/{name}.csv" for g in settled
        for name in ("matches", "playermatchstats", "shots")] + [
        f"{prior}/By Tournament/Premier League/GW{g}/matches.csv"
        for g in range(1,39)]


def acquire(root, *, season, settled, load=read_url, revision=None):
    """Persist one pinned revision, verify hashes, never execute provider code."""
    paths = required_paths(season, settled)
    revision = source_revision(load) if revision is None else validate_revision(revision)
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    target = root / (revision + "-" + season + "-" + sha256(
        "\n".join(paths).encode()).hexdigest()[:12])

    def verify(folder):
        manifest = json.loads((folder/"manifest.json").read_bytes())
        if (manifest["source"] != SOURCE or manifest["revision"] != revision
                or set(manifest["sha256"]) != set(paths)):
            raise ValueError("Historical cache identity mismatch")
        for p in paths:
            if sha256((folder/p).read_bytes()).hexdigest() != manifest["sha256"][p]:
                raise ValueError("Historical cache hash mismatch: " + p)
        return manifest

    if target.exists():
        return target, verify(target)

    with TemporaryDirectory(dir=root) as tmp:
        stage = Path(tmp)/"observations"
        stage.mkdir()

        def fetch(path):
            raw = load(RAW + revision + "/" + quote(path, safe="/"))
            if not raw or len(raw) > 12_000_000 or b"\x00" in raw:
                raise ValueError("Invalid historical CSV: " + path)
            raw.decode("utf-8-sig")
            if b"," not in raw.splitlines()[0]:
                raise ValueError("Missing CSV header: " + path)
            dest = stage/path
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(raw)
            return path, sha256(raw).hexdigest()

        with ThreadPoolExecutor(max_workers=4) as pool:
            hashes = dict(pool.map(fetch, paths))
        manifest = dict(source=SOURCE, revision=revision, sha256=hashes)
        (stage/"manifest.json").write_text(json.dumps(manifest, sort_keys=True))
        verify(stage)
        stage.rename(target)
    return target, verify(target)
