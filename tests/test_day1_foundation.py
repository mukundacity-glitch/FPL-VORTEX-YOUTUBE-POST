import base64
import gzip
import hashlib
import json
import tempfile
import unittest
from datetime import datetime, timezone, timedelta
from pathlib import Path

from vortex.day1_engine.snapshot import refresh, save_immutable, load_snapshot
from vortex.day1_engine.history import load_history
from vortex.day1_engine.history_import import acquire
from vortex.day1_engine.models import model_source, MODEL_LABELS

NOW = datetime(2026, 12, 1, tzinfo=timezone.utc)


def inputs():
    boot = {"events": [{"id": 1, "deadline_time": "2026-08-15T10:00:00Z"},
                       {"id": 2, "deadline_time": "2026-08-22T10:00:00Z"}],
            "teams": [{"id": 1}, {"id": 2}], "element_types": [{"id": 1}],
            "elements": [{"id": 10, "team": 1, "element_type": 1}]}
    fixture = {"id": 50, "event": 1, "team_h": 1, "team_a": 2,
               "kickoff_time": "2026-08-15T15:00:00Z", "finished": True,
               "team_h_score": 0, "team_a_score": 0}
    return {"/bootstrap-static/": boot, "/fixtures/": [fixture],
            "/event/1/live/": {"elements": [{"id": 10, "stats": {"total_points": 0}}]}}


