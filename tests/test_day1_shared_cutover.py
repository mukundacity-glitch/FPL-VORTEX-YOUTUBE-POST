import ast
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from vortex.day1_shared_cutover import (CELL_MARKER, without_legacy_models, bind_edition,
                                       encode_prepared_board, decode_prepared_board)
from vortex import day1_acquire_shared


class Day1Cutover(unittest.TestCase):
    def test_pinned_notebook_does_not_run_legacy_math_blocks(self):
        source = Path(os.environ.get("DAY1_SOURCE_FOR_TEST", "1_final_day1.py")).read_bytes()
        cells = [c for c in CELL_MARKER.split(source.decode()) if c.strip()]
        chosen = dict(without_legacy_models(cells, source))
        self.assertEqual(set(chosen), {1,2,3,4,5,9,11,*range(20,34)})
        self.assertIn("def vx_tts_profile", chosen[9])
        self.assertIn("review_observation", chosen[11])
        self.assertNotIn("PHASE4_POISSON_READY", chosen[11])
        self.assertNotIn("PHASE3_OUTPUT_PATH", chosen[9])
        ast.parse(chosen[9]); ast.parse(chosen[11])
        with self.assertRaisesRegex(ValueError, "changed"):
            without_legacy_models(cells, source+b"\n")

    def test_no_old_personal_decisions_survive(self):
        n = {"data":{"next_gw":15},"phase11_transfer_shortlist":"old"}
        value = {"provenance":{"start_gameweek":15},"brief":{"fixture_goal_expectations_model":[{"xg":2.35}]}}
        bind_edition(n,value)
        self.assertEqual(n["fixture_goal_expectations_model"].iloc[0]["xg"],2.35)
        self.assertTrue(n["phase11_transfer_shortlist"].empty)
        n["data"]["next_gw"]=16
        with self.assertRaisesRegex(ValueError,"disagree"):
            bind_edition(n,value)

    def test_board_integer_keys_roundtrip(self):
        prepared = {"value_board":{"teams":{1:{"name":"one"}},"fixtures":[{"fdr_by_team":{1:3.1}}]},
                    "provenance":{"start_gameweek":15}}
        self.assertEqual(decode_prepared_board(encode_prepared_board(prepared)),prepared)

    def test_read_token_removed_before_render(self):
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ,{
                "VORTEX_MASTER_ACTIONS_TOKEN":"test-token", "VORTEX_MASTER_RUN_ID":"123",
                "RUNNER_TEMP":directory,"VORTEX_MASTER_ENGINE_SHA":"a"*40}):
            with patch.object(day1_acquire_shared,"acquire_edition",
                              return_value=(b"verified",{"artifact_id":42})) as get:
                day1_acquire_shared.main()
                get.assert_called_once_with(123,"a"*40,"test-token")
            self.assertNotIn("VORTEX_MASTER_ACTIONS_TOKEN", os.environ)
            target=Path(directory)/"vortex-day1-shared.zip"
            self.assertEqual(target.read_bytes(),b"verified")
            self.assertEqual(target.stat().st_mode & 0o777,0o600)
