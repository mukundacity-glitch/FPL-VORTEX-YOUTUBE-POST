from types import SimpleNamespace
import unittest

from day2.defcon_slide import board, narration, render, verify


def sample():
    events = [dict(id=i, finished=i <= 4, data_checked=i <= 4) for i in range(1, 6)]
    players = [dict(id=i, first_name="Test", second_name=str(i), web_name=f"Name {i}",
                    element_type=2, now_cost=45, status="d",
                    chance_of_playing_next_round=75) for i in range(1, 23)]
    def weekly(gw):
        if gw == 5:
            raise AssertionError("a provisional gameweek must not be requested")
        return {"elements": [
            {"id": p["id"], "stats": dict(defensive_contribution=p["id"] + gw if gw != 3 else 0,
                                         minutes=(0 if gw == 3 else 90) if gw != 4 else 180,
                                         starts=(0 if gw == 3 else 1) if gw != 4 else 2)}
            for p in players]}
    forecasts = {22: SimpleNamespace(next_minutes=74, start_probability=.81)}
    return dict(events=events, elements=players), forecasts, weekly


class DefconTests(unittest.TestCase):
    def test_rates_rounds_and_starts(self):
        b, f, weekly = sample()
        packet = board(b, f, 6, fetch=weekly)
        first = packet["rows"][0]
        self.assertEqual(packet["headers"], ["GW1–GW2", "GW3", "GW4"])
        self.assertEqual([r["id"] for r in packet["rows"]], list(range(22, 2, -1)))
        self.assertEqual((first["average"], first["previous"], first["latest"]), (23.5, 0, 26))
        self.assertEqual((first["minutes"], first["starts"]), (90, 3))
        speech, anchors = narration(packet)
        self.assertEqual(len(anchors), 3)
        self.assertIn("74 minutes", speech)
        self.assertIn("75 percent chance of playing", speech)
        verify(packet, [8, 16, 26], 40)
        with self.assertRaises(ValueError):
            verify(packet, [8, 8, 26], 40)
        html = render(packet, [8, 16, 26], 40, lambda _: {})
        self.assertEqual(html.count('data-rank='), 20)
        self.assertEqual(html.count('class="row focus"'), 3)
        self.assertIn("$4.5M|DEF", html)
        self.assertIn(">DOUBT<", html)
        self.assertIn(">3/4<", html)

    def test_no_fake_zero_or_provisional_when_unavailable(self):
        b, f, fetch = sample()
        def missing(gw):
            data = fetch(gw)
            if gw == 4:
                del data["elements"][-1]["stats"]["defensive_contribution"]
            return data
        packet = board(b, f, 6, fetch=missing)
        row = next(r for r in packet["rows"] if r["id"] == 22)
        self.assertIsNone(row["latest"])
        def unavailable(_):
            raise TimeoutError("not available")
        packet = board(b, f, 6, fetch=unavailable)
        self.assertEqual(packet["rows"], [])
        self.assertIn("settled official data", narration(packet)[0])
        verify(packet, [], 15)

    def test_provisional_week_automatically_advances_then_settles(self):
        b, f, fetch = sample()
        for p in b["elements"]:
            p["team"] = 3 if p["id"] == 22 else 1
        fixtures = [dict(event=5, finished=False, finished_provisional=True,
                         team_h=1, team_a=2, team_h_score=0, team_a_score=0),
                    dict(event=5, finished=False, finished_provisional=False,
                         team_h=3, team_a=4, team_h_score=None, team_a_score=None)]
        def live_fetch(gw):
            if gw != 5:
                return fetch(gw)
            data = fetch(4)
            data["elements"][-1]["stats"].update(defensive_contribution=0, minutes=0, starts=0)
            return data

        # A scoreless or future fixture cannot advance the snapshot.
        self.assertEqual(board(b, f, 6, fetch=fetch, fixtures=fixtures[1:])["n"], 4)
        self.assertEqual(board(b, f, 5, fetch=fetch, fixtures=fixtures)["n"], 4)
        packet = board(b, f, 6, fetch=live_fetch, fixtures=fixtures)
        self.assertEqual(packet["headers"], ["GW1–GW3", "GW4", "GW5"])
        self.assertEqual(packet["coverage"], (1, 2))
        self.assertTrue(packet["provisional"])
        pending = next(r for r in packet["rows"] if r["id"] == 22)
        self.assertIsNone(pending["latest"])
        self.assertEqual((pending["minutes"], pending["starts"], pending["minutes_weeks"]), (90, 3, 4))
        played = next(r for r in packet["rows"] if r["id"] == 21)
        self.assertEqual(played["minutes_weeks"], 5)
        # A double with one played and one pending match cannot enter usage averages yet.
        double = fixtures + [dict(event=5, finished=False, team_h=1, team_a=5)]
        partial = board(b, f, 6, fetch=live_fetch, fixtures=double)
        self.assertEqual(next(r for r in partial["rows"] if r["id"] == 21)["minutes_weeks"], 4)
        self.assertIn("1 of 2 fixtures", narration(packet)[0])
        self.assertIn("PROVISIONAL", render(packet, [8, 16, 26], 40, lambda _: {}))
        b["events"][-1].update(finished=True, data_checked=True)
        settled = board(b, f, 6, fetch=live_fetch, fixtures=fixtures)
        self.assertEqual(settled["n"], 5)
        self.assertFalse(settled["provisional"])
