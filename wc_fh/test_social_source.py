import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

from wc_fh.controls import request_controls
from wc_fh.social_source import stage
from wc_fh import tiktok_source_gate as gate


class SocialSourceTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / "private-run"
        self.out = self.root.parent / "social"
        (self.root / "analysis").mkdir(parents=True)
        self.deliveries = {}
        self.cue = dict(segment_id="deployment", start=0.2, end=1.8, narration_text="Broadcast text.")
        for key, label in (("wildcard_auto", "Wildcard"), ("free_hit_auto", "Free Hit")):
            path = self.root / "mp4" / key / "final" / f"{label} Combined Final GW15.mp4"
            path.parent.mkdir(parents=True)
            path.write_bytes(b"finished media")
            self.deliveries[key] = {"mode": "Final", "gameweek": 15, "final_mp4": str(path)}
            scenes = [dict(gameweek=15, start_seconds=x + 0.1,
                           visual_type="fixture_heatmap" if x == 1 else "other",
                           narration_timeline=[dict(self.cue, private_info="PRIVATE")],
                           private_info="PRIVATE") for x in range(4)]
            for suffix, obj in (("media_audit", dict(opening_duration=8, total_duration=60, private_info="PRIVATE")),
                                ("scene_manifest", scenes)):
                (self.root / "analysis" / f"{key}_{suffix}.json").write_text(json.dumps(obj))
        (self.root / "execution.log").write_text("PRIVATE")
        self.manifest = self.root / "delivery_manifest.json"
        self.manifest.write_text(json.dumps(self.deliveries))

    def test_zip_member_names_and_caption_fields_for_both_existing_publishers(self):
        stage(self.root, self.out, 15)
        def zipped(directory):
            archive = directory.with_suffix(".zip")
            with ZipFile(archive, "w") as z:
                for p in directory.rglob("*"):
                    if p.is_file():
                        z.write(p, p.relative_to(directory))
            return ZipFile(archive)
        with zipped(self.out / "mp4") as z:
            self.assertEqual(set(z.namelist()), {
                "free_hit_auto/final/Free Hit Combined Final GW15.mp4",
                "wildcard_auto/final/Wildcard Combined Final GW15.mp4"})
        with zipped(self.out / "reports") as z:
            self.assertEqual(set(z.namelist()), {f"analysis/{k}_{s}.json" for k in self.deliveries
                             for s in ("scene_manifest", "media_audit")})
            for key in self.deliveries:
                audit = json.loads(z.read(f"analysis/{key}_media_audit.json"))
                self.assertEqual(audit, {"opening_duration": 8, "total_duration": 60})
                scenes = json.loads(z.read(f"analysis/{key}_scene_manifest.json"))
                self.assertEqual(len(scenes), 4)
                self.assertEqual([s["start_seconds"] + audit["opening_duration"] for s in scenes],
                                 [8.1, 9.1, 10.1, 11.1])
                for s in scenes:
                    self.assertEqual(s["gameweek"], 15)
                    self.assertEqual(set(s), {"start_seconds", "visual_type", "gameweek", "narration_timeline"})
                    self.assertEqual(s["narration_timeline"], [self.cue])
                self.assertEqual(next(s for s in scenes[:-1] if s["visual_type"] == "fixture_heatmap" and
                                      any(c["segment_id"] == "deployment" for c in s["narration_timeline"])), scenes[1])

    def test_round_or_mode_mismatch_cannot_stage(self):
        with self.assertRaises(ValueError):
            stage(self.root, self.out, 16)
        self.deliveries["free_hit_manual"] = self.deliveries.pop("free_hit_auto")
        self.manifest.write_text(json.dumps(self.deliveries))
        with self.assertRaises(ValueError):
            stage(self.root, self.out.parent / "other", 15)

    def test_only_selected_final_file_can_be_staged(self):
        self.deliveries["wildcard_auto"]["final_mp4"] = str(self.root / "execution.log")
        self.manifest.write_text(json.dumps(self.deliveries))
        with self.assertRaises(ValueError):
            stage(self.root, self.out, 15)

    def test_dispatch_input_file_not_environment_dump_with_local_compatibility(self):
        event = self.root / "event.json"
        ids = list(range(1, 16))
        event.write_text(json.dumps({"inputs": {"wildcard_squad": ",".join(map(str, ids))}}))
        env = {"GITHUB_EVENT_NAME": "workflow_dispatch", "GITHUB_EVENT_PATH": str(event),
               "WC_FH_SELECTION": "Manual"}
        self.assertEqual(request_controls(env)["squads"]["Wildcard"], ids)
        self.assertEqual(request_controls(dict(env, WC_FH_INPUTS="{}"))["squads"]["Wildcard"], [])
        self.assertEqual(request_controls({"GITHUB_EVENT_NAME": "schedule"})["chip"], "Wildcard")

    def test_source_check_emits_round_and_render_together(self):
        output = self.root / "step-output"
        with patch.dict("os.environ", {"GITHUB_REPOSITORY": "example/repo", "GH_TOKEN": "unused", "GITHUB_OUTPUT": str(output)}), \
             patch.object(gate, "eligible", return_value=(15, gate.datetime(2026, 12, 8, tzinfo=gate.UTC))), \
             patch.object(gate, "has_master", return_value=False):
            gate.main()
        self.assertEqual(output.read_text().splitlines(), ["render=true", "gameweek=15"])

    def test_repo_workflow_is_manual_only(self):
        workflow = (Path(__file__).resolve().parents[1] / ".github/workflows/wc-fh.yml").read_text()
        self.assertNotIn("toJSON(inputs)", workflow)
        self.assertNotIn(" | tee ", workflow)
        triggers = workflow.split("\non:\n", 1)[1].split("\npermissions:", 1)[0]
        self.assertEqual([line.strip() for line in triggers.splitlines()
                          if line.startswith("  ") and not line.startswith("   ") and line.strip()],
                         ["workflow_dispatch:"])
        self.assertIn("if: github.event_name == 'workflow_dispatch'", workflow)
        self.assertNotIn("tiktok-source", workflow)
        self.assertNotIn("actions/upload-artifact@", workflow)
        self.assertIn("if: success() && inputs.task == 'Render and upload'", workflow)
        self.assertNotIn("actions/upload-artifact@v7\n        with:\n          name: wc-fh-squad-picker", workflow)
        self.assertNotIn("steps.restore.outcome == 'success'", workflow)
