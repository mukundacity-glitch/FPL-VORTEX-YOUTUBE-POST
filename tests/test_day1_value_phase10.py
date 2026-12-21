"""Scene 5 must select one admitted edition and preserve captaincy and doubles."""
import json
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from test_day1_value_live import snapshot
from vortex.day1_value_live import make_live_value_board
from vortex.day1_value_render import narration_parts


class ForecastTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.data = snapshot()
        now = datetime.now(timezone.utc)
        self.data["bootstrap"]["events"][0]["deadline_time"] = (now + timedelta(hours=1)).isoformat()
        self.data["fixtures"].append(dict(self.data["fixtures"][0], id=9000))
        self.rows = [
            dict(player_id=p["id"], player_code=p["code"], team_id=p["team"],
                 gameweek=f["event"], fixture_id=f["id"], forecast_timestamp=now.isoformat(),
                 model_version="test", output_mode="PRODUCTION_ELIGIBLE_MODEL_ONLY",
                 calculation_status="READY", is_pre_deadline_data=True,
                 fixture_expected_points=6.0 if p["id"] == 1 else 4.0, expected_minutes=75)
            for p in self.data["bootstrap"]["elements"] for f in self.data["fixtures"]
            if p["team"] in (f["team_h"], f["team_a"])]
        self.info = dict(production_eligible=True, manual_team_model_approval=True,
                         team_validation_evidence_ready=True, calculated_at=now.isoformat(),
                         output_mode="PRODUCTION_ELIGIBLE_MODEL_ONLY", phase10_version="test",
                         next_5_gameweeks=list(range(11, 16)))
        self.write()

    def write(self):
        raw = json.dumps(self.rows).encode()
        self.info.update(fixture_rows=len(self.rows), fixture_sha256=sha256(raw).hexdigest())
        (self.root / "phase10_player_fixture_expected_points.json").write_bytes(raw)
        (self.root / "phase10_summary.json").write_text(json.dumps(self.info))

    def board(self):
        return make_live_value_board(snapshot=self.data, phase10_dir=self.root)

    def test_doubles_captain_and_single_source(self):
        board = self.board()
        self.assertEqual(board["modelDiagnostics"]["forecast_source"], "phase10")
        captain = next(p for p in board["starters"] if p["captain"])
        self.assertEqual((captain["id"], captain["nextGwXpts"], captain["expectedMinutesNextGW"]),
                         (1, 12, 150))
        self.assertEqual(board["projections"][0]["xpts"], 64)
        short = narration_parts(board, compact=True)
        self.assertIn("Captain P1", dict(short)[1])
        self.assertEqual(len([pid for pid, _ in short if pid]), 15)
        self.assertLess(sum(len(t.split()) for _, t in short),
                        sum(len(t.split()) for _, t in narration_parts(board)))

    def test_unreleased_uses_only_baseline(self):
        self.info["production_eligible"] = False
        self.write()
        self.assertEqual(self.board()["modelDiagnostics"]["forecast_source"], "local_baseline")

    def test_bad_edition_cannot_enter_optimiser(self):
        for field, bad in (("forecast_timestamp", "2000-01-01T00:00:00Z"),
                           ("is_pre_deadline_data", False), ("fixture_expected_points", None)):
            with self.subTest(field=field):
                old = self.rows[0][field]
                self.rows[0][field] = bad
                self.write()
                with self.assertRaises(ValueError):
                    self.board()
                self.rows[0][field] = old
        self.rows.append(self.rows[0])
        self.write()
        with self.assertRaises(ValueError):
            self.board()
        (self.root / "phase10_player_fixture_expected_points.json").write_bytes(b"[]")
        with self.assertRaisesRegex(ValueError, "edition"):
            self.board()
