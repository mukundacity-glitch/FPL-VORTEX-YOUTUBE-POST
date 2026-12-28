import copy
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock
from fpl_fdr.display_windows import STEMS, rolling_view, club_fixture_view, competition_view, rotation_view
from fpl_fdr.drive import Drive


class DisplayWindowTests(unittest.TestCase):
    def payload(self):
        teams = [dict(id=1, name="Alpha", short_name="ALP"), dict(id=2,name="Beta",short_name="BET")]
        rows = []
        for week in range(15,25):
            for t in teams:
                rows.append(dict(team_id=t["id"],fixture_id=week,gameweek=week,
                    kickoff=(datetime(2026,12,13,15,tzinfo=timezone.utc)+timedelta(days=7*(week-15))).isoformat(),
                    opponent="OPP",venue="H",overall_fdr=2,rest_days=2.5))
        rows += [dict(rows[0],fixture_id=99,kickoff="2026-12-12T20:00:00Z"),
                 dict(rows[0],fixture_id=98,kickoff="2026-12-14T20:00:00Z",started=True)]
        cups = [dict(id="cup",type="EUROPE",team_codes=["ALP"],start_utc="2026-12-16T20:00:00Z",source="verified",venue="H"),
                dict(id="break",type="INTERNATIONAL",team_codes=["ALP"],start_utc="2026-12-19T20:00:00Z",source="verified"),
                dict(id="old",type="FA_CUP",team_codes=["ALP"],start_utc="2026-12-12T20:00:00Z",source="verified")]
        return dict(teams=teams,rows=rows,gameweeks=list(range(1,39)),events=[dict(id=w,finished=w<15) for w in range(1,39)],
                    as_of_utc="2026-12-12T17:00:00Z",supplemental_schedule={"events":cups})

    def test_rolling_tomorrow_and_original_payload_immutable(self):
        p=self.payload(); original=copy.deepcopy(p)
        view,weeks=rolling_view(p)
        self.assertEqual(weeks,list(range(15,23)))
        self.assertEqual(len(view["rows"]),16)
        self.assertEqual(view["display_from"],"2026-12-13T00:00:00-05:00")
        self.assertEqual(p,original)

    def test_exact_club_limits_with_double_and_blank_gameweeks(self):
        p = self.payload()
        extra = dict(p["rows"][0], fixture_id=700, kickoff="2026-12-14T15:00:00Z")
        p["rows"].append(extra)
        p["rows"] = [r for r in p["rows"] if not (r["team_id"] == 2 and r["gameweek"] == 16)]
        original = copy.deepcopy(p)
        for count, selector in ((6, lambda value: club_fixture_view(value, 6)), (8, rotation_view)):
            view, weeks = selector(p)
            for team in p["teams"]:
                games = [r for r in view["rows"] if r["team_id"] == team["id"]]
                self.assertEqual(len(games), count)
                self.assertEqual(games, sorted(games, key=lambda r: r["kickoff"]))
            self.assertIn(700, [r["fixture_id"] for r in view["rows"]])
            self.assertEqual(p, original)

    def test_six_known_matches_across_competitions_per_club(self):
        p=self.payload(); original=copy.deepcopy(p)
        view,weeks=competition_view(p)
        self.assertEqual(sum(r["team_id"]==1 for r in view["rows"]),5)
        self.assertEqual(sum(r["team_id"]==2 for r in view["rows"]),6)
        self.assertEqual({e["id"] for e in view["supplemental_schedule"]["events"]},{"cup","break"})
        self.assertTrue(all(r["rest_days"]==2.5 for r in view["rows"]))
        self.assertEqual(p,original)

    def test_annual_folder_eight_approved_boards_and_workbook(self):
        d=Drive.__new__(Drive);d.root="root";d.year="2026";d.files=Mock()
        d.folder=Mock(side_effect=lambda parent,name:name)
        d.find=Mock(return_value=None);d.execute=Mock()
        d.upload=Mock(side_effect=lambda parent,path:{"id":path.name,"name":path.name})
        with TemporaryDirectory() as temp:
            out=Path(temp)
            for slug in STEMS:
                for suffix in (".png","-caption.txt"):
                    (out/(slug+suffix)).write_text("test")
            (out/"FPL-FDR.html").write_text("test")
            (out/"FPL-FDR.xlsx").write_bytes(b"test workbook")
            state=out/"state.json";state.write_text("{}")
            (out/"forecasts.json").write_text("{}")
            result=d.publish_planning(out,"2026-27",state,summary_report={},stems=STEMS,combined_caption=True)
            annual=[c.args[1].name for c in d.upload.call_args_list if c.args[0]=="2026"]
            self.assertEqual(len(annual),2*len(STEMS)+2)
            self.assertEqual(set(annual),{s+x for s in STEMS for x in (".png","-caption.txt")} | {"FPL-FDR.html","FPL-FDR.xlsx"})
            self.assertEqual(result["delivery_contract"],"elite-dashboard-v4")


            for covered in (0, 9, 10):
                with self.subTest(covered=covered):
                    d.upload.reset_mock()
                    report = dict(market_board_scheduled=10, market_board_covered=covered)
                    result = d.publish_planning(out, "2026-27", state, summary_report=report,
                                                stems=STEMS, combined_caption=True)
                    held = {"05-market-intelligence.png", "05-market-intelligence-caption.txt"} if covered < 10 else set()
                    self.assertEqual(set(report.get("withheld_files", [])), held)
                    self.assertEqual({item["name"] for item in result["files"]}, set(annual) - held)
                    self.assertFalse(d.files.update.called)


if __name__=="__main__":
    unittest.main()
