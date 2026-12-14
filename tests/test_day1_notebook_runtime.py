from pathlib import Path
import re
import unittest

from vortex.day1_notebook_runtime import (
    BROWSER_SESSION,
    LEGACY_SESSION,
    patch_day1_fpl_session,
    patch_day1_review_capture,
    REVIEW_CAPTURE_PATCHES,
)

ROOT = Path(__file__).resolve().parents[1]


class Day1NotebookRuntimeTests(unittest.TestCase):
    def test_protected_notebook_contains_one_patchable_fpl_session(self):
        path = ROOT / "1_final_day1.py"
        original = path.read_text(encoding="utf-8")
        self.assertEqual(original.count(LEGACY_SESSION), 1)
        patched = patch_day1_fpl_session(original)
        self.assertNotIn(LEGACY_SESSION, patched)
        self.assertEqual(patched.count(BROWSER_SESSION), 1)
        marker = re.compile(
            r"(?m)(?=^# ={20,}\n# [^\n]*\bCELL\s+\d+[A-Za-z]?\b[^\n]*\n)"
        )
        cells = [part for part in marker.split(original) if part.strip()]
        self.assertEqual(
            len(cells), 33,
            "Runtime patch must not alter the protected 33-cell source file",
        )
        self.assertEqual(path.read_text(encoding="utf-8"), original)

    def test_patch_is_idempotent(self):
        once = patch_day1_fpl_session("before\n" + LEGACY_SESSION + "\nafter")
        self.assertEqual(patch_day1_fpl_session(once), once)
        self.assertIn("from vortex.day1_preflight import FPL_REQUEST_HEADERS", once)

    def test_missing_or_ambiguous_legacy_session_fails_closed(self):
        with self.assertRaisesRegex(RuntimeError, "found 0"):
            patch_day1_fpl_session("no FPL session")
        with self.assertRaisesRegex(RuntimeError, "found 2"):
            patch_day1_fpl_session(LEGACY_SESSION + "\n" + LEGACY_SESSION)

    def test_production_workflow_applies_the_runtime_patch(self):
        workflow = (ROOT / ".github" / "workflows" / "day-1.yml").read_text(encoding="utf-8")
        self.assertIn("patch_day1_fpl_session(source)", workflow)
        self.assertIn("SOURCE_SHA256", workflow)
    def test_review_capture_patch_is_scoped_and_preserves_the_real_hash_gate(self):
        original = (ROOT / "1_final_day1.py").read_text(encoding="utf-8")
        patched = patch_day1_review_capture(original)
        self.assertEqual(patch_day1_review_capture(patched), patched)
        self.assertEqual(patched.count("GW Review final three-second hold is not visually stable."), 1)
        self.assertEqual(patched.count("if len(set(final_hashes)) != 1:"), 1)
        for before, after in REVIEW_CAPTURE_PATCHES:
            self.assertEqual(original.count(before), 1)
            self.assertNotIn(before, patched)
            self.assertEqual(patched.count(after), 1)
        self.assertEqual((ROOT / "1_final_day1.py").read_text(encoding="utf-8"), original)

    def test_review_capture_patch_refuses_unexpected_source(self):
        with self.assertRaisesRegex(RuntimeError, "source contract changed"):
            patch_day1_review_capture("unexpected renderer")

    def test_production_applies_review_capture_patch(self):
        workflow = (ROOT / ".github" / "workflows" / "day-1.yml").read_text(encoding="utf-8")
        self.assertIn("source = patch_day1_review_capture(source)", workflow)


if __name__ == "__main__":
    unittest.main()
