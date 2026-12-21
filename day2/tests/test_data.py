import gzip
import hashlib
import json
from datetime import datetime, timedelta, timezone

import pytest
import requests

from day2 import data


NOW = datetime(2026, 12, 21, tzinfo=timezone.utc)
REVISION = "b" * 40


def sample(age=0):
    ts = (NOW - timedelta(seconds=age)).isoformat()
    period = {"season": "2026–27", "gameweek": 1, "fixture_count": 1, "pending_fixture_ids": [],
              "provisional": False}
    doc = {
        "schema_version": 1, "generated_at": ts, "source_snapshot_at": ts,
        "source_repository": "olbauday/FPL-Core-Insights", "source_commit": "a" * 40,
        "through_gameweek": 1, "next_gameweek": 2, "period": period,
        "bootstrap": {
            "teams": [{"id": i} for i in range(1, 21)],
            "elements": [{"id": 21, "team": 1}],
            "events": [{"id": 1, "finished": True, "deadline_time": "2026-08-21T12:00:00Z"},
                       {"id": 2, "finished": False, "deadline_time": "2026-12-26T12:00:00Z"}],
        },
        "fixtures": [{"id": 50, "event": 1, "team_h": 1, "team_a": 2, "finished": True,
                      "team_h_score": 0, "team_a_score": 0}],
        "live": {"1": {"elements": [{"id": 21, "stats": {"total_points": 0}}]}},
        "timelines": [{"fixture_id": 50}],
        "model": {"targetGw": 2, "modelVersion": "not-an-approved-v6-release"},
    }
    status = {k: doc[k] for k in ("generated_at", "schema_version", "source_commit",
                                  "through_gameweek", "next_gameweek")}
    status |= {"complete": True, "review_complete": True, "pending_fixture_ids": [],
               "expected_fixtures": 1, "verified_fixtures": 1}
    return doc, status


def pack(doc, status):
    blob = gzip.compress(json.dumps(doc).encode())
    return {**status, "sha256": hashlib.sha256(blob).hexdigest()}, blob


def test_hub_only_pinned_and_does_not_emit_embedded_forecast(tmp_path):
    status, blob = pack(*sample())
    seen = []

    def fetch(url):
        seen.append(url)
        return blob if url.endswith(".gz") else json.dumps(status).encode()

    m = data.run(tmp_path, REVISION, fetch=fetch, now=NOW)
    assert seen == [f"{data.REPO}{REVISION}/independent_data/archive/{f}"
                    for f in ("status.json", "latest.json.gz")]
    assert m["finished_gameweeks"] == [1] and m["next_gameweek"] == 2
    assert m["embedded_forecast_admitted"] is False
    assert json.loads((tmp_path / "history.json").read_text())["1"][0]["stats"]["total_points"] == 0
    assert not (tmp_path / "model.json").exists()


@pytest.mark.parametrize("age", [3601, 28799, 28800])
def test_approved_freshness_window(age):
    s, blob = pack(*sample(age))
    data.validate_archive(s, blob, revision=REVISION, now=NOW)


@pytest.mark.parametrize("age", [28801, -1])
def test_freshness_rejects_old_or_future(age):
    s, blob = pack(*sample(age))
    with pytest.raises(data.DataError, match="stale or future-dated"):
        data.validate_archive(s, blob, revision=REVISION, now=NOW)


@pytest.mark.parametrize(("mutate", "error"), [
    (lambda d, s: s.update(complete=False), "incomplete"),
    (lambda d, s: s.update(source_commit="f" * 40), "provenance"),
    (lambda d, s: d.update(live={}), "history missing"),
    (lambda d, s: d.update(timelines=[]), "timelines"),
    (lambda d, s: d["fixtures"][0].update(team_h=25), "unknown team"),
    (lambda d, s: d["bootstrap"]["events"][1].update(deadline_time="2026-12-20T12:00:00Z"),
     "next deadline"),
    (lambda d, s: d["period"].update(season="2025–26"), "Season does not match"),
])
def test_archive_errors(mutate, error):
    d, s = sample()
    mutate(d, s)
    s, blob = pack(d, s)
    with pytest.raises(data.DataError, match=error):
        data.validate_archive(s, blob, revision=REVISION, now=NOW)


def test_rejects_digest_mismatch():
    s, blob = pack(*sample())
    with pytest.raises(data.DataError, match="checksum"):
        data.validate_archive(s, blob + b"x", revision=REVISION, now=NOW)


def test_rejects_mutable_hub_reference_before_fetch():
    with pytest.raises(data.DataError, match="immutable"):
        data.load_repo("main", fetch=lambda url: pytest.fail(url))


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


def test_provisional_round_is_not_presented_as_settled():
    d, s = sample()
    d["bootstrap"]["events"] = [
        d["bootstrap"]["events"][0],
        {"id": 2, "finished": False, "deadline_time": "2026-12-19T12:00:00Z"},
        {"id": 3, "finished": False, "deadline_time": "2026-12-26T12:00:00Z"},
    ]
    template = d["fixtures"][0]
    d["fixtures"] += [
        {**template, "event": 2, "id": 51},
        {**template, "event": 2, "id": 52, "finished": False, "finished_provisional": False,
         "team_h_score": None, "team_a_score": None, "kickoff_time": "2026-12-22T12:00:00Z"},
    ]
    d["timelines"].append({"fixture_id": 51})
    d["live"]["2"] = d["live"]["1"]
    d.update(through_gameweek=2, next_gameweek=3)
    d["period"].update(gameweek=2, fixture_count=2, pending_fixture_ids=[52], provisional=True)
    s.update(through_gameweek=2, next_gameweek=3, review_complete=False, verified_fixtures=2,
             expected_fixtures=2, pending_fixture_ids=[52])
    st, blob = pack(d,s)
    result = data.validate_archive(st,blob,revision=REVISION,now=NOW)
    assert list(result["history"]) == [1]
    assert result["manifest"]["next_gameweek"] == 3
    assert result["manifest"]["pending_fixture_ids"] == [52]
