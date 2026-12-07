"""Run the actual public preflight output handoff and audit where mutations can happen."""
from pathlib import Path
from tempfile import TemporaryDirectory
from textwrap import dedent
import json
import os
import re
import subprocess
import sys
import unittest
from unittest.mock import patch

WF = (Path(__file__).resolve().parents[1] / ".github/workflows/day-1.yml").read_text()
JOBS = dict(re.findall(r"^  ([\w-]+):\n(.*?)(?=^  [\w-]+:\n|\Z)", WF.split("\njobs:\n", 1)[1], re.M | re.S))
DATE = "2026-12-12T13:30:00+00:00"


def handoff(route, mode, review, preview, deadline):
    script = dedent(JOBS["fpl-preflight"].split('python - "${report}" <<\'PY\'\n', 1)[1].split("\n          PY", 1)[0])
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        report, out, summary = (root / n for n in ["report.json", "output", "summary"])
        report.write_text(json.dumps(dict(route=route, boundary_mode=mode, review_gw=review,
                                          preview_gw=preview, preview_deadline_utc=deadline)))
        done = subprocess.run([sys.executable, "-", str(report)], input=script, text=True,
                              capture_output=True, env={**os.environ, "GITHUB_OUTPUT": str(out),
                                                        "GITHUB_STEP_SUMMARY": str(summary)})
        return done.returncode, dict(line.split("=", 1) for line in out.read_text().splitlines()) if out.exists() else {}


class Day1WorkflowGates(unittest.TestCase):
    def test_actual_boundary_cli_report_has_the_workflow_contract(self):
        from test_day1_boundary import cases
        from vortex import day1_preflight
        from vortex.day1_engine.boundary import optional_gw
        from vortex.day1_engine.boundary_plan import plan

        for mode, snapshot in cases().items():
            data = snapshot.data
            with self.subTest(mode=mode), TemporaryDirectory() as tmp:
                report = Path(tmp) / "report.json"
                with patch.object(sys, "argv", ["day1_preflight", "--route-boundaries", "--report", str(report)]), \
                        patch.object(day1_preflight, "fetch_json", side_effect=[data["bootstrap"], data["fixtures"]]), \
                        patch.object(day1_preflight, "datetime", wraps=day1_preflight.datetime) as clock:
                    clock.now.return_value = day1_preflight.datetime.fromisoformat(data["observed_at"])
                    day1_preflight.main()
                actual = json.loads(report.read_text())
                code, out = handoff(*(actual[k] for k in ("route", "boundary_mode", "review_gw", "preview_gw",
                                                         "preview_deadline_utc")))
                expected = plan(snapshot)
                self.assertEqual(code, 0)
                self.assertEqual((out["route"], out["mode"]), ("boundary", mode))
                self.assertEqual(optional_gw(out["review"]), expected["review_gw"])
                self.assertEqual(optional_gw(out["preview"]), expected["preview_gw"])

    def test_actual_handoff_preserves_absence_and_selects_correct_route(self):
        for route, mode, review, preview, deadline in [
            ("standard", "", 14, 15, DATE),
            ("boundary", "season_opening", None, 1, DATE),
            ("boundary", "season_closing", 38, None, None),
            ("boundary", "blank_preview", 14, 15, DATE),
        ]:
            with self.subTest(mode=mode):
                code, out = handoff(route, mode, review, preview, deadline)
                self.assertEqual(code, 0)
                self.assertEqual(out, dict(route=route, mode=mode, review=str(review or ""),
                                           preview=str(preview or ""), deadline=deadline or ""))

    def test_actual_handoff_rejects_unsafe_or_contradictory_metadata(self):
        for args in [
            ("unknown", "", 14, 15, DATE),
            ("standard", "", None, 1, DATE),
            ("boundary", "season_closing", 38, 39, DATE),
            ("boundary", "season_opening", 1, 2, DATE),
            ("boundary", "blank_preview", 16, 17, None),
            ("boundary", "blank_preview", 16, 17, DATE + "\nroute=standard"),
            ("standard", "", True, 1, DATE),
        ]:
            with self.subTest(args=args):
                code, out = handoff(*args)
                self.assertNotEqual(code, 0)
                self.assertEqual(out, {})

    def test_no_boundary_or_render_only_upload_path(self):
        manual = "github.event_name == 'workflow_dispatch' && !inputs.verify_history_only && github.ref == 'refs/heads/main'"
        standard, boundary = JOBS["run-day-1"], JOBS["render-boundary"]
        self.assertIn(manual + " && needs.fpl-preflight.outputs.route == 'boundary'", boundary)
        self.assertIn(manual + " && needs.fpl-preflight.outputs.route == 'standard'", standard)
        self.assertIn("contents: read", boundary)
        self.assertIn("persist-credentials: false", boundary)
        for prohibited in ["secrets.", "upload-artifact", "rclone", "youtube_private_upload"]:
            self.assertNotIn(prohibited, boundary)
        self.assertIn('python -m vortex.day1_engine.boundary --mode "$MODE"', boundary)
        self.assertIn("python -m vortex.day1_preflight --route-boundaries", JOBS["fpl-preflight"])
        job_env = standard.split("    steps:", 1)[0]
        self.assertNotIn("YOUTUBE_", job_env)
        self.assertNotIn("GOOGLE_OAUTH_", job_env)
        steps = re.split(r"^      - ", standard.split("    steps:", 1)[1], flags=re.M)[1:]
        sensitive = [s for s in steps if any(t in s for t in
                     ("secrets.YOUTUBE_", "rclone sync", 'rclone copy "${local_path}" "vortex-drive:',
                      "rclone copyto", "actions/upload-artifact@", "vortex.youtube_private_upload",
                      "run: python -m vortex.day1_upload_status"))]
        self.assertGreaterEqual(len(sensitive), 8)
        for step in sensitive:
            self.assertRegex(step, r"(?m)^        if: .*![ ]*inputs\.render_only", step.splitlines()[0])
        self.assertIn('rm -- "${RCLONE_CONFIG}"', standard)
        self.assertLess(standard.index('rm -- "${RCLONE_CONFIG}"'), standard.index("Execute Day 1 cells"))
        self.assertIn("Verify all five scenes", standard)

    def test_offline_five_scene_replay_is_enabled_after_ffmpeg_install(self):
        job = JOBS["foundation-runtime"]
        check = job.split("- name: Verify all three Day 1 boundary films", 1)[1].split("- name:", 1)[0]
        self.assertIn('DAY1_RUN_4K_BOUNDARY_REPLAY: "1"', check)
        self.assertIn('DAY1_BOUNDARY_QA_ASSET_DIR: ${{ runner.temp }}/day1-approved-assets', check)
        self.assertIn("test_day1_boundary*.py", check)
        for prohibited in ("DAY1_VERIFY_RYAN_AUDIO", "secrets.", "upload-artifact"):
            self.assertNotIn(prohibited, check)
        self.assertLess(job.index("sudo apt-get install --yes ffmpeg"), job.index("DAY1_RUN_4K_BOUNDARY_REPLAY"))
        self.assertLess(job.index('bash scripts/restore_day1_assets.sh'), job.index("DAY1_RUN_4K_BOUNDARY_REPLAY"))


if __name__ == "__main__":
    unittest.main()
