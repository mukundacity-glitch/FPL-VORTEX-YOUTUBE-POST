"""Regression tests for independent upstream archive processing delays."""
import json
from contextlib import nullcontext
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from archive_history import install


class ArchiveHistoryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.fixtures = [
            {"id": 1, "event": 15, "finished": True},
            {"id": 2, "event": 16, "finished": True},
            {"id": 3, "event": 16, "finished": True},
            {"id": 4, "event": 16, "finished": False},
            {"id": 5, "event": 17, "finished": False},
        ]
        self.snapshot = SimpleNamespace(fixtures=self.fixtures, gameweek=lambda: 17)
        self.history = Mock(return_value=("validated archive result",))
        self.models = {"season_id": lambda *a: "2026-27", "positional_history": self.history}
        self.original_context = lambda: (
            self.models, {}, self.fixtures, None, self.snapshot
        )
        self.n = SimpleNamespace(
            _new_context=self.original_context,
            reporting_period=self.period,
            requests=SimpleNamespace(Session=lambda: nullcontext(None)),
            archive_url=lambda y, n, w: f"https://archive/{y}/{w}/{n}",
            resolve_out_dir=lambda _: self.root,
            json=json,
            _atomic_json=lambda path, data: path.write_text(json.dumps(data)),
            exploit_main=Mock(side_effect=self.original_render),
        )
        self.renderer = self.n.exploit_main
        install(self.n)

    @staticmethod
    def period(boot, fixtures):
        completed = [f for f in fixtures if f["finished"]]
        return {
            "gameweek": max((f["event"] for f in completed), default=0),
            "fixtures": completed, "fixture_count": len(completed),
        }

    def original_render(self):
        models, boot, fixtures, now, snapshot = self.n._new_context()
        period = self.period(boot, fixtures)
        self.assertIs(snapshot, self.snapshot)
        self.assertIn(self.fixtures[-1], fixtures)  # future fixture stays
        self.assertEqual(
            models["positional_history"](snapshot, period["gameweek"], 2026, None),
            ("validated archive result",),
        )
        path = self.root / "OPPONENT_EXPLOIT"
        path.mkdir()
        (path / "1.metadata.json").write_text(json.dumps({
            "history_through": period["gameweek"],
            "gameweek": period["gameweek"],
            "fixture_count": period["fixture_count"],
            "target_gw": snapshot.gameweek(),
        }))
        return "rendered"

    def metadata(self):
        return json.loads((self.root / "OPPONENT_EXPLOIT" / "1.metadata.json").read_text())

    def test_complete_new_round_uses_current_history(self):
        self.assertEqual(self.n.exploit_main(), "rendered")
        self.history.assert_called_once_with(self.snapshot, 16, 2026, None)
        self.assertEqual(self.metadata()["archive_history"]["status"], "current")
        self.assertEqual(self.metadata()["history_through"], 16)
        self.assertIs(self.n._new_context, self.original_context)

    def test_new_round_shots_or_minutes_pending_falls_back_one_round(self):
        self.history.side_effect = [ValueError("Incomplete archive coverage"), ("validated archive result",)]
        self.assertEqual(self.n.exploit_main(), "rendered")
        self.assertEqual([c.args[1] for c in self.history.call_args_list], [16, 15])
        meta = self.metadata()
        self.assertEqual((meta["history_through"], meta["gameweek"], meta["fixture_count"], meta["target_gw"]), (15, 15, 1, 17))
        self.assertEqual(meta["archive_history"]["deferred_fixture_ids"], [2, 3])
        self.assertEqual(meta["archive_history"]["requested_through"], 16)
        self.assertEqual(meta["archive_history"]["status"], "latest_round_pending")
        self.assertIs(self.n._new_context, self.original_context)

    def test_old_gap_fails_closed(self):
        self.history.side_effect = ValueError("Incomplete archive coverage")
        with self.assertRaisesRegex(ValueError, "Incomplete archive coverage"):
            self.n.exploit_main()
        self.renderer.assert_not_called()
        self.assertEqual(self.history.call_count, 2)

    def test_corrupt_archive_fails_closed_without_fallback(self):
        for message in ("Duplicate archive fixture", "Duplicate appearance", "Invalid shot", "Insufficient linked npxG", "Missing archive fixtures GW14"):
            with self.subTest(message=message):
                self.history.reset_mock()
                self.history.side_effect = ValueError(message)
                with self.assertRaisesRegex(ValueError, message):
                    self.n.exploit_main()
                self.history.assert_called_once()
                self.renderer.assert_not_called()

    def test_missing_latest_archive_file(self):
        error = RuntimeError("not found")
        error.response = SimpleNamespace(status_code=404, url="https://archive/2026/16/shots.csv")
        self.history.side_effect = [error, ("validated archive result",)]
        self.assertEqual(self.n.exploit_main(), "rendered")
        self.assertEqual(self.metadata()["history_through"], 15)

    def test_missing_older_archive_file_is_not_ignored(self):
        error = RuntimeError("not found")
        error.response = SimpleNamespace(status_code=404, url="https://archive/2026/15/shots.csv")
        self.history.side_effect = error
        with self.assertRaisesRegex(RuntimeError, "not found"):
            self.n.exploit_main()
        self.history.assert_called_once()
        self.renderer.assert_not_called()

    def test_no_verified_previous_round_fails_closed(self):
        self.fixtures[0]["event"] = 14
        self.history.side_effect = ValueError("Incomplete archive coverage")
        with self.assertRaisesRegex(ValueError, "Incomplete archive coverage"):
            self.n.exploit_main()
        self.history.assert_called_once()
        self.renderer.assert_not_called()


if __name__ == "__main__":
    unittest.main()
