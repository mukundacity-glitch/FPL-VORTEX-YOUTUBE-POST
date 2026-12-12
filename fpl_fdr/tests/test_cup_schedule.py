import unittest
from datetime import datetime, timezone
from types import SimpleNamespace
from fpl_fdr.cup_schedule import parse_fa, espn_events, merge_listings, uefa_events
from fpl_fdr.schedule import collect
from fpl_fdr.config import load
from unittest.mock import patch

NOW=datetime(2026,12,12,15,tzinfo=timezone.utc)
TEAMS=[{"id":1,"name":"Arsenal","short_name":"ARS"},
       {"id":2,"name":"Leeds","short_name":"LEE"},
       {"id":3,"name":"Crystal Palace","short_name":"CRY"}]
HTML=b"""<table><tr><th colspan="7">Saturday 9 January 2027</th></tr>
<tr><td>15:00</td><td>6</td><td><a>Leeds United AFC</a></td><td>VS</td><td>Crystal Palace</td></tr>
<tr><td>19:45</td><td>25</td><td>Bradford City</td><td>VS</td><td>Arsenal</td></tr></table>"""

class CupScheduleTests(unittest.TestCase):
    def test_fa_domestic_draw_even_when_odds_inactive(self):
        rows=parse_fa(HTML,TEAMS,NOW,"https://www.thefa.com/competitions/thefacup/fixtures",NOW.isoformat())
        self.assertEqual({e["team_codes"][0] for e in rows},{"ARS","LEE","CRY"})
        self.assertTrue(all(e["competition_code"]=="FAC" for e in rows))
        self.assertEqual(next(e for e in rows if e["team_codes"]==["ARS"])["venue"],"A")
        self.assertEqual(rows[0]["start_utc"],"2027-01-09T15:00:00+00:00")
        copy=dict(rows[0],id="espn",source_provider="ESPN")
        self.assertEqual(merge_listings(rows,[copy]),rows)

    def test_official_uefa_schedule_preserves_dated_competitions(self):
        class Client:
            def feed(self, name, url, kind, validate, **kw):
                params = kw["params"]
                cid = params["competitionId"]
                data = [{"id":str(cid), "competition":{"id":cid}, "seasonYear":"2027",
                    "status":"UPCOMING","kickOffTime":{"dateTime":"2027-01-20T20:00:00Z"},
                    "homeTeam":{"internationalName":"Arsenal FC"},
                    "awayTeam":{"internationalName":"Real Madrid"}}]
                validate(data)
                return SimpleNamespace(data=data,stale=False,as_of_utc=NOW.isoformat())
        rows, status = uefa_events(Client(),TEAMS,NOW)
        self.assertEqual({e["competition_code"] for e in rows},{"UCL","UEL","UEC"})
        self.assertTrue(all(e["start_utc"]=="2027-01-20T20:00:00+00:00" for e in rows))
        self.assertTrue(all(e["team_codes"]==["ARS"] and e["source_provider"]=="UEFA" for e in rows))
        self.assertTrue(all("pagination complete" in x for x in status.values()))

    def test_independent_scoreboard_on_no_odds_key(self):
        class Client:
            def feed(self,name,url,kind,validate,**kw):
                if "eng.fa" not in url:
                    raise RuntimeError("unavailable")
                self.kw=kw
                data={"leagues":[{"slug":"eng.fa"}],"events":[
                    {"id":"1","competitions":[{"date":"2027-01-09T15:00:00Z",
                    "status":{"type":{"state":"pre"}},"competitors":[
                    {"homeAway":"home","team":{"displayName":"Leeds United"}},
                    {"homeAway":"away","team":{"displayName":"Crystal Palace"}}]}]}]}
                validate(data)
                return SimpleNamespace(data=data,stale=False,as_of_utc=NOW.isoformat())
            def request(self,url,**kw):
                return HTML
        with patch.dict("os.environ",{"ODDS_API_KEY":"","FPL_FDR_SCHEDULE_URL":""}):
            result,status=collect(Client(),TEAMS,NOW,load()["schedule"])
        self.assertEqual(len(result["events"]),3)
        self.assertEqual({e["source_provider"] for e in result["events"]},{"The FA"})
        self.assertIn("coverage incomplete",status)
        self.assertEqual(result["complete_club_coverage"],[])
