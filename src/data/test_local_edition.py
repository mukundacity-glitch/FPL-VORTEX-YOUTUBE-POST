import unittest
from pathlib import Path

from src.data.export_gw_payload import market_snapshot
from day3 import wcfh_delivery
from vortex import day1_voice


class LocalEditionTests(unittest.TestCase):
    def test_day_one_equations_and_speech(self):
        root = Path(__file__).resolve().parents[2]
        for key in ("VOICE", "PROFILE", "INTRO_PROFILE"):
            self.assertEqual(getattr(wcfh_delivery, key), getattr(day1_voice, key))
        for name in ("forecast.py", "math_sources/player.py.txt", "fdr/forecast.py",
                     "fdr/config.json", "fdr/odds.py", "fdr/probabilities.py",
                     "ingestion/original_day3_feature_evidence.py"):
            self.assertEqual((root/"day3/model"/name).read_bytes(),
                             (root/"day1_math"/name).read_bytes(), name)

    def test_official_market_units(self):
        p = dict(id=4, code=900, team=1, now_cost=65, transfers_in_event=40,
                 transfers_out_event=50, cost_change_start=-2, price_change_percent="-103")
        row, = market_snapshot(dict(elements=[p]))
        self.assertEqual(row["price_pressure_pct"], -103)
        self.assertEqual(row["net_transfers_event"], -10)
        self.assertEqual(row["price_gbp_m"], 6.5)
        self.assertIsNone(row["event_price_delta_gbp_m"])
