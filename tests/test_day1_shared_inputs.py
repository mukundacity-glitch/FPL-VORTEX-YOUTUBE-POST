from datetime import datetime, timezone
import unittest
from vortex.day1_shared_inputs import complete_view, identities, project


class SharedInputsTest(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 12, 9, tzinfo=timezone.utc)
        self.p = {"metadata": {"season": "2026-27", "next_gameweek": 15,
                               "next_deadline_utc": "2026-12-12T13:30:00Z",
                               "settled_gameweeks": [14]},
                  "players": []}
        from vortex.day1_shared_inputs import PLAYER_FIELDS
        self.p["players"].append(dict.fromkeys(PLAYER_FIELDS) | {"player_id": 1, "team_id": 1,
                                                                "forecast": {"xpts": 99}})
        view = {"matches_played": 2,
                "totals": {"goals": {"value": 4, "matches": 2, "covered": 2},
                           "observed_xg": {"value": 1.4, "matches": 2, "covered": 1},
                           "clean_sheets": {"value": 0, "matches": 2, "covered": 2}},
                "per_match": {}}
        self.c = {"metadata": {"season": "2026-27", "settled_gameweeks": [14], "team_count": 20},
                  "teams": [{"team_id": i, "name": f"Club {i}", "short_name": "CLB",
                             "views": dict.fromkeys(("all", "home", "away"), view),
                             "next_five_gameweeks": [{"research_xpts": 99}]}
                            for i in range(1, 21)]}

    def project(self):
        return project(self.p, self.c, "2026-27", 15, self.now)

    def test_incomplete_stat_omitted_and_zero_preserved(self):
        result = self.project()
        self.assertEqual(result["clubs"][0]["views"]["all"]["totals"], {"goals": 4, "clean_sheets": 0})

    def test_research_exclusion(self):
        result = self.project()
        self.assertNotIn("forecast", result["players"][0])
        self.assertNotIn("next_five_gameweeks", result["clubs"][0])

    def test_cross_source_settlement_must_match(self):
        self.c["metadata"]["settled_gameweeks"] = [13]
        with self.assertRaisesRegex(ValueError, "settled"):
            self.project()

    def test_no_ambiguous_team_join(self):
        self.p["players"][0]["team_id"] = True
        with self.assertRaisesRegex(ValueError, "join"):
            self.project()

    def test_wrong_target_refused(self):
        self.p["metadata"]["next_gameweek"] = 14
        with self.assertRaisesRegex(ValueError, "preview gameweek"):
            self.project()

    def test_deadline_refused(self):
        self.p["metadata"]["next_deadline_utc"] = "2026-12-09T00:00:00Z"
        with self.assertRaisesRegex(ValueError, "deadline"):
            self.project()

    def test_duplicate_id_refused(self):
        with self.assertRaisesRegex(ValueError, "duplicate"):
            identities([{"id": 1}, {"id": 1}], "id")

    def test_no_match_is_not_zero(self):
        view = complete_view({"matches_played": 0,
                              "totals": {"goals": {"value": 0, "matches": 0, "covered": 0}},
                              "per_match": {}})
        self.assertEqual(view["totals"], {})

    def test_wrong_season(self):
        self.c["metadata"]["season"] = "2025-26"
        with self.assertRaisesRegex(ValueError, "season"):
            self.project()
