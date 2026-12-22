import gzip
import hashlib
import json
import unittest
from datetime import datetime, timezone

from vortex_hub.run import build
from vortex_hub.voices import name_index, read_calls

DEADLINE = "2026-12-26T11:00:00Z"
NOW = datetime(2026, 12, 22, tzinfo=timezone.utc)
# id, name, net transfers, ownership, xG, next five, expected minutes
PEOPLE = [(1, "Palmer", 80_000, 30.0, .6, 32, 88), (2, "Saka", -90_000, 40.0, .02, 8, 20),
          (3, "Gordon", 120_000, 2.0, .01, 5, 80), (4, "Rice", -10, 25.0, .5, 30, 90),
          (5, "Watkins", 0, 1.0, .1, 10, 80)]


def fake_feeds(target=DEADLINE):
    """A small FPL API and data hub so everything runs without the internet."""
    tables = {
        "player_gameweek": [{"player_id": i, "gameweek": 17, "team_id": 1, "expected_minutes": m,
                             "fixture_count": 1, "expected_goals": g, "expected_assists": .1,
                             "gameweek_expected_points": n / 5, "position": "MID"} for i, _, _, _, g, n, m in PEOPLE],
        "player_horizon": [{"player_id": p[0], "next_5_xpts": p[5]} for p in PEOPLE],
        "player_fixture": [{"player_id": p[0], "gameweek": 17, "fixture_id": 9, "team_id": 1,
                            "team_name": "Chelsea", "opponent_team_id": 2, "fixture_expected_points": p[5] / 5,
                            "player_clean_sheet_probability": .3} for p in PEOPLE],
        "team_fixture": [{"fixture_id": 9, "home_team_id": 1, "attack_fdr_home": 2.1, "defence_fdr_home": 2.4}],
    }
    body = json.dumps({"tables": tables}).encode()
    boot = {
        "events": [{"id": 16, "is_current": True, "is_next": False, "deadline_time": "2026-12-19T11:00:00Z"},
                   {"id": 17, "is_current": False, "is_next": True, "deadline_time": DEADLINE}],
        "teams": [{"id": 1, "short_name": "CHE"}],
        "elements": [{"id": i, "web_name": n, "team": 1, "element_type": 3, "now_cost": 80, "status": "a",
                      "selected_by_percent": str(own), "transfers_in_event": max(net, 0),
                      "transfers_out_event": max(-net, 0), "event_points": 4, "form": "3.0"}
                     for i, n, net, own, *_ in PEOPLE],
    }

    def get(url, raw=False):
        if url.endswith("json.gz"):
            return gzip.compress(body)
        if url.endswith("receipt.json"):
            return {"forecast_sha256": hashlib.sha256(body).hexdigest(), "target_deadline": target,
                    "calculated_at": "2026-12-22T00:00:00Z"}
        if url.endswith("bootstrap-static/"):
            return boot
        if "standings" in url:
            return {"standings": {"results": [{"entry": 7}]}}
        if url.endswith("picks/"):
            return {"active_chip": None, "picks": [{"element": 1}]}
        if url.endswith("transfers/"):
            return []
        raise OSError("offline")

    return get


class Hub(unittest.TestCase):
    def test_reading_calls(self):
        names = name_index([{"id": 1, "web_name": "Palmer"}, {"id": 2, "web_name": "Saka"}])
        self.assertEqual({2: "sell", 1: "buy"}, read_calls("Sell Saka and buy Palmer.", names))
        self.assertEqual({1: "avoid"}, read_calls("Palmer is not a buy", names))

    def test_buy_sell_hold(self):
        public, audit, _ = build("day2_bsh", now=NOW, get=fake_feeds(), pause=0)
        ids = {k: [r["id"] for r in v] for k, v in public["lists"].items()}
        self.assertEqual({"BUY": [1], "SELL": [2], "HOLD": [4], "AVOID": [3], "CHECK": []}, ids)
        self.assertIn("Projected points: GW17", " ".join(public["lists"]["BUY"][0]["why"]))
        for group in public["lists"].values():
            for player in group:
                self.assertIn(len(player["checks"]), (5, 6))
                keys = [c["key"] for c in player["checks"]]
                self.assertTrue({"fixtures", "net_transfers", "ownership"} <= set(keys))
                self.assertNotIn("price_signal", keys)  # no fresh price feed, so no price line
        self.assertEqual((0, 1, False), (audit["opinion_voices"], audit["top_managers"], audit["price_lines"]))
        self.assertNotRegex(json.dumps(public).lower(), r"youtube|podcast|expert|crowd|manager|opinion")

    def test_ban_is_not_an_automatic_sell(self):
        feeds = fake_feeds()
        saka = feeds("x/bootstrap-static/")["elements"][1]
        saka.update(status="s", news="Suspended for one match")
        public, _, _ = build("day2_bsh", now=NOW, get=feeds, pause=0)
        self.assertEqual([], public["lists"]["SELL"])
        self.assertEqual([2], [r["id"] for r in public["lists"]["CHECK"]])
        self.assertIn("Suspended for one match", " ".join(public["lists"]["CHECK"][0]["why"]))

    def test_other_content_is_only_config(self):
        public, _, _ = build("top_xg", now=NOW, get=fake_feeds())
        self.assertEqual([1, 4, 5, 2, 3], [r["id"] for r in public["lists"]["TOP"]])

    def test_old_forecast_is_refused(self):
        with self.assertRaises(SystemExit):
            build("top_xg", now=NOW, get=fake_feeds("2026-12-19T11:00:00Z"))


if __name__ == "__main__":
    unittest.main()
