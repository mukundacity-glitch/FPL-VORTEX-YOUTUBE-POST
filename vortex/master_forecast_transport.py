"""Read one explicit MY-FPL-DATA Actions run without calculating forecasts."""
import hashlib
import io
import json
import re
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
from zipfile import ZipFile

API = "https://api.github.com/repos/mukundacity-glitch/MY-FPL-DATA"
WORKFLOW = ".github/workflows/live-math-forecast.yml"
MAX_ARCHIVE = 32 * 1024 * 1024
MAX_PAYLOAD = 128 * 1024 * 1024
MAX_JSON = 512 * 1024


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _object(raw):
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise ValueError("Duplicate JSON key in forecast")
            result[key] = value
        return result

    def nonfinite(_):
        raise ValueError("Nonfinite JSON number in forecast")

    return json.loads(raw, object_pairs_hook=pairs, parse_constant=nonfinite)


def _download_url(url):
    u = urlsplit(url)
    host = u.hostname or ""
    if (u.scheme != "https" or u.username or u.password or u.port not in (None, 443)
            or not (host == "results-receiver.actions.githubusercontent.com"
                    or host.endswith(".blob.core.windows.net")
                    or host.endswith(".actions.githubusercontent.com"))):
        raise ValueError("Unexpected GitHub artifact storage origin")
    return url


def _get(opener, url, *, token=None, limit=MAX_JSON, redirect=False):
    headers = {"User-Agent": "FPL-Vortex-edition-reader"}
    if token:
        if urlsplit(url).netloc != "api.github.com":
            raise ValueError("Credential may only be used with GitHub API")
        headers.update(Authorization=f"Bearer {token}", Accept="application/vnd.github+json")
    try:
        with opener.open(Request(url, headers=headers), timeout=45) as response:
            if redirect:
                raise ValueError("Expected a GitHub artifact storage redirect")
            data = response.read(limit + 1)
            if len(data) > limit:
                raise ValueError("GitHub response exceeds the allowed size")
            return data
    except HTTPError as error:
        with error:
            if redirect and error.code == 302 and error.headers.get("Location"):
                return _download_url(error.headers["Location"])
            raise ValueError(f"GitHub forecast request failed (HTTP {error.code})") from None


