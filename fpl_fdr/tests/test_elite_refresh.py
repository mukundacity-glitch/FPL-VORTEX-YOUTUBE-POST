"""Targeted regression tests for elite refresh contracts."""
import unittest
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import Mock, patch
from copy import deepcopy
from tempfile import TemporaryDirectory
from pathlib import Path

from fpl_fdr import odds
from fpl_fdr.backtest import run_incumbent
from fpl_fdr.config import load
from fpl_fdr.display_windows import rotation_view
from fpl_fdr.elite_note import note_lines
from fpl_fdr.pipeline import single_forecast_archive


class EliteRefreshTests(unittest.TestCase):
    def test_rotation_starts_tomorrow_and_limits_eight_matches(self):
        from datetime import timedelta
        start = datetime(2026,12,13,15,tzinfo=timezone.utc)
        rows = [dict(team_id=1, fixture_id=i, gameweek=15+i//2,
                     kickoff=(start+timedelta(days=i)).isoformat()) for i in range(10)]
        rows += [dict(rows[0], fixture_id=99, kickoff="2026-12-12T20:00:00Z"),
                 dict(rows[0], fixture_id=98, started=True)]
        payload={"as_of_utc":"2026-12-12T17:00:00Z",
                 "events":[{"id":15,"deadline_time":"2026-12-12T11:00:00Z"}],
                 "rows":rows}
        view,weeks=rotation_view(payload)
        self.assertEqual(weeks,[15,16,17,18])
        self.assertEqual([r["fixture_id"] for r in view["rows"]], list(range(8)))
        self.assertTrue(view["rotation_view"])

    def test_fresh_quote_after_pipeline_start_and_stale_rejection(self):
        config=load()["market"]
        boot={"teams":[{"id":1,"name":"Alpha"},{"id":2,"name":"Beta"}]}
        kickoff="2026-12-13T15:00:00Z"
        fixtures=[{"id":1,"team_h":1,"team_a":2,"kickoff_time":kickoff,"started":False}]
        stamp="2026-12-12T11:08:00Z"
        event={"home_team":"Alpha","away_team":"Beta","commence_time":kickoff,
               "bookmakers":[{"markets":[
                   {"key":"h2h","last_update":stamp,"outcomes":[{"name":"Alpha","price":2.1},{"name":"Draw","price":3.4},{"name":"Beta","price":3.8}]},
                   {"key":"totals","last_update":stamp,"outcomes":[{"name":"Over","price":1.9,"point":2.5},{"name":"Under","price":1.95,"point":2.5}]}]}]}
        client=Mock()
        client.feed.return_value=SimpleNamespace(data=[event],as_of_utc="2026-12-12T11:09:00Z")
        now=datetime(2026,12,12,11,0,tzinfo=timezone.utc)
        with patch.dict("os.environ",{"ODDS_API_KEY":"mock-test-key"}):
            result,_=odds.collect(client,boot,fixtures,now,config,str.casefold)
            self.assertIn(1,result)
            self.assertAlmostEqual(sum(result[1]["probabilities"][:3]),1.)
            self.assertTrue(client.feed.call_args.kwargs["force_refresh"])
            self.assertFalse(client.feed.call_args.kwargs["allow_stale"])
            stale=deepcopy(event)
            for market in stale["bookmakers"][0]["markets"]:
                market["last_update"]="2026-12-12T10:00:00Z"
            client.feed.return_value=SimpleNamespace(data=[stale],as_of_utc="2026-12-12T11:09:00Z")
            self.assertEqual(odds.collect(client,boot,fixtures,now,config,str.casefold)[0],{})

    def test_single_incumbent_backtest_wdl_and_no_challenger(self):
        rows=[{"fixture_id":1,"gameweek":1,"home_goals":2,"away_goals":0,
               "baseline_home_xg":2.5,"baseline_away_xg":.5},
              {"fixture_id":2,"gameweek":2,"home_goals":0,"away_goals":1,
               "baseline_home_xg":2.5,"baseline_away_xg":.5}]
        with TemporaryDirectory() as directory:
            report,_=run_incumbent(rows,load(),Path(directory))
            self.assertEqual(report["selected"],"baseline")
            self.assertEqual(set(report["metrics"]),{"baseline"})
            self.assertEqual(report["metrics"]["baseline"]["wdl_hits"],1)
            self.assertEqual(report["metrics"]["baseline"]["wdl_accuracy"],.5)

    def test_two_line_notes_distinguish_quotes_and_replays(self):
        p={"as_of_utc":"2026-12-12T11:10:00Z","rows":[{"fixture_id":1},{"fixture_id":2}],
           "backtest":{"fixtures":2,"gameweeks":[1,2],"metrics":{"baseline":{
             "wdl_hits":1,"wdl_accuracy":.5,"goals_rmse":1.2,"cs_brier":.2}}}}
        note=note_lines(p,"rotation")
        self.assertEqual(len(note),2)
        self.assertIn("model-only",note[1])
        self.assertIn("50% (1/2)",note[1])
        p["rows"][0].update(market_weight=.2,market_as_of_utc="2026-12-12T11:08:00Z")
        self.assertIn("1/2 FX",note_lines(p,"rotation")[1])


    def test_live_single_archive_event_deadlines(self):
        events = {e["id"]: e for e in [{"id":15,"deadline_time":"2026-12-12T13:30:00Z"},
                                      {"id":16,"deadline_time":"2026-12-19T13:30:00Z"}]}
        fixtures = [{"id":i,"event":gw,"team_h":1,"team_a":2,
                     "kickoff_time":"2026-12-19T15:00:00Z"} for i,gw in [(1,15),(2,16),(3,None)]]
        ledger = {str(i):{"prediction":{"home_xg":1.3}} for i in (1,2,3)}
        now=datetime(2026,12,12,14,tzinfo=timezone.utc)
        result=single_forecast_archive(fixtures,events,ledger,now,True)
        self.assertEqual(set(result),{"2"})
        self.assertEqual(result["2"]["deadline_utc"],"2026-12-19T13:30:00+00:00")
        self.assertEqual(result["2"]["production_model"],"baseline")
        self.assertEqual(single_forecast_archive(fixtures,events,ledger,now,False),{})


if __name__=="__main__":
    unittest.main()
