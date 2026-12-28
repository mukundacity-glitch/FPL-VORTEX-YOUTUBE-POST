"""Past xG uses matched, officially settled fixtures and proven pre-match quotes."""
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from fpl_fdr.config import load
from fpl_fdr.market_comparison import closing_rates, compare
from fpl_fdr.market_board import page
from fpl_fdr.temporal import Snapshots

NOW = datetime(2026, 12, 15, tzinfo=timezone.utc)
BEFORE = "2026-12-12T11:00:00Z"
KICKOFF = "2026-12-12T15:00:00Z"
TEAMS = [dict(id=1, name="Alpha", short_name="ALP"), dict(id=2, name="Beta", short_name="BET")]
EVENTS = [dict(id=15, deadline_time="2026-12-12T12:00:00Z", finished=True, data_checked=True)]
GAME = dict(id=41, event=15, team_h=1, team_a=2, kickoff_time=KICKOFF,
            finished=True, started=True, team_h_score=1, team_a_score=0)
ACTUAL = dict(home=1, away=2, kickoff=KICKOFF, home_goals=1, away_goals=0, home_xg=3.0, away_xg=0.1)


def snapshot(store, time=BEFORE):
    odds = [dict(home_team="Alpha", away_team="Beta", commence_time=KICKOFF,
                 bookmakers=[dict(key="test", last_update=time,
                                  markets=[dict(key="h2h", outcomes=[
                                      dict(name="Alpha", price=2.1),
                                      dict(name="Draw", price=3.4),
                                      dict(name="Beta", price=3.6)])])])]
    return store.record("market_odds", odds, "https://example.com/odds", time, time)


class MarketComparisonTests(TestCase):
    def replay(self, root, *, games=None, actuals=None, events=None):
        return compare(TEAMS, EVENTS if events is None else events,
                       [GAME] if games is None else games,
                       [ACTUAL] if actuals is None else actuals, root, NOW, load(), str.lower)

    def test_predeadline_receipt_and_same_actual_fixture(self):
        with TemporaryDirectory() as root:
            store = Snapshots(Path(root))
            receipt = snapshot(store)
            snapshot(store, "2026-12-12T15:30:00Z")
            results = self.replay(store)
        self.assertEqual((results["covered"], results["expected"]), (1, 1))
        self.assertGreater(results["deltas"]["1"], 0)
        self.assertLess(results["deltas"]["2"], 0)
        self.assertEqual(results["matches"][0]["receipt_id"], receipt["receipt_id"])

    def test_unsettled_wrong_score_duplicate_or_unverified_do_not_fill_zero(self):
        with TemporaryDirectory() as root:
            store = Snapshots(Path(root))
            raw = snapshot(store, "2026-12-12T12:30:00Z")
            self.assertEqual(self.replay(store)["deltas"], {})
            self.assertIsNone(self.replay(store, events=[dict(EVENTS[0], data_checked=False)])["gameweek"])
            snapshot(store)
            self.assertEqual(self.replay(store, actuals=[dict(ACTUAL, home_goals=2)])["deltas"], {})
            self.assertEqual(self.replay(store, actuals=[ACTUAL, ACTUAL])["deltas"], {})
            self.assertEqual(self.replay(store, actuals=[dict(ACTUAL, home_xg=float("inf"))])["deltas"], {})
            self.assertEqual(self.replay(store, games=[GAME, dict(GAME, id=42, kickoff_time="2026-12-13T15:00:00Z")])["deltas"], {})

    def test_complete_closing_source_prefers_consistent_closing_baseline(self):
        raw = ("Div,Date,Time,HomeTeam,AwayTeam,FTHG,FTAG,AvgCH,AvgCD,AvgCA,AvgC>2.5,AvgC<2.5\n"
               "E0,12/12/2026,15:00,Alpha,Beta,1,0,2.1,3.4,3.6,1.9,2.0\n").encode()
        self.assertEqual(set(closing_rates(raw, TEAMS, [GAME], load(), str.lower)), {41})
        wrong = raw.replace(b"15:00", b"15:05")
        self.assertEqual(closing_rates(wrong, TEAMS, [GAME], load(), str.lower), {})
        with TemporaryDirectory() as root:
            store = Snapshots(Path(root))
            snapshot(store)
            seen = []
            def download(url):
                seen.append(url)
                return raw
            result = compare(TEAMS, EVENTS, [GAME], [ACTUAL], store, NOW, load(), str.lower, closing=download)
        self.assertEqual(seen, ["https://www.football-data.co.uk/mmz4281/2627/E0.csv"])
        self.assertEqual(result["source"], "Football-Data.co.uk closing consensus")
        self.assertEqual(len(result["deltas"]), 2)

    def test_only_the_club_panels_receive_the_new_column(self):
        data = dict(gameweek=16, rows=[dict(team_id=i, fixtures=0, covered=0, goals=None, cs=None) for i in (1,2)],
                    matches=[], covered=0, quote_as_of=None, one_x_two_only=0,
                    last_market=dict(gameweek=15, covered=1, expected=1,
                                     deltas={"1": 0.3, "2": -0.4}, source="Example closing consensus"))
        markup = page(data, TEAMS, {"badges": {}}, load()["presentation"], capture=True)
        self.assertEqual(markup.count("GW15 xG<br>vs market"), 1)
        self.assertIn("+0.30", markup)
        self.assertIn("−0.40", markup)
        self.assertIn("1/1 matches", markup)
        self.assertNotIn("Example closing consensus", markup)
        self.assertNotIn("market-delta", markup.split("Most likely scorelines", 1)[1])
        data["last_market"].update(source=None, covered=0, deltas={})
        pending = page(data, TEAMS, {"badges": {}}, load()["presentation"], capture=True)
        self.assertNotIn("GW15 xG<br>vs market", pending)
        self.assertIn("GW15 xG comparison pending", pending)
