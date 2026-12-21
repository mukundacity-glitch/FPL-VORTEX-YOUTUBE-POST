import unittest
from market import market_fields, market_coverage

class MarketTests(unittest.TestCase):
    def setUp(self):
        self.row = dict(price_gbp_m=6.2, price_pressure_pct=-12.1, net_transfers_event=-682,
                        event_price_delta_gbp_m=0, season_price_delta_gbp_m=0,
                        transfers_in_event=29940, transfers_out_event=30622)

    def test_signed_and_zero(self):
        self.assertEqual(market_fields(self.row), self.row)

    def test_missing_optional(self):
        self.row['price_pressure_pct'] = None
        self.assertIsNone(market_fields(self.row)['price_pressure_pct'])
        self.assertEqual(market_coverage([market_fields(self.row)])['non_null']['price_pressure_pct'], 0)

    def test_invalid_required(self):
        for key, value in [('price_gbp_m', None), ('net_transfers_event', None), ('transfers_in_event', -1), ('price_pressure_pct', float('nan')), ('net_transfers_event', 3), ('transfers_out_event', True)]:
            with self.subTest(key=key), self.assertRaises(ValueError):
                market_fields(dict(self.row, **{key:value}))

    def test_coverage_counts_zero(self):
        self.assertEqual(market_coverage([market_fields(self.row)])['non_null']['event_price_delta_gbp_m'], 1)

if __name__ == '__main__': unittest.main()
