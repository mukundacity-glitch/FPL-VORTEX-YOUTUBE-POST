import copy
import hashlib
import io
import json
import unittest
from urllib.error import HTTPError
from zipfile import ZipFile

from vortex import master_forecast_transport as t

RUN = 123
BASE = f"{t.API}/actions/runs/{RUN}"
PIN = "a" * 40
STORAGE = "https://forecast.blob.core.windows.net/file?sas=private"
ZIP_URL = f"{t.API}/actions/artifacts/44/zip"
STAMP = "2026-12-12T13:30:00Z"
KICKOFF = "2026-12-12T15:00:00Z"


class MockGitHub:
    def __init__(self):
        payload = b'{"tables":{}}'
        buf = io.BytesIO()
        with ZipFile(buf, "w") as z:
            z.writestr("current-predictions.json", payload)
            z.writestr("receipt.json", json.dumps(dict(run_id=str(RUN), run_attempt="1",
                       engine_commit=PIN, forecast_sha256=hashlib.sha256(payload).hexdigest())))
        self.content = buf.getvalue()
        self.run = dict(id=RUN, head_branch="main", head_sha=PIN, status="completed",
                        conclusion="success", path=t.WORKFLOW, run_attempt=1)
        self.artifact = dict(id=44, size_in_bytes=len(self.content), name="vortex-forecast-edition",
                             expired=False, digest="sha256:" + hashlib.sha256(self.content).hexdigest())
        self.location = STORAGE
        self.requests = []

    def open(self, req, timeout):
        url, auth = req.full_url, req.get_header("Authorization")
        self.requests.append((url, auth))
        if url == BASE:
            return io.BytesIO(json.dumps(self.run).encode())
        if url == BASE + "/artifacts?per_page=100":
            return io.BytesIO(json.dumps(dict(total_count=1, artifacts=[self.artifact])).encode())
        if url == ZIP_URL:
            raise HTTPError(url, 302, "Found", {"Location": self.location}, io.BytesIO())
        if url == STORAGE:
            if auth:
                raise AssertionError("Credential leaked to storage")
            return io.BytesIO(self.content)
        raise AssertionError("Unexpected HTTP target")


class TestTransport(unittest.TestCase):
    def setUp(self):
        self.api = MockGitHub()

    def acquire(self):
        return t.acquire_edition(RUN, PIN, "example-token", opener=self.api)

    def test_exact_edition(self):
        archive, evidence = self.acquire()
        self.assertEqual(archive, self.api.content)
        self.assertEqual(evidence["artifact_id"], 44)
        self.assertEqual(self.api.requests[-1], (STORAGE, None))

    def test_run_from_wrong_branch(self):
        self.api.run["head_branch"] = "draft"
        with self.assertRaisesRegex(ValueError, "approved"):
            self.acquire()
        self.assertEqual(len(self.api.requests), 1)

    def test_run_attempt_does_not_match(self):
        self.api.run["run_attempt"] = 2
        with self.assertRaisesRegex(ValueError, "run attempt"):
            self.acquire()

    def test_corrupted_network_download(self):
        self.api.content = b"0" + self.api.content[1:]
        with self.assertRaisesRegex(ValueError, "byte integrity"):
            self.acquire()

    def test_host_escape(self):
        self.api.location = "https://forecast.blob.core.windows.net.evil.example/zip"
        with self.assertRaisesRegex(ValueError, "storage origin"):
            self.acquire()
        self.assertEqual(len(self.api.requests), 3)

    def test_missing_archive_digest(self):
        self.api.artifact["digest"] = None
        with self.assertRaisesRegex(ValueError, "digest"):
            self.acquire()

    def test_duplicate_json_fields_and_nonfinite(self):
        for raw in (b'{"a":0,"a":1}', b'{"a":NaN}'):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                t._object(raw)


class TestReconcile(unittest.TestCase):
    def setUp(self):
        self.doc = dict(metadata=dict(season="2026-27", start_gameweek=15, through_gameweek=38,
                                     target_deadline=STAMP),
                        roster=[dict(player_id=3, player_code=103, team_id=1, position="DEF")],
                        tables=dict(team_fixture=[dict(fixture_id=11, gameweek=15, home_team_id=1,
                                                       away_team_id=2, kickoff_time=KICKOFF)]))
        self.bootstrap = dict(events=[dict(id=15, deadline_time=STAMP)],
                              elements=[dict(id=3, code=103, team=1, element_type=2)])
        self.fixtures = [dict(id=11, event=15, team_h=1, team_a=2, kickoff_time=KICKOFF)]

    def check(self):
        t.reconcile_official(self.doc, self.bootstrap, self.fixtures, season="2026-27", target_gameweek=15)

    def test_parity_and_no_mutation(self):
        reference = copy.deepcopy(self.doc)
        self.fixtures[0]["kickoff_time"] = "2026-12-12T10:00:00-05:00"
        self.check()
        self.assertEqual(reference, self.doc)

    def test_reschedule(self):
        self.fixtures[0]["event"] = 16
        with self.assertRaisesRegex(ValueError, "schedules differ"):
            self.check()

    def test_roster_change(self):
        self.bootstrap["elements"][0]["team"] = 2
        with self.assertRaisesRegex(ValueError, "rosters differ"):
            self.check()

    def test_duplicate_fixture(self):
        self.fixtures *= 2
        with self.assertRaisesRegex(ValueError, "duplicate"):
            self.check()


if __name__ == "__main__":
    unittest.main()
