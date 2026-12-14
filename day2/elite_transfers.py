"""One observed transfer for Day 2, from official overall standings and transfer logs."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
from threading import Event, Lock
from time import monotonic
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener

BASE = "https://fantasy.premierleague.com/api/"
COHORT = 1000
WORKERS = 8
MIN_SPACING = 0.21
BUDGET = 310
MAX_BYTES = 512 * 1024


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def _utc(value):
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        raise ValueError("Unzoned FPL timestamp")
    return dt.astimezone(timezone.utc)


def _positive(value):
    return type(value) is int and value > 0


def _standings(payload):
    league = payload["league"]
    if (league["name"] != "Overall" or league["league_type"] != "s"
            or league["scoring"] != "c"):
        raise ValueError("Standings are not the official overall league")
    rows = payload["standings"]["results"]
    if not rows:
        raise ValueError("Empty overall standings")
    entries = [(r["rank_sort"], r["entry"]) for r in rows]
    if not all(_positive(rank) and _positive(entry) for rank, entry in entries):
        raise ValueError("Invalid overall standings identity")
    return entries


def _pairs(records, entry, gw, previous, deadline):
    if not isinstance(records, list):
        raise ValueError("Official transfers response is not a list")
    pairs = set()
    for record in records:
        if record["event"] != gw:
            continue
        if record.get("entry") != entry:
            raise ValueError("FPL transfer history entry mismatch")
        out_id, in_id = record["element_out"], record["element_in"]
        if not (_positive(out_id) and _positive(in_id)) or out_id == in_id:
            raise ValueError("Invalid official transfer")
        stamp = _utc(record["time"])
        if stamp > deadline or (previous is not None and stamp < previous):
            raise ValueError("Transfer outside the locked gameweek window")
        pairs.add((out_id, in_id))
    return pairs


def _reader():
    started = monotonic()
    mutex, stopped = Lock(), Event()
    next_request = started

    def send(path):
        nonlocal next_request
        with mutex:
            now = monotonic()
            if stopped.is_set() or max(now, next_request) >= started + BUDGET:
                raise TimeoutError("Top 1K transfer read budget exhausted")
            if stopped.wait(max(0, next_request - now)):
                raise TimeoutError("Top 1K read stopped")
            next_request = monotonic() + MIN_SPACING
        with build_opener(_NoRedirect()).open(Request(BASE + path, headers={
            "User-Agent": "FPL-Vortex-Day2", "Accept": "application/json",
        }), timeout=8) as response:
            raw = response.read(MAX_BYTES + 1)
        if len(raw) > MAX_BYTES:
            raise ValueError("Oversize official response")
        return json.loads(raw)

    def get(path):
        try:
            try:
                return send(path)
            except HTTPError as error:
                if error.code not in (500, 502, 503, 504):
                    raise  # No retry on rate limits or missing data.
            except (URLError, TimeoutError, ConnectionError):
                pass
            if stopped.wait(0.75):
                raise TimeoutError("Top 1K read stopped")
            return send(path)
        except (OSError, ValueError):
            stopped.set()
            raise

    return get


def latest(bootstrap, *, now=None, get=None, size=COHORT):
    """Use the current overall cohort and the latest passed FPL deadline, not pending plans."""
    now = now or datetime.now(timezone.utc)
    get = get or _reader()
    gw = None
    try:
        windows = sorted((e["id"], _utc(e["deadline_time"])) for e in bootstrap["events"]
                         if _positive(e.get("id")) and e.get("deadline_time"))
        locked = [(i, d) for i, d in windows if d <= now]
        if not locked:
            return {"state": "NO LOCKED GAMEWEEK"}
        gw, deadline = locked[-1]
        if gw <= 1:
            return {"state": "NO LOCKED TRANSFER ROUND", "gw": gw}
        previous = next(d for i, d in windows if i == gw - 1)
        current = [e["id"] for e in bootstrap["events"] if e.get("is_current") is True]
        if current != [gw]:
            return {"state": "FPL IS UPDATING", "gw": gw}

        page = lambda n: f"leagues-classic/314/standings/?page_standings={n}"
        members, first = [], None
        for n in range(1, (size + 49) // 50 + 1):
            block = _standings(get(page(n)))
            first = first or block
            members.extend(block)
        members = members[:size]
        if ([rank for rank, _ in members] != list(range(1, size + 1))
                or len({entry for _, entry in members}) != size
                or _standings(get(page(1))) != first):
            raise ValueError("Could not freeze a complete Top 1K cohort")
        tally = Counter()

        def transfers(entry):
            return _pairs(get(f"entry/{entry}/transfers/"), entry, gw, previous, deadline)

        ids = [entry for _, entry in members]
        with ThreadPoolExecutor(max_workers=WORKERS) as pool:
            for start in range(0, len(ids), 24):
                for pairs in pool.map(transfers, ids[start:start + 24]):
                    tally.update(pairs)
        if not tally:
            return {"state": "NO RECORDED TRANSFERS", "gw": gw}
        hits = max(tally.values())
        leaders = sorted(pair for pair, count in tally.items() if count == hits)
        names = {p["id"]: str(p.get("web_name") or p.get("second_name") or "")
                 for p in bootstrap["elements"]}
        out_id, in_id = leaders[0]
        if not names.get(out_id) or not names.get(in_id):
            raise ValueError("Cannot identify official transfer leader")
        return dict(state="OK", gw=gw, out=names[out_id], into=names[in_id],
                    managers=hits, cohort=size, tied=len(leaders) > 1,
                    observed=now.strftime("%d %b %H:%M UTC"))
    except (OSError, ValueError, TypeError, KeyError, StopIteration, AttributeError) as error:
        print("[DAY 2] Official Top 1K transfer not available:", type(error).__name__)
        return {"state": "VERIFIED DATA UNAVAILABLE", "gw": gw}


def copy(packet):
    if packet["state"] != "OK":
        return "TOP 1K TRANSFER: " + packet["state"], ""
    label = "JOINT-LEADING" if packet["tied"] else "LEADING"
    left, right = packet["out"], packet["into"]
    gw, count, size = packet["gw"], packet["managers"], packet["cohort"]
    return (f"{label} TOP 1K MOVE · GW{gw}: {left} → {right} · {count}/{size:,}",
            f"Among the current overall top one thousand, "
            f"{left} to {right} was {'a joint most common' if packet['tied'] else 'the most common'} "
            f"recorded transfer for locked Gameweek {gw}, made by {count} managers. ")
