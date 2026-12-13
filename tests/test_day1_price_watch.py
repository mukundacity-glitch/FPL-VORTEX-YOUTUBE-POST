from datetime import datetime, timezone
import unittest

from vortex.day1_price_watch import SOURCE, load_price_watch

NOW = datetime(2026, 12, 13, 18, tzinfo=timezone.utc)


def player(pid=1, projected="105.2", **overrides):
    row = {
        "id": pid, "web_name": f"Official player {pid}", "team": 1, "now_cost": 47,
        "element_type": 2, "can_transact": True, "price_change_calibrating": False,
        "price_change_percent": "-58.0", "price_change_locked_until": None,
        "price_change_projections": [
            {"offset": 0, "projected_percent": projected, "likelihood": 3},
            {"offset": 1, "projected_percent": "-5578.3", "likelihood": -5},
        ],
    }
    row.update(overrides)
    return row


def feed(rows, *, updated="2026-12-13T17:50:14.964907Z", deadlines=None):
    return {
        "game_config": {"settings": {"price_change_deadlines": (
            ["2026-12-14T00:00:00Z", "2026-12-15T00:00:00Z"] if deadlines is None else deadlines)},
            "status": {"price_change_last_updated": updated}},
        "teams": [{"id": 1, "short_name": "AVL"}],
        "elements": rows,
    }


class PriceWatchTests(unittest.TestCase):
    def test_verified_row_uses_only_next_event(self):
        board = load_price_watch(feed([player()]), now=NOW)
        self.assertTrue(board["available"])
        self.assertEqual(board["seconds_until_update"], 21600)
        self.assertEqual(board["timing_source"], "official_api")
        self.assertEqual(board["fallers"], [])
        self.assertEqual(board["risers"], [{"id": 1, "name": "Official player 1", "team": "AVL",
            "price": 4.7, "progress": -58.0, "expected_progress": 105.2,
            "likelihood": 3, "delta": None, "trend": None}])

    def test_rank_top_five_each_direction(self):
        rows = [player(i, 100 + i) for i in range(1, 9)]
        rows += [player(i, -100 - i) for i in range(9, 17)]
        board = load_price_watch(feed(rows), now=NOW)
        self.assertEqual([r["id"] for r in board["risers"]], [8, 7, 6, 5, 4])
        self.assertEqual([r["id"] for r in board["fallers"]], [16, 15, 14, 13, 12])

    def test_ignore_uncalibrated_locked_missing_and_invalid_projection(self):
        board = load_price_watch(feed([
            player(1, price_change_locked_until="2026-12-14T01:00:00Z"),
            player(2, price_change_calibrating=True), player(3, can_transact=False),
            player(4, "NaN"), player(5, price_change_projections=[]),
            player(6, price_change_percent=None), player(7),
        ]), now=NOW)
        self.assertEqual([r["id"] for r in board["risers"]], [7])

    def test_missing_or_stale_snapshot_does_not_report_predictions(self):
        for updated in ("2026-12-13T17:14:00Z", "2026-12-13T18:02:01Z", "2026-12-13T17:59:00", None):
            with self.subTest(updated=updated):
                board = load_price_watch(feed([player()], updated=updated), now=NOW)
                self.assertFalse(board["available"])
                self.assertEqual(board["reason"], "snapshot_stale_or_missing")
                self.assertEqual(board["risers"], [])

    def test_stale_duplicate_unsorted_or_naive_deadline_never_reuses_old_offset(self):
        for deadlines in (["2026-12-13T00:00:00Z", "2026-12-14T00:00:00Z"],
                          ["2026-12-15T00:00:00Z", "2026-12-14T00:00:00Z"],
                          ["2026-12-14T00:00:00Z"] * 2, ["2026-12-14T00:00:00"]):
            with self.subTest(deadlines=deadlines):
                board = load_price_watch(feed([player()], deadlines=deadlines), now=NOW)
                self.assertFalse(board["available"])
                self.assertEqual(board["timing_source"], "official_schedule")
                self.assertEqual(board["risers"], [])

    def test_summer_schedule_follows_london_not_utc(self):
        board = load_price_watch({}, now=datetime(2026, 8, 30, 18, tzinfo=timezone.utc))
        self.assertEqual(board["next_update_at"], "2026-08-31T00:00:00+01:00")
        self.assertEqual(board["seconds_until_update"], 18000)
        self.assertEqual(board["timing_source"], "official_schedule")

    def test_load_once_only_when_needed(self):
        accesses = []
        def fallback(url):
            accesses.append(url)
            return feed([player()])
        self.assertTrue(load_price_watch({}, now=NOW, fetch_json=fallback)["available"])
        self.assertTrue(load_price_watch(feed([player()]), now=NOW, fetch_json=fallback)["available"])
        self.assertEqual(accesses, [SOURCE])

    def test_failed_optional_load_preserves_clear_unavailable(self):
        def fallback(url):
            raise TimeoutError("not available")
        self.assertFalse(load_price_watch({}, now=NOW, fetch_json=fallback)["available"])

    def test_zero_is_valid_but_not_a_directional_candidate(self):
        board = load_price_watch(feed([player(projected=0)]), now=NOW)
        self.assertTrue(board["available"])
        self.assertEqual(board["status"], "No directional projections")
        self.assertEqual(board["risers"], [])
        self.assertEqual(board["fallers"], [])

    def test_duplicate_ids_do_not_repeat_conflicting_rows(self):
        board = load_price_watch(feed([player(), player()]), now=NOW)
        self.assertFalse(board["available"])
        self.assertEqual(board["reason"], "duplicate_player")

    def test_bounds_reject_oversized_player_list_and_naive_run_clock(self):
        self.assertFalse(load_price_watch(feed([{}] * 2001), now=NOW)["available"])
        with self.assertRaises(ValueError):
            load_price_watch({}, now=NOW.replace(tzinfo=None))
