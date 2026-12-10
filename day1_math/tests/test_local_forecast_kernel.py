from hashlib import sha256
from pathlib import Path
import unittest
from unittest.mock import patch

from day1_math.forecast import NOTEBOOK, ROOT, calculate_predictions
from day1_math.adapters.original_shared_return_replay import _kernel, NOTEBOOK_SHA
from day1_math.adapters.original_wcfh_plan import PATH, PIN

class LocalKernelTests(unittest.TestCase):
    def test_pinned_notebooks_and_numeric_kernel(self):
        self.assertEqual(sha256(NOTEBOOK.read_bytes()).hexdigest(), NOTEBOOK_SHA)
        self.assertEqual(sha256((ROOT / PATH).read_bytes()).hexdigest(), PIN)
        ns = _kernel(NOTEBOOK)
        self.assertTrue(callable(ns["_vx_phase10_simulate_fixture_return"]))

    def test_composition_passes_local_notebook(self):
        inputs = dict(team_match_rows=[], team_context_rows=[], player_rows=[],
            role_rows=[], player_match_rows=[], gameweek_rows=[], defcon_rows=[],
            fixtures=[], team_codes={}, previous_season="2025-26",
            current_season="2026-27", settled_gameweeks=[14], target_gameweek=15,
            as_of="2026-12-10T12:00:00Z", injuries=[], suspensions=[])
        with patch("day1_math.forecast.calculate_team_forecasts", return_value={"team_goals":[]}) as team, \
             patch("day1_math.forecast.forecast_from_history", return_value=([], [])) as player:
            result = calculate_predictions(**inputs)
            self.assertEqual(team.call_args.kwargs["target_gameweek"],15)
            self.assertEqual(player.call_args.kwargs["notebook"],NOTEBOOK)
            self.assertEqual(result["through_gameweek"],38)
        with self.assertRaises(ValueError):
            calculate_predictions(**dict(inputs,target_gameweek=39))
