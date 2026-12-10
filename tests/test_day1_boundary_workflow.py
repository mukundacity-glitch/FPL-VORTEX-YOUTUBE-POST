# Historical reference only: the removed production runner is not an active workflow.
"""Run the actual public preflight output handoff and audit where mutations can happen."""
import ast
from pathlib import Path
from tempfile import TemporaryDirectory
from textwrap import dedent
from types import SimpleNamespace
import json
import os
import re
import subprocess
import sys
import unittest
from unittest.mock import patch

WF = (Path(__file__).resolve().parents[1] / "tests/fixtures/retired_day1_workflow.txt").read_text()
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

    def test_quality_choice_keeps_main_only_routes_and_boundary_has_no_upload(self):
        self.assertIn("workflow_dispatch:\n    inputs:\n      quality:", WF)
        self.assertIn("default: final", WF)
        production = JOBS["run-day-1"]
        self.assertLess(production.index("Install Python dependencies"),
                        production.index("test_day1_market_opening.py"))
        self.assertLess(production.index("Install system dependencies"),
                        production.index("test_day1_render_mode.py"))
        self.assertEqual(set(re.findall(r"\binputs\.([A-Za-z_]+)", WF)), {"quality"})
        manual = "github.event_name == 'workflow_dispatch' && github.ref == 'refs/heads/main'"
        standard, boundary = JOBS["run-day-1"], JOBS["render-boundary"]
        self.assertIn(manual + " && needs.fpl-preflight.outputs.route == 'boundary'", boundary)
        self.assertIn(manual + " && needs.fpl-preflight.outputs.route == 'standard'", standard)
        self.assertIn("contents: read", boundary)
        self.assertIn("persist-credentials: false", boundary)
        self.assertEqual(set(re.findall(r"secrets\.([A-Z0-9_]+)", boundary)),
                         {"FPL_DATA_READ_TOKEN"})
        for prohibited in ["upload-artifact", "rclone", "youtube_private_upload"]:
            self.assertNotIn(prohibited, boundary)
        self.assertIn('python -m vortex.day1_engine.boundary --mode "$MODE"', boundary)
        self.assertIn(manual, JOBS["fpl-preflight"])
        self.assertIn("python -m vortex.day1_preflight --route-boundaries", JOBS["fpl-preflight"])
        self.assertIn("needs: fpl-preflight", boundary)
        self.assertIn("needs: fpl-preflight", standard)
        job_env = standard.split("    steps:", 1)[0]
        self.assertNotIn("YOUTUBE_", job_env)
        self.assertNotIn("GOOGLE_OAUTH_", job_env)
        before_upload = [
            "Verify private YouTube upload configuration",
            "vortex.youtube_private_upload --check-credentials",
            "Verify all four scenes",
            "vortex.day1_preflight --verify-environment",
            "python -m vortex.youtube_private_upload >/dev/null",
        ]
        order = [standard.index(gate) for gate in before_upload]
        self.assertEqual(order, sorted(order))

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

    def test_optional_live_odds_stays_scoped_to_notebook_execution(self):
        job = JOBS["run-day-1"]
        execution = job.split("- name: Execute Day 1 cells", 1)[1].split("- name:", 1)[0]
        self.assertNotIn("ODDS_API_KEY", job.split("    steps:", 1)[0])
        self.assertIn("ODDS_API_KEY: ${{ secrets.ODDS_API_KEY }}", execution)
        self.assertNotIn("ODDS_API_KEY", JOBS["render-boundary"])

        notebook = ast.parse((Path(__file__).resolve().parents[1] / "1_final_day1.py").read_text())
        getter = next(n for n in notebook.body if isinstance(n, ast.FunctionDef)
                      and n.name == "_vx_phase5_get_secret")
        key_assignment = next(n for n in notebook.body if isinstance(n, ast.Assign)
                              and any(isinstance(t, ast.Name) and t.id == "_api_key" for t in n.targets))
        capture = next(n for n in notebook.body if isinstance(n, ast.If)
                       and ast.unparse(n.test) == "_enable_market and _api_key")
        snippet = compile(ast.Module(body=[getter, key_assignment, capture], type_ignores=[]),
                          "<Day 1 live odds capture>", "exec")
        for key, expected in [("", "NO_ODDS_API_KEY"), ("fixture-token", "LIVE_SNAPSHOT_CAPTURED")]:
            calls = []

            def provider(token):
                calls.append(token)
                return {}, {}, {}

            ns = dict(os=os, _enable_market=True, _capture_timestamp="fixture-clock",
                      _vx_phase5_request_odds=provider,
                      _vx_phase5_normalize_payload=lambda *_: (SimpleNamespace(empty=False), None),
                      _vx_phase5_persist_snapshot=lambda *_: (None,) * 4,
                      print=lambda *_: None)
            with self.subTest(key_configured=bool(key)), patch.dict(os.environ, {"ODDS_API_KEY": key}), \
                    patch.dict(sys.modules, {"google.colab": None}):
                exec(snippet, ns)
                self.assertEqual(ns["PHASE5_CAPTURE_STATUS"], expected)
                self.assertEqual(calls, [key] if key else [])

    def test_manual_run_keeps_notebook_output_off_actions_console(self):
        execution = JOBS["run-day-1"].split("- name: Execute Day 1 cells", 1)[1]
        preamble = dedent(execution.split("        run: |\n", 1)[1].split("          python - <<", 1)[0])
        for exit_code in (0, 5):
            payload = f'printf "Notebook-only marker\\n"; exit {exit_code}'
            script = preamble + f"bash -c '{payload}' 2>&1 | day1_log\n"
            with self.subTest(exit_code=exit_code), TemporaryDirectory() as tmp:
                env = {**os.environ, "RUNNER_TEMP": tmp, "GITHUB_STEP_SUMMARY": str(Path(tmp) / "summary")}
                done = subprocess.run(["bash", "-eo", "pipefail", "-c", script], env=env,
                                      capture_output=True, text=True)
                self.assertEqual(done.returncode, exit_code)
                local = Path(tmp) / "day-1.log"
                self.assertIn("Notebook-only marker", local.read_text())
                self.assertNotIn("Notebook-only marker", done.stdout + done.stderr)
                self.assertEqual("Day 1 stopped at setup (pending)" in done.stdout, bool(exit_code))
                summary = Path(tmp) / "summary"
                if exit_code:
                    self.assertIn("setup", summary.read_text())
                    self.assertNotIn("Notebook-only marker", summary.read_text())
                else:
                    self.assertFalse(summary.exists())
                self.assertEqual(local.stat().st_mode & 0o777, 0o600)

    def test_normal_run_delivers_private_draft_without_public_media_or_log(self):
        job = JOBS["run-day-1"]
        steps = re.split(r"^      - ", job.split("    steps:", 1)[1], flags=re.M)[1:]
        artifacts = [s for s in steps if "uses: actions/upload-artifact@" in s]
        self.assertEqual(len(artifacts), 2)
        for step in artifacts:
            guard = next(l for l in step.splitlines() if l.strip().startswith("if:"))
            self.assertIn("github.event.repository.private == true", guard)
        delivery = next(s for s in steps if "python -m vortex.youtube_private_upload >/dev/null" in s)
        self.assertNotRegex(delivery, r"(?m)^        if:")
        self.assertNotIn("github.event.repository.private", delivery)
        verification = next(s for s in steps if "GITHUB_STEP_SUMMARY=/dev/null python -m vortex.day1_upload_status" in s)
        self.assertIn(">/dev/null 2>&1 ||", verification)
        self.assertIn("exit 1", verification)
        self.assertIn("YouTube Studio > Content", verification)


if __name__ == "__main__":
    unittest.main()
