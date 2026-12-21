import gzip
import hashlib
import json
from datetime import datetime, timedelta, timezone

import pytest
import requests

from day2 import data

NOW = datetime(2000, 1, 1, tzinfo=timezone.utc)


def sample():
    """Synthetic minimal season: GW1 finished, GW2 next."""
    player = dict.fromkeys(json.loads(data.CONTRACT.read_text())["bootstrap.elements"], 0) | {"id": 1}
    boot = {"teams": [{"id": i, "name": "x", "short_name": "x"} for i in range(1, 21)],
            "events": [{"id": g, "finished": g == 1, "is_current": g == 1, "is_next": g == 2,
                        "deadline_time": "x"} for g in (1, 2)],
            "elements": [player]}
    fixtures = [{"id": 1, "event": None, "team_h": 1, "team_a": 2, "finished": False, "kickoff_time": None}]
    return boot, fixtures


def fake(boot, fixtures, target=2, age=0, digest=None):
    blob = gzip.compress(json.dumps({"model": {"targetGw": target}}).encode())
    status = {"sha256": digest or hashlib.sha256(blob).hexdigest(), "complete": True,
              "source_commit": "c", "generated_at": (NOW - timedelta(seconds=age)).isoformat()}
    routes = {"bootstrap-static/": boot, "fixtures/": fixtures,
              "event/1/live/": {"elements": [{"id": 1}]}, "status.json": status}

    def fetch(url):
        if url.endswith("latest.json.gz"):
            return blob
        key = url.removeprefix(data.API).removeprefix(data.REPO)
        return json.dumps(routes[key]).encode()
    return fetch


def test_run_writes_manifest(tmp_path):
    m = data.run(tmp_path, fake(*sample()), NOW)
    assert m["finished_gameweeks"] == [1] and m["next_gameweek"] == 2
    assert (tmp_path / "data_manifest.json").exists()


@pytest.mark.parametrize("kw,msg", [({"target": 3}, "forecast is GW3"), ({"age": 3601}, "stale"),
                                    ({"digest": "bad"}, "checksum")])
def test_bad_repo_data_stops(tmp_path, kw, msg):
    with pytest.raises(data.DataError, match=msg):
        data.run(tmp_path, fake(*sample(), **kw), NOW)


def test_missing_field_is_named():
    boot, fixtures = sample()
    del boot["elements"][0]["transfers_in_event"]
    with pytest.raises(data.DataError, match="transfers_in_event"):
        data.check_contract(boot, fixtures)


@pytest.mark.parametrize("breaker,msg", [
    (lambda b, f, h: b["teams"].pop(), "20 teams"),
    (lambda b, f, h: b["elements"].append(b["elements"][0]), "duplicate"),
    (lambda b, f, h: f[0].update(team_a=99), "unknown team"),
    (lambda b, f, h: h.clear(), "history missing"),
    (lambda b, f, h: f.clear(), "empty or missing")])
def test_validation(breaker, msg):
    boot, fixtures = sample()
    history = {1: [1]}
    breaker(boot, fixtures, history)
    with pytest.raises(data.DataError, match=msg):
        data.validate(boot, fixtures, history)


class Session:
    def __init__(self, *codes):
        self.codes = list(codes)

    def get(self, *a, **k):
        code = self.codes.pop(0)
        if code is None:
            raise requests.Timeout()
        r = requests.Response()
        r.status_code, r._content = code, b"ok"
        return r


def test_retries_then_succeeds():
    waits = []
    assert data.get("u", Session(429, None, 503, 200), sleep=waits.append) == b"ok"
    assert waits == [1, 2, 4]


@pytest.mark.parametrize("codes", [(500, 500), (404,)])
def test_gives_up(codes):
    with pytest.raises(data.DataError):
        data.get("u", Session(*codes), tries=2, sleep=lambda _: None)
