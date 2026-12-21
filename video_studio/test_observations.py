import unittest
from unittest.mock import Mock

from video_studio.observations import observed_price_changes, public_manager, player_history


class ObservationTests(unittest.TestCase):
    def test_observed_price_increase_and_decrease(self):
        old = {"elements": [{"id": 1, "code": 11, "now_cost": 50},
                            {"id": 2, "code": 22, "now_cost": 70}]}
        new = {"elements": [{"id": 1, "code": 11, "now_cost": 51},
                            {"id": 2, "code": 22, "now_cost": 69},
                            {"id": 3, "code": 33, "now_cost": 40}]}
        self.assertEqual([r["change_tenths_million"] for r in observed_price_changes(
            old, new, previous_season="2026-27", current_season="2026-27")], [1, -1])
        with self.assertRaises(ValueError):
            observed_price_changes(old, new, previous_season="2025-26", current_season="2026-27")

    def test_player_code_change_never_compares_unrelated_players(self):
        old = {"elements": [{"id": 1, "code": 11, "now_cost": 50}]}
        new = {"elements": [{"id": 1, "code": 12, "now_cost": 90}]}
        self.assertEqual(observed_price_changes(old, new,
            previous_season="2026-27", current_season="2026-27"), [])

    def test_public_manager(self):
        base = "/entry/42/"
        fetch = Mock(side_effect={base: {"id": 42},
            base + "event/15/picks/": {"entry_history": {"event": 15},
                                        "picks": [{"element": i} for i in range(1, 16)]},
            base + "history/": {"current": []},
            base + "transfers/": []}.__getitem__)
        self.assertEqual(len(public_manager(42, 15, fetch=fetch)["picks"]["picks"]), 15)

    def test_unavailable_manager_squad_stops(self):
        fetch = Mock(side_effect=[{"id": 42}, {"entry_history": {"event": 15}, "picks": []}])
        with self.assertRaises(ValueError):
            public_manager(42, 15, fetch=fetch)
        self.assertEqual(fetch.call_count, 2)

    def test_player_history_identity(self):
        self.assertEqual(player_history(42, fetch=Mock(return_value={"history": []})),
                         {"history": []})
        with self.assertRaises(ValueError):
            player_history(42, fetch=Mock(return_value={"history": [{"element": 41}]}))


if __name__ == "__main__":
    unittest.main()
