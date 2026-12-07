"""Check that public Day 2 Actions cannot publish or expose partial production."""
from __future__ import annotations

import re
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github/workflows/day-2.yml"


class Day2PrivacyTests(unittest.TestCase):
    def test_private_commands_do_not_echo_stdout_stderr_or_annotations(self):
        for status in (0, 17):
            with self.subTest(status=status), tempfile.TemporaryDirectory() as tmp:
                result = subprocess.run(
                    ["bash", str(ROOT / "day2/run_private_step.sh"), "notebook",
                     "bash", "-c", 'echo "::group::private-data"; echo private-error >&2; exit "$1"',
                     "_", str(status)],
                    cwd=tmp,
                    capture_output=True, text=True, check=False,
                )
                self.assertEqual(result.returncode, status)
                self.assertNotIn("private-data", result.stdout + result.stderr)
                self.assertNotIn("private-error", result.stdout + result.stderr)
                self.assertNotIn("::group::", result.stdout + result.stderr)
                self.assertIn("PASS" if status == 0 else "exit code 17", result.stdout)
                self.assertEqual(list(Path(tmp).iterdir()), [])

    def test_private_metadata_check_accepts_stdin_without_echoing_it(self):
        result = subprocess.run(
            ["bash", str(ROOT / "day2/run_private_step.sh"), "metadata-qa",
             "bash", "-c", 'read -r proof; test "$proof" = private-report; echo "$proof"'],
            input="private-report\n", capture_output=True, text=True, check=False,
        )
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "[DAY 2] metadata-qa: PASS\n")
        self.assertEqual(result.stderr, "")

    def test_drive_publish_is_success_only_and_comes_after_private_verification(self):
        source = WORKFLOW.read_text(encoding="utf-8")
        self.assertRegex(
            source,
            r"- name: Publish Day 2 outputs to Google Drive\n"
            r"        id: drive_publish\n        if: success\(\)\n"
            r"        shell: bash\n"
            r"        run: bash day2/run_private_step\.sh drive-publish python -m day2\.drive_io publish\n",
        )
        self.assertEqual(source.count("python -m day2.drive_io publish"), 1)
        self.assertLess(source.index("Require a new verified Private YouTube video"),
                        source.index("Publish Day 2 outputs to Google Drive"))

    def test_public_run_has_status_summary_but_no_private_artifacts_or_raw_logs(self):
        source = WORKFLOW.read_text(encoding="utf-8")
        self.assertNotIn("actions/upload-artifact", source)
        self.assertNotIn("| tee", source)
        for stage, command in (
            ("notebook", "day2.run_notebook"),
            ("media", "day2.media"),
            ("metadata", "day2.youtube build"),
            ("youtube", "day2.youtube upload"),
        ):
            with self.subTest(stage=stage):
                self.assertIn(f"bash day2/run_private_step.sh {stage} python -m {command}", source)
        self.assertNotRegex(source, r"print\([^\n]+video_id")
        summary = source.split("Summarize Day 2 production without private data", 1)[1].split(
            "  asset-recovery:", 1)[0]
        self.assertIn("if: always()", summary)
        self.assertIn("GITHUB_STEP_SUMMARY", summary)
        self.assertEqual(set(re.findall(r"steps\.(\w+)\.outcome", summary)),
                         {"notebook", "media", "metadata", "youtube", "youtube_verify", "drive_publish"})
        self.assertNotIn("DAY2_OUTPUT_ROOT", summary)
        self.assertNotIn("RUNNER_TEMP", summary)


if __name__ == "__main__":
    unittest.main()
