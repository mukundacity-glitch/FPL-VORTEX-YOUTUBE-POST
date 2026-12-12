from __future__ import annotations

import json
import re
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

    def test_shared_narration_failures_are_actionable_and_safe(self):
        cases = (
            ("Ryan TTS failed after package-compatible setup and retries: trace PRIVATE",
             "voice service did not return usable audio"),
            ("Cell 18 exact-sync preflight found narration/animation drift: PRIVATE",
             "required narration and animation cues"),
            ("Cell 18 full-word preflight found narration problems: PRIVATE",
             "narration text did not pass"),
        )
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "safe.json"
            for message, public in cases:
                with self.subTest(public=public):
                    status = RuntimeStatus(path)
                    status.checkpoint("notebook_cell", 32)
                    status.fail(RuntimeError(message))
                    self.assertIn(public, public_summary(path))
                    self.assertNotIn("PRIVATE", path.read_text())

    def test_workflow_keeps_tracebacks_private_and_does_not_change_upload_gate(self):
        workflow = Path(".github/workflows/day-3.yml").read_text(encoding="utf-8")
        # The active workflow exports private previews only. If the notebook
        # step returns, also enforce its original error-handling contract.
        self.assertIn("permissions:\n  contents: read", workflow)
        self.assertNotIn("day3.publish", workflow)
        self.assertNotIn("YOUTUBE_", workflow)
        self.assertIn("python src/data/export_gw_payload.py --output gw_payload.json", workflow)
        self.assertNotRegex(workflow, r"(?i)(?:echo|print).*FPL_(?:SESSION_COOKIE|DATA_READ_TOKEN)")
        uploads = [step for step in re.split(r"(?m)^      - ", workflow)
                   if step.startswith("uses: actions/upload-artifact@")]
        self.assertTrue(uploads)
        for upload in uploads:
            self.assertIn("retention-days: 7", upload)
            self.assertNotRegex(upload, r"(?i)\.log|traceback|execution|\.env|\.ipynb|\.git/")
        for step in re.split(r"(?m)^      - ", workflow):
            if "day3.run_notebook" in step or "day3/run_notebook.py" in step:
                self.assertIn("--status-file", step)
                self.assertIn(">/dev/null 2>&1", step)
                self.assertIn('exit "$code"', step)
                self.assertNotIn("upload-artifact", step)
