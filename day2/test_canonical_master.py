"""Consumer-side canonical receipt and exact Day 2 presentation regression."""
import hashlib
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import runpy
import unittest
from unittest.mock import patch

from day2 import master
from day2.math_alignment import build


class CanonicalMasterTests(unittest.TestCase):
    def setUp(self):
        # Reuse the already validated Day 1 fixture, not its runtime.
        fixture = runpy.run_path(str(Path(__file__).resolve().parents[1] /
                                     "tests/test_day1_master_xpts.py"))
        self.raw, self.receipt, self.boot, self.fixtures = (
            fixture["CanonicalMasterTests"]().sample_master())
        self.now = fixture["NOW"]
        doc = json.loads(self.raw)
        for row in doc["tables"]["player_gameweek"]:
            active = bool(row["fixture_count"])
            row.update(expected_goals=.6 if active else 0.,
                       expected_assists=.2 if active else 0.,
                       start_any_probability=.96 if active else 0.)
        self.raw = json.dumps(doc).encode()
        self.receipt["forecast_sha256"] = hashlib.sha256(self.raw).hexdigest()

    def view(self, raw=None, receipt=None):
        return master.canonical_view(self.raw if raw is None else raw,
                                     self.receipt if receipt is None else receipt,
                                     self.boot, self.fixtures, 37, now=self.now)

    def test_master_edition_exact_presentation_and_research_scope(self):
        view = self.view()
        self.assertFalse(view["forecast_recomputed"])
        self.assertEqual(view["schema"], "day2-canonical-master-v1")
        self.assertEqual(view["consumer_scope"], "day2_research_estimates")
        edition = build(view, {(7, 1): {"overall_fdr": 2.5}})
        for player in edition.players.values():
            self.assertEqual(player.points, (9.373456789, 0.))
            self.assertEqual(player.next_minutes, 160.)
            self.assertEqual(player.start_probability, .96)
            self.assertEqual((player.xg, player.xa), (.6, .2))

    def test_reject_wrong_checksum_and_master_model(self):
        with self.assertRaisesRegex(ValueError, "checksum"):
            self.view(raw=self.raw+b" ")
        with self.assertRaisesRegex(ValueError, "receipt mismatch"):
            self.view(receipt=dict(self.receipt, season="wrong"))

    def test_production_requires_receipt_and_refuses_local_generation(self):
        with TemporaryDirectory() as directory:
            output = Path(directory) / "player.json"
            output.write_bytes(self.raw)
            output.with_suffix(".sha256").write_text(self.receipt["forecast_sha256"])
            with patch.dict(os.environ, {master.ENV:str(output),
                                         master.CANONICAL_REQUIRED:"1"}):
                with self.assertRaisesRegex(ValueError, "canonical master receipt"):
                    master.load_edition(self.boot, self.fixtures, 37, now=self.now)
                with self.assertRaisesRegex(ValueError, "Local recalculation"):
                    master.generate(output, Path(directory), 37)
                output.with_suffix(".receipt.json").write_text(json.dumps(self.receipt))
                self.assertEqual(master.load_edition(self.boot, self.fixtures, 37,
                                                     now=self.now), self.view())

    def test_changed_official_roster_rejected(self):
        self.boot["elements"][0]["team"] = 2
        with self.assertRaisesRegex(ValueError, "roster changed"):
            self.view()

    def test_picked_players_only_need_to_be_unchanged(self):
        def view(picked):
            return master.canonical_view(self.raw, self.receipt, self.boot, self.fixtures, 37,
                                         now=self.now, picked=picked)
        first, second = (p["id"] for p in self.boot["elements"][:2])
        self.boot["elements"][0]["team"] = 2
        kept = {r["player_id"] for r in view([second])["tables"]["player_gameweek"]}
        self.assertNotIn(first, kept)
        self.assertIn(second, kept)
        with self.assertRaisesRegex(ValueError, "No current forecast for"):
            view([first])

    def test_espn_recovery_remains_exact_endpoint_only(self):
        from day2.model.fdr.live import espn_unavailable
        prefix = "Feed unavailable: site.api.espn.com/apis/site/v2/sports/soccer/eng.1/"
        self.assertTrue(espn_unavailable(RuntimeError(prefix+"scoreboard; HTTP 503 (attempt 4)")))
        self.assertFalse(espn_unavailable(RuntimeError(prefix+"other; HTTP 503 (attempt 4)")))
        self.assertFalse(espn_unavailable(RuntimeError("Fixture identity mismatch")))