class FoundationTests(unittest.TestCase):
    def test_snapshot_immutable_and_exact_endpoint_fetches(self):
        payloads = inputs()
        calls = []
        def fetch(path):
            calls.append(path)
            return payloads[path]
        snap = refresh(fetch, clock=lambda: NOW, gameweeks=[1, 1])
        self.assertEqual(calls, list(payloads))
        self.assertEqual(snap.entity_key("player", 10), ("2026-27", "player", 10))
        self.assertEqual(snap.entity_key("fixture", 50), ("2026-27", "fixture", 50))
        with self.assertRaises(ValueError):
            snap.entity_key("player", 999)
        snap.data["bootstrap"]["elements"].clear()
        payloads["/bootstrap-static/"]["elements"].clear()
        self.assertEqual(len(snap.data["bootstrap"]["elements"]), 1)
        snap.require_fresh(NOW)
        with self.assertRaisesRegex(ValueError, "Stale"):
            snap.require_fresh(NOW + timedelta(hours=1))
        with tempfile.TemporaryDirectory() as tmp:
            path = save_immutable(snap, tmp)
            self.assertEqual(path, save_immutable(snap, tmp))
            self.assertEqual(load_snapshot(path).snapshot_id, snap.snapshot_id)
            tampered = snap.data
            tampered["fixtures"][0]["team_h_score"] = 9
            path.write_text(json.dumps(tampered))
            with self.assertRaisesRegex(ValueError, "mismatch"):
                load_snapshot(path)
            with self.assertRaisesRegex(ValueError, "differs"):
                save_immutable(snap, tmp)

    def test_invalid_ids_and_live_rejected(self):
        for field, value in [("team", 99), ("id", True), ("element_type", 99)]:
            payloads = inputs()
            payloads["/bootstrap-static/"]["elements"][0][field] = value
            with self.assertRaises(ValueError):
                refresh(payloads.__getitem__, clock=lambda: NOW)
        payloads = inputs()
        payloads["/event/1/live/"]["elements"][0]["id"] = 999
        with self.assertRaisesRegex(ValueError, "Unknown live player"):
            refresh(payloads.__getitem__, clock=lambda: NOW, gameweeks=[1])
        with self.assertRaisesRegex(ValueError, "Unknown requested"):
            refresh(inputs().__getitem__, clock=lambda: NOW, gameweeks=[99])

    def test_duplicate_and_invalid_fixture_rejected(self):
        payloads = inputs()
        payloads["/fixtures/"] *= 2
        with self.assertRaisesRegex(ValueError, "duplicate"):
            refresh(payloads.__getitem__, clock=lambda: NOW)
        payloads = inputs()
        payloads["/fixtures/"][0]["team_h_score"] = None
        with self.assertRaisesRegex(ValueError, "score"):
            refresh(payloads.__getitem__, clock=lambda: NOW)

    def test_unassigned_and_double_gameweek_fixtures_retained(self):
        payloads = inputs()
        first = payloads["/fixtures/"][0]
        payloads["/fixtures/"] += [dict(first, id=51), dict(first, id=52, event=None, finished=False,
                                                            kickoff_time=None)]
        snap = refresh(payloads.__getitem__, clock=lambda: NOW)
        self.assertEqual([f["event"] for f in snap.data["fixtures"]], [1, 1, None])

    def test_local_history_integrity_and_historical_only(self):
        payloads = inputs()
        f = payloads["/fixtures/"][0]
        archive = dict(schema_version=1, generated_at=NOW.isoformat(), source_snapshot_at=NOW.isoformat(),
                       source_commit="fixture-source", through_gameweek=1, next_gameweek=2,
                       bootstrap=payloads["/bootstrap-static/"], fixtures=[f], live={"1": {}},
                       timelines=[dict(fixture_id=50, home=1, away=2, kickoff=f["kickoff_time"],
                                       score=[0, 0], goals=[], provenance={"provider": "fixture"})],
                       game_state=[dict(winning=0, drawing=100, losing=0)]*2)
        with tempfile.TemporaryDirectory() as tmp:
            path, receipt = Path(tmp)/"history.gz", Path(tmp)/"status.json"
            def write():
                raw = gzip.compress(json.dumps(archive).encode())
                path.write_bytes(raw)
                receipt.write_text(json.dumps(dict(schema_version=1, complete=True, generated_at=NOW.isoformat(),
                    source_commit="fixture-source", through_gameweek=1, next_gameweek=2,
                    sha256=hashlib.sha256(raw).hexdigest(), verified_fixtures=1, expected_fixtures=1)))
            write()
            self.assertEqual(load_history(path, receipt)["through_gameweek"], 1)
            def getter(url, token):
                self.assertEqual(token, "fixture-token")
                value = receipt.read_bytes() if "/status.json?" in url else path.read_bytes()
                return {"type": "file", "encoding": "base64",
                        "content": base64.b64encode(value).decode()}
            root = Path(tmp) / "private"
            target = acquire("a"*40, root, "fixture-token", getter=getter)
            self.assertEqual(target, acquire("a"*40, root, "fixture-token", getter=getter))
            self.assertEqual((target/"latest.json.gz").read_bytes(), path.read_bytes())
            self.assertEqual((target/"latest.json.gz").stat().st_mode & 0o777, 0o600)
            with self.assertRaises(ValueError):
                acquire("main", root, "fixture-token", getter=getter)
            with self.assertRaises(ValueError):
                acquire("a"*40, Path(__file__).resolve().parents[1]/"private", "fixture-token", getter=getter)
            path.write_bytes(b"tampered")
            with self.assertRaisesRegex(ValueError, "checksum"):
                load_history(path, receipt)
            archive["timelines"][0]["goals"] = [{"minute": 10, "side": "h"}]
            write()
            with self.assertRaisesRegex(ValueError, "reconcile"):
                load_history(path, receipt)

    def test_original_model_boundaries_and_source_identity(self):
        source = (Path(__file__).resolve().parents[1]/"1_final_day1.py").read_text(encoding="utf-8")
        model = model_source(source)
        self.assertEqual(tuple(label for label, _ in model.blocks), MODEL_LABELS)
        self.assertEqual(len(model.source_sha256), 64)
        for label, block in model.blocks:
            self.assertIn(block, source)
        with self.assertRaises(ValueError):
            model_source("missing cells")


    def test_day1_scenes_embed_frozen_inter_bytes_without_day2(self):
        import base64
        from vortex.day1_scene3 import render_html
        from vortex.day1_scene4 import render_outlook

        root = Path(__file__).resolve().parents[1] / "vortex"
        font = (root / "scene3_assets/Inter.ttf").read_bytes()
        blob_id = hashlib.sha1(("blob %d\\0" % len(font)).encode() + font).hexdigest()
        self.assertEqual(blob_id, "047c92f6e2212473dc436020afed689527076d44")
        self.assertTrue((root / "scene3_assets/Inter-OFL.txt").is_file())
        uri = "data:font/ttf;base64," + base64.b64encode(font).decode()
        scene3 = render_html({"gw": 14, "targets": [], "stamp": "test"}, [], [], "", "", "")
        scene4 = render_outlook({"gw": 14, "weeks": [], "board": [],
                                "stamp": "test", "model_mode": "research"},
                               [], [], "", "", "")
        for html in (scene3, scene4):
            self.assertIn("font-family:Inter;src:url(" + uri + ")", html)


if __name__ == "__main__":
    unittest.main()
