import base64
import hashlib
import json
import unittest
from unittest.mock import patch

from vortex import day1_github_journal as m

NAME = "fpl-vortex-2026-2027-gw15-video-1-of-3-reviewed.json"
START = {"status": "upload_started", "at": "2026-12-09T16:00:00Z"}
END = {"status": "video_created", "video_id": "abcdefghijk", "at": "2026-12-09T16:00:01Z"}


class FakeGitHub:
    def __init__(self):
        self.files, self.writes = {}, []
        self.private = True
        self.bad_write_receipt = False
        self.race = False

    def __call__(self, method, path, payload=None, *, optional=False):
        if path == "":
            return {"full_name": m.REPOSITORY, "private": self.private}
        if path == "/branches/" + m.BRANCH:
            return {"name": m.BRANCH}
        location = path.split("?")[0].removeprefix("/contents/")
        if method == "GET":
            assert optional and path.endswith("?ref=" + m.BRANCH)
            return self.files.get(location)
        prior = self.files.get(location, {})
        assert payload["branch"] == m.BRANCH
        if self.race or payload.get("sha") != prior.get("sha"):
            raise RuntimeError("Day 1 private GitHub journal refused (PUT, HTTP 409)")
        raw = base64.b64decode(payload["content"])
        sha = hashlib.sha1(f"blob {len(raw)}\0".encode() + raw).hexdigest()
        value = {"path": location, "sha": sha, "content": payload["content"], "size": len(raw),
                 "type": "file", "encoding": "base64"}
        self.files[location] = value
        self.writes.append(payload)
        return {"content": {"path": location, "sha": "bad" if self.bad_write_receipt else sha}}


class JournalTests(unittest.TestCase):
    def setUp(self):
        self.api = FakeGitHub()

    def state(self, row=None):
        return m.journal(NAME, row, request=self.api)

    def test_intent_then_completion(self):
        self.assertIsNone(self.state())
        self.state(START)
        self.assertEqual(self.state(), START)
        self.state(END)
        self.assertEqual(self.state(), END)
        self.assertNotIn("sha", self.api.writes[0])
        self.assertIn("sha", self.api.writes[1])
        self.assertEqual(json.loads(base64.b64decode(self.api.writes[1]["content"])), END)

    def test_unknown_or_public_storage_is_blocked(self):
        self.api.private = False
        with self.assertRaisesRegex(RuntimeError, "exact private"):
            self.state(START)
        self.assertFalse(self.api.writes)

    def test_unresolved_prior_intent_is_not_replaced(self):
        self.state(START)
        with self.assertRaisesRegex(RuntimeError, "reconcile"):
            self.state(START)
        self.assertEqual(len(self.api.writes), 1)

    def test_conflicting_or_repeated_completion(self):
        self.state(START)
        self.state(END)
        self.state(END)
        with self.assertRaisesRegex(RuntimeError, "conflicts"):
            self.state(dict(END, video_id="abcdefghijl"))
        self.assertEqual(len(self.api.writes), 2)

    def test_missing_intent(self):
        with self.assertRaisesRegex(RuntimeError, "saved intent"):
            self.state(END)

    def test_corruption_is_not_treated_as_missing(self):
        self.state(START)
        self.api.files[m.DIRECTORY + "/" + NAME]["sha"] = "bad"
        with self.assertRaisesRegex(ValueError, "identity mismatch"):
            self.state()

    def test_lost_receipt_is_not_retried(self):
        self.api.bad_write_receipt = True
        with self.assertRaisesRegex(RuntimeError, "unverified"):
            self.state(START)
        self.assertEqual(self.state(), START)
        self.assertEqual(len(self.api.writes), 1)

    def test_concurrent_creation_is_not_retried(self):
        self.api.race = True
        with self.assertRaisesRegex(RuntimeError, "409"):
            self.state(START)
        self.assertFalse(self.api.writes)

    def test_traversal_and_invalid_input_refused(self):
        with self.assertRaisesRegex(ValueError, "filename"):
            m.journal("../bad.json", START, request=self.api)
        with self.assertRaisesRegex(ValueError, "timezone"):
            self.state(dict(START, at="2026-12-09T16:00:00"))

    @patch.dict("os.environ", {}, clear=True)
    def test_missing_credential_blocks(self):
        with self.assertRaisesRegex(RuntimeError, "authorization"):
            m.journal(NAME, START)

    def test_uploader_backend_dispatch_never_falls_back_to_drive(self):
        from vortex import youtube_private_upload as uploader
        with patch.object(m, "journal", return_value=START) as backend, \
                patch.object(uploader.subprocess, "run") as drive:
            self.assertEqual(uploader._upload_journal(m.REMOTE, NAME), START)
            backend.assert_called_once_with(NAME, None)
            with self.assertRaisesRegex(RuntimeError, "destination"):
                uploader._upload_journal("github:public-other/main", NAME)
            drive.assert_not_called()
