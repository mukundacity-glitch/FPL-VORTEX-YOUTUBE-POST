"""Check that public Day 2 Actions cannot publish or expose partial production."""
from __future__ import annotations

from contextlib import redirect_stdout
import io
import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from day2 import diagnostic

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github/workflows/day-2.yml"


class Day2PrivacyTests(unittest.TestCase):
    def test_private_commands_do_not_echo_stdout_stderr_or_annotations(self):
        for status in (0, 17):
            with self.subTest(status=status), tempfile.TemporaryDirectory() as tmp:
                result = subprocess.run(
                    ["bash", str(ROOT / "day2/run_private_step.sh"), "master-inputs",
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

    def test_notebook_failure_codes_do_not_leak_values(self):
        self.addCleanup(diagnostic.stage, "runner-setup")
        cases = (
            (RuntimeError("Missing official Day 2 portrait for FPL ID 123"), "missing-portrait"),
            (RuntimeError("Missing official Day 2 club crest for team code 456"), "missing-crest"),
            (RuntimeError("PNG body does not fill the 4K canvas: private-values"), "png-body-dimensions"),
            (RuntimeError("Unrecognized private failure"), None),
        )
        for error, expected in cases:
            with self.subTest(expected=expected), tempfile.TemporaryDirectory() as tmp:
                with patch.dict(os.environ, {"DAY2_SHARED_ROOT": tmp}):
                    diagnostic.stage("notebook-cell", 9)
                    diagnostic.record_failure(error)
                    output = io.StringIO()
                    with redirect_stdout(output):
                        diagnostic.public_summary()
                    suffix = f", failure_code={expected}" if expected else ""
                    self.assertEqual(output.getvalue(),
                        "Day 2 failure: stage=notebook-cell, cell=9, error_type=RuntimeError" + suffix + "\n")
                    self.assertNotIn(str(error), (Path(tmp) / "day2_diagnostic.json").read_text())

    def test_workflow_has_no_drive_io(self):
        source = WORKFLOW.read_text(encoding="utf-8")
        for prohibited in ("rclone", "GOOGLE_OAUTH_REFRESH_TOKEN", "day2.drive_io", "/content/drive"):
            self.assertNotIn(prohibited, source)
        self.assertIn("DAY2_QUALITY:", source)
        self.assertIn("DAY2_PROFILE_KEY", source)
        self.assertIn("FPL_DATA_READ_TOKEN", source)  # read-only token for MY-FPL-DATA
        self.assertNotIn("gh run download", source)
        self.assertIn("python -m day2.master", source)
        self.assertIn("python -m day2.model.fdr.live", source)
        # Keep the existing OAuth application's possible shared client identity,
        # but expose it only in the YouTube step and never use a Drive scope/token.
        upload = source.split("id: youtube\n", 1)[1].split("- name:", 1)[0]
        for line in source.splitlines():
            if "GOOGLE_OAUTH_" in line:
                self.assertIn(line, upload)
                self.assertIn("YOUTUBE_OAUTH_CLIENT_", line)

    def test_public_run_has_status_summary_but_no_private_artifacts_or_raw_logs(self):
        source = WORKFLOW.read_text(encoding="utf-8")
        dispatch = source.split("  workflow_dispatch:\n", 1)[1].split("  pull_request:", 1)[0]
        self.assertEqual(re.findall(r"(?m)^      (\w+):$", dispatch), ["mode", "paste", "render_profile"])
        self.assertIn("DAY2_QUALITY: final", source)
        self.assertEqual(source.count("uses: actions/upload-artifact"), 1)
        self.assertRegex(
            source,
            r"(?m)^        if: github\.event\.repository\.private == true\n"
            r"        uses: actions/upload-artifact@",
        )
        self.assertNotIn("| tee", source)
        for stage, command in (
            ("master-inputs", "day2.shared"),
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
                         {"notebook", "media", "metadata", "youtube", "youtube_verify"})
        self.assertNotIn("DAY2_OUTPUT_ROOT", summary)
        self.assertNotIn("RUNNER_TEMP", summary)

    def test_saved_script_routes_and_credentials_stay_private_and_main_only(self):
        source = WORKFLOW.read_text(encoding='utf-8')
        script = source.split('  script-video:', 1)[1]
        self.assertIn("github.ref == 'refs/heads/main' && inputs.mode != 'automatic'", script)
        self.assertIn("github.ref == 'refs/heads/main' && inputs.mode == 'automatic'", source)
        self.assertIn('default: script', source)
        self.assertIn('contents: read', source)
        self.assertNotIn('contents: write', source)
        selection = script.split('Save new Day 2 script privately', 1)[1].split('      - name: Install', 1)[0]
        self.assertIn('secrets.DAY2_SAVED_SCRIPT', selection)
        self.assertIn('secrets.STUDIO_SCRIPT_SAVE_TOKEN', selection)
        self.assertNotIn('STUDIO_SCRIPT_SAVE_TOKEN', script.split('      - name: Install', 1)[1])
        self.assertIn('--script-file "$RUNNER_TEMP/day2-script-input.txt"', script)
        cleanup = script.split('Remove runner copy of private script', 1)[1]
        self.assertIn('if: always()', cleanup)
        self.assertIn('rm -f "$RUNNER_TEMP/day2-script-input.txt"', cleanup)


if __name__ == "__main__":
    unittest.main()
