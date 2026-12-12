import json
import runpy
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from day2.math_alignment import build
from day2.master import validate_edition
from day2 import diagnostic


class Day1Parity(unittest.TestCase):
    def setUp(self):
        source = Path(__file__).resolve().parents[1] / "tests/test_day1_master_xpts.py"
        fixture = runpy.run_path(str(source))
        self.doc, self.boot, self.fixtures = fixture["sample"]()
        self.now = fixture["NOW"]
        for r in self.doc["tables"]["player_gameweek"]:
            r.update(expected_goals=.6, expected_assists=.2)
            r["start_any_probability"] = .96 if r["fixture_count"] else 0.

    def test_exact_double_blank_and_shortened_horizon(self):
        from vortex.day1_master_xpts import presentation_frames
        validate_edition(self.doc, self.boot, self.fixtures, 37, now=self.now)
        edition = build(self.doc, {(7, 1): {"overall_fdr": 2.5}})
        self.assertEqual(edition.weeks, (37, 38))
        for row in presentation_frames(self.doc)[1].itertuples():
            player = edition.players[row.player_id]
            self.assertEqual((player.xg, player.xa), (.6, .2))
            self.assertEqual(player.points, (row.next_gw_xpts, 0.))
            self.assertEqual(player.total(5), row.xpts_5gw)
            self.assertEqual(player.next_minutes, row.expected_minutes_next_gw)
            self.assertEqual(player.start_probability, row.p_start_next_gw)

    def test_unassigned_is_not_a_zero(self):
        self.doc["tables"]["player_gameweek"][1].update(coverage="pending", analytical_xpts=None)
        self.assertEqual(set(build(self.doc, {(7, 1): {}}).players), {2})

    def test_no_unverified_fdr(self):
        with self.assertRaisesRegex(ValueError, "verified local FDR"):
            build(self.doc, None)

    def test_source_and_delivery_match_day_one(self):
        from day2 import voice
        from vortex import day1_voice
        for key in ("VOICE", "INTRO_PROFILE", "PROFILE"):
            self.assertEqual(getattr(voice, key), getattr(day1_voice, key))
        root = Path(__file__).resolve().parents[1]
        for path in ("forecast.py", "math_sources/player.py.txt", "fdr/forecast.py",
                     "fdr/probabilities.py", "fdr/odds.py", "fdr/config.json",
                     "ingestion/original_day3_feature_evidence.py"):
            self.assertEqual((root/"day2/model"/path).read_bytes(),
                             (root/"day1_math"/path).read_bytes(), path)

    def test_failure_summary_has_no_exception_message(self):
        with tempfile.TemporaryDirectory() as directory, patch.dict("os.environ",{"DAY2_SHARED_ROOT":directory}):
            diagnostic.stage("notebook-cell",4)
            diagnostic.record_failure(ValueError("secret raw private data"))
            data=json.loads((Path(directory)/"day2_diagnostic.json").read_text())
            self.assertEqual(data,{"stage":"notebook-cell","cell":4,"error_type":"ValueError"})
