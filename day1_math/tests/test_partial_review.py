import unittest

from day1_math.ingestion.original_day3_feature_evidence import (
    forecast_fixtures, settled_roster, _unfinished_prior_fixtures,
)


class PartialReviewTests(unittest.TestCase):
    def setUp(self):
        self.boot = {"events": [{"id": 15, "finished": False, "data_checked": False}],
                     "elements": [{"id": 1, "minutes": 135, "starts": 2,
                                   "defensive_contribution": 12, "status": "i"}]}
        self.events = {14: {"elements": [{"id": 1, "stats": {
            "minutes": 90, "starts": 1, "defensive_contribution": 8}}]}}
        self.fixtures = [
            {"event": 14, "started": True, "finished": False},
            {"event": 15, "started": True, "finished": True},
            {"event": 15, "started": True, "finished_provisional": True},
            {"event": 15, "started": False},
            {"event": 16}, {"event": None},
        ]

    def test_mixed_review_excluded_as_a_unit_and_older_errors_preserved(self):
        filtered = forecast_fixtures(self.boot, self.fixtures, 16)
        self.assertEqual([f["event"] for f in filtered], [14, 16, None])
        self.assertEqual(_unfinished_prior_fixtures(filtered, 16, set()), self.fixtures[:1])
        self.assertEqual(len(self.fixtures), 6)

    def test_final_path_unchanged_only_after_score_lock(self):
        self.boot["events"][0]["finished"] = True
        self.assertEqual(len(forecast_fixtures(self.boot, self.fixtures, 16)), 3)
        self.boot["events"][0]["data_checked"] = True
        self.assertIs(forecast_fixtures(self.boot, self.fixtures, 16), self.fixtures)

    def test_align_cumulative_features_without_changing_live_review(self):
        player = settled_roster(self.boot, self.events)["elements"][0]
        self.assertEqual(player, dict(id=1, minutes=90, starts=1,
                                      defensive_contribution=8, status="i"))
        self.assertEqual(self.boot["elements"][0]["minutes"], 135)

    def test_invalid_history_fails_closed(self):
        with self.assertRaisesRegex(ValueError, "No settled"):
            settled_roster(self.boot, {})
        self.boot["elements"][0]["minutes"] = 80
        with self.assertRaisesRegex(ValueError, "exceed"):
            settled_roster(self.boot, self.events)
