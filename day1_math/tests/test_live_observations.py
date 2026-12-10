import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from day1_math.live_observations import capture_observations, save_observations
from day1_math.ingestion.local_rate_inputs import reconcile_penalty_ids, compute


def sample():
    return {"cutoff": "2026-12-10T12:00:00Z", "deadline": "2026-12-12T12:00:00Z",
            "target_gw": 2, "history_gws": [1], "rows": [], "settled_fixtures": [],
            "settled_events": {1: {}}, "day3_bps": {"season": "2026-27"},
            "source_sha256": {k: "a"*64 for k in
                ("bootstrap-static/", "fixtures/", "event/1/live/")}}


class LocalObservationTests(unittest.TestCase):
    def test_capture_is_not_a_forecast(self):
        cap = Mock(return_value=sample())
        data = capture_observations(capture=cap)
        cap.assert_called_once_with(include_recent_minutes=True, include_bps_history=True,
                                    include_phase10_availability=True, include_raw_observations=True)
        self.assertFalse(data["forecast_recomputed"])
        self.assertFalse(data["production_enabled"])
        self.assertIsNone(data["historical_rates"])

    def test_rejects_crossed_deadline(self):
        src = sample()
        src["cutoff"] = src["deadline"]
        with self.assertRaises(ValueError):
            capture_observations(capture=lambda **kw: src)

    def test_rejects_missing_provenance(self):
        src = sample()
        del src["source_sha256"]["event/1/live/"]
        with self.assertRaises(ValueError):
            capture_observations(capture=lambda **kw: src)

    def test_rejects_future_settlement(self):
        src = sample()
        src["history_gws"] = [2]
        with self.assertRaises(ValueError):
            capture_observations(capture=lambda **kw: src)

    def test_local_history_is_passed_to_normalizer(self):
        with patch("day1_math.live_observations.compute", return_value=({"1": 3}, {})) as fn:
            data = capture_observations(capture=lambda **kw: sample(), history_root=Path("/local"))
        self.assertEqual(fn.call_args.args[0], Path("/local"))
        self.assertTrue(fn.call_args.kwargs["include_observations"])
        self.assertEqual(data["historical_rates"]["rates"], {"1": 3})
        self.assertFalse(data["forecast_recomputed"])

    def test_content_addressed_storage(self):
        with tempfile.TemporaryDirectory() as folder:
            path = save_observations(folder, {"a": 1})
            self.assertEqual(path, save_observations(folder, {"a": 1}))
            path.write_text("corrupted")
            with self.assertRaises(ValueError):
                save_observations(folder, {"a": 1})

    def test_absent_history_cannot_be_zero_filled(self):
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaises(FileNotFoundError):
                compute(folder, players=[], fixtures=[], season="2026-27",
                        cutoff="2026-12-10T12:00:00Z", settled_gameweeks=[1])

    def test_penalty_reconciliation(self):
        shots = [{"match_id": "x", "player_id": "", "shot_index": "1",
                  "situation": "penalty", "outcome": "goal"}]
        match = [{"match_id": "x", "player_id": "5",
                  "penalties_scored": "1", "penalties_missed": "0"}]
        result = reconcile_penalty_ids(shots, match, {5: (7, "FWD")})
        self.assertEqual(result[0]["player_id"], 5)
        self.assertEqual(shots[0]["player_id"], "5")

    def test_ambiguous_penalty_rejected(self):
        shots = [{"match_id": "x", "player_id": "", "shot_index": str(i),
                  "situation": "penalty", "outcome": "goal"} for i in (1,2)]
        matches = [{"match_id": "x", "player_id": str(i),
                    "penalties_scored": "1", "penalties_missed": "0"} for i in (5,6)]
        with self.assertRaises(ValueError):
            reconcile_penalty_ids(shots, matches, {5: (7, "FWD"), 6: (8, "FWD")})
