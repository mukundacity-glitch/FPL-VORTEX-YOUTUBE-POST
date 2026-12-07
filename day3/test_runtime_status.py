from __future__ import annotations

import json
from pathlib import Path
import tempfile
import unittest

from day3.runtime_status import RuntimeStatus, public_summary


class SafeRuntimeStatusTests(unittest.TestCase):
    def test_wrapped_notebook_failure_reports_phase_without_message_or_path(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "safe.json"
            status = RuntimeStatus(path)
            status.checkpoint("notebook_cell", 6)
            try:
                try:
                    raise RuntimeError("FPL_CORE refresh is incomplete: /private/drive SECRET")
                except RuntimeError as error:
                    raise RuntimeError("outer private details") from error
            except RuntimeError as error:
                status.fail(error)
            self.assertEqual(public_summary(path),
                             "execute notebook (cell 6): required history unavailable or invalid.")
            self.assertNotIn("SECRET", path.read_text())
            self.assertNotIn("private", path.read_text())

    def test_interrupted_process_retains_latest_phase(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "safe.json"
            status = RuntimeStatus(path)
            status.checkpoint("official_snapshot")
            status.checkpoint("notebook_cell", 18)
            self.assertEqual(public_summary(path),
                             "execute notebook (cell 18): process stopped before reporting an error.")

    def test_rejects_raw_diagnostic_fields_and_untrusted_values(self):
        bad_payloads = (
            {"phase": "notebook_cell", "cell": 18, "kind": "other\n::error::secret"},
            {"phase": "notebook_cell", "cell": True, "kind": "other"},
            {"phase": ["prepare"], "cell": None, "kind": "other"},
            {"phase": "prepare", "cell": 0, "kind": "other"},
            {"phase": "prepare", "cell": None, "kind": "other", "log": "private"},
        )
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "safe.json"
            self.assertIn("No valid safe", public_summary(path))
            for v in bad_payloads:
                with self.subTest(v=v):
                    path.write_text(json.dumps(v))
                    self.assertIn("No valid safe", public_summary(path))

    def test_workflow_keeps_tracebacks_private_and_does_not_change_upload_gate(self):
        workflow = Path(".github/workflows/day-3.yml").read_text(encoding="utf-8")
        body = workflow.split("- name: Run final Day 3 notebook", 1)[1].split(
            "- name: Verify Day 3 render evidence", 1)[0]
        self.assertIn("--status-file", body)
        self.assertIn(">/dev/null 2>&1", body)
        self.assertIn("exit \"$code\"", body)
        self.assertNotIn("upload-artifact", body)