def acquire_edition(run_id, approved_commit, token, *, opener=None, draft_preview=False):
    """Return verified archive bytes, plus immutable run/artifact evidence.

    This proves provenance and integrity, not recency or fitness for a show.
    Pass the archive into the consumer admission check before use.
    """
    if type(run_id) is not int or run_id <= 0:
        raise ValueError("A positive MY-FPL-DATA run ID is required")
    if not isinstance(approved_commit, str) or not re.fullmatch("[a-f0-9]{40}", approved_commit):
        raise ValueError("An approved immutable MY-FPL-DATA commit is required")
    if not token:
        raise ValueError("A MY-FPL-DATA Actions read credential is required")
    opener = opener or build_opener(_NoRedirect())
    run_url = f"{API}/actions/runs/{run_id}"
    run = _object(_get(opener, run_url, token=token))
    actual = tuple(run.get(k) for k in ("id", "head_branch", "head_sha", "status", "conclusion"))
    branch = "engine/day1-value-board-101" if draft_preview and actual[1] == "engine/day1-value-board-101" else "main"
    if actual != (run_id, branch, approved_commit, "completed", "success") or run.get("path", "").split("@")[0] != WORKFLOW:
        raise ValueError("Run is not a successful approved MY-FPL-DATA forecast")
    listing = _object(_get(opener, run_url + "/artifacts?per_page=100", token=token))
    items = listing["artifacts"]
    if listing["total_count"] != len(items):
        raise ValueError("Incomplete artifact listing")
    matches = [a for a in items if a.get("name") == "vortex-forecast-edition" and a.get("expired") is False]
    if len(matches) != 1:
        raise ValueError("Expected one nonexpired forecast artifact")
    artifact = matches[0]
    aid, size, digest = (artifact.get(k) for k in ("id", "size_in_bytes", "digest"))
    if type(aid) is not int or aid <= 0 or type(size) is not int or not 0 < size <= MAX_ARCHIVE:
        raise ValueError("Invalid forecast archive identity or size")
    if not isinstance(digest, str) or not re.fullmatch("sha256:[a-f0-9]{64}", digest):
        raise ValueError("GitHub did not supply a verifiable archive digest")
    url = _get(opener, f"{API}/actions/artifacts/{aid}/zip", token=token, redirect=True)
    archive = _get(opener, url, limit=MAX_ARCHIVE)
    if len(archive) != size or hashlib.sha256(archive).hexdigest() != digest[7:]:
        raise ValueError("GitHub forecast artifact byte integrity mismatch")
    with ZipFile(io.BytesIO(archive)) as zf:
        if sorted(zf.namelist()) != ["current-predictions.json", "receipt.json"]:
            raise ValueError("Unexpected forecast artifact members")
        if zf.getinfo("receipt.json").file_size > MAX_JSON or zf.getinfo("current-predictions.json").file_size > MAX_PAYLOAD:
            raise ValueError("Forecast artifact expands beyond allowed limits")
        receipt = _object(zf.read("receipt.json"))
        payload = zf.read("current-predictions.json")
    if (receipt.get("engine_commit") != approved_commit or receipt.get("run_id") != str(run_id)
            or receipt.get("run_attempt") != str(run.get("run_attempt"))
            or receipt.get("forecast_sha256") != hashlib.sha256(payload).hexdigest()):
        raise ValueError("Forecast receipt is not bound to this run attempt")
    _object(payload)
    return archive, {"run_id": run_id, "artifact_id": aid, "commit": approved_commit,
                     "forecast_sha256": receipt["forecast_sha256"]}


def reconcile_official(doc, bootstrap, fixtures, *, season, target_gameweek):
    """Check caller's current FPL edition without overriding master numbers."""
    from datetime import datetime

    def stamp(value):
        result = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if result.tzinfo is None:
            raise ValueError("Fixture timestamp has no timezone")
        return result

    def index(records, key, convert):
        result = {}
        for row in records:
            ident = row[key]
            if type(ident) is not int or ident <= 0 or ident in result:
                raise ValueError("Invalid or duplicate official/forecast identity")
            result[ident] = convert(row)
        return result

    m = doc["metadata"]
    if (season, target_gameweek) != (m["season"], m["start_gameweek"]):
        raise ValueError("Official and forecast season/gameweek differ")
    events = index(bootstrap["events"], "id", lambda r: stamp(r["deadline_time"]))
    if events.get(target_gameweek) != stamp(m["target_deadline"]):
        raise ValueError("Official and forecast deadlines differ")

    pos = {"GK": 1, "DEF": 2, "MID": 3, "FWD": 4}
    official_players = index(bootstrap["elements"], "id", lambda r: (r["code"], r["team"], r["element_type"]))
    edition_players = index(doc["roster"], "player_id", lambda r: (r["player_code"], r["team_id"], pos[r["position"]]))
    if official_players != edition_players:
        raise ValueError("Official and forecast player rosters differ")

    schedule = index((f for f in fixtures if type(f.get("event")) is int
                      and target_gameweek <= f["event"] <= m["through_gameweek"] and f.get("kickoff_time")),
                     "id", lambda f: (f["event"], f["team_h"], f["team_a"], stamp(f["kickoff_time"])))
    forecast = index(doc["tables"]["team_fixture"], "fixture_id",
                     lambda f: (f["gameweek"], f["home_team_id"], f["away_team_id"], stamp(f["kickoff_time"])))
    if not schedule or schedule != forecast:
        raise ValueError("Official and forecast fixture schedules differ")
