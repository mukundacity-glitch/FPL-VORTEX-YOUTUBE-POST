from __future__ import annotations

import base64
import hashlib
import json
from pathlib import Path
import unittest
from urllib.error import URLError

from vortex import day1_master_readiness as gate

REV = "a" * 40


def api(catalog, *, tamper=False):
    raw = json.dumps(catalog).encode()
    digest = hashlib.sha1(f"blob {len(raw)}\0".encode() + raw).hexdigest()
    paths = []

    def read(path, token):
        paths.append(path)
        assert token == "fixture-token"
        if path == "/branches/main":
            return {"commit": {"sha": REV}}
        return {"path": gate.CATALOG, "encoding": "base64",
                "content": base64.b64encode(raw).decode(),
                "sha": "b" * 40 if tamper else digest}
    return read, paths


class Day1ReleaseHold(unittest.TestCase):
    def setUp(self):
        self.catalog = {"version": 1, "repository": gate.REPO,
                        "selected_v3": "not_released_by_this_contract",
                        "production_workflows_changed": False}

    def test_only_verified_pinned_catalog_is_inspected(self):
        lookup, paths = api(self.catalog)
        self.assertEqual(gate.readiness("fixture-token", read=lookup),
                         ("MASTER_NOT_RELEASED", REV))
        self.assertEqual(paths, ["/branches/main", f"/contents/{gate.CATALOG}?ref={REV}"])

    def test_payload_and_repository_mismatch_are_rejected(self):
        for lookup, _ in (api(self.catalog, tamper=True), api(dict(self.catalog, repository="other/data"))):
            self.assertEqual(gate.readiness("fixture-token", read=lookup),
                             ("MASTER_CONTRACT_INVALID", None))

    def test_no_legacy_run_if_catalog_later_claims_approval(self):
        lookup, _ = api(dict(self.catalog, selected_v3="approved", production_workflows_changed=True))
        self.assertEqual(gate.readiness("fixture-token", read=lookup),
                         ("DAY1_CONSUMER_NOT_VERIFIED", REV))

    def test_no_token_or_private_network_error_has_safe_category(self):
        def unavailable(*_):
            raise URLError("private path and access detail")
        self.assertEqual(gate.readiness("", read=unavailable), ("MASTER_READ_UNAVAILABLE", None))
        self.assertEqual(gate.readiness("fixture-token", read=unavailable), ("MASTER_READ_UNAVAILABLE", None))

    def test_active_workflow_has_no_legacy_forecast_execution(self):
        root = Path(__file__).resolve().parents[1]
        workflow = (root / ".github/workflows/day-1.yml").read_text()
        manual = workflow.split("\n  foundation-runtime:\n", 1)[0]
        run = manual.split("\n  run-day-1:\n", 1)[1]
        self.assertIn("needs: fpl-preflight", run)
        self.assertIn("Require verified MY-FPL-DATA before Day 1 forecasts", run)
        self.assertIn("python -m vortex.day1_master_readiness", run)
        self.assertNotIn("/dispatches", manual)
        self.assertNotIn("FPL_DATA_REFRESH_TOKEN", manual)
        self.assertIn("python -m vortex.day1_master_helper", run)
        self.assertIn("persist-credentials: false", run)
        self.assertIn("repository: mukundacity-glitch/MY-FPL-DATA", run)
        for prohibited in ("Clone Day 1 FPL Core data", "Execute Day 1 cells",
                           "python -m vortex.day1_value_render", "SOURCE_FILE:",
                           "python -m vortex.youtube_private_upload", "ODDS_API_KEY:",
                           "GOOGLE_OAUTH_", "YOUTUBE_CLIENT_SECRET"):
            self.assertNotIn(prohibited, manual)
        self.assertNotIn("continue-on-error", run)
        self.assertNotIn("upload-artifact", run)


if __name__ == "__main__":
    unittest.main()
