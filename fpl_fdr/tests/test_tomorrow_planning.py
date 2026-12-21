import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock
from fpl_fdr.planning import tomorrow_window, page, export
from fpl_fdr.config import load
from fpl_fdr.drive import Drive


class TomorrowPlanningTests(unittest.TestCase):
    def fixture(self):
        teams = [{"id":i, "name":f"Club {i:02}", "short_name":f"C{i}"} for i in range(1,21)]
        from datetime import datetime, timedelta, timezone
        rows = []
        for week in range(15, 25):
            for t in teams:
                dt = datetime(2026,12,13,15,tzinfo=timezone.utc) + timedelta(days=7*(week-15))
                rows.append(dict(team_id=t["id"], gameweek=week, opponent="FUT", venue="H",
                                 kickoff=dt.isoformat(), overall_fdr=1+t["id"]/5,
                                 projected_goals=1+t["id"]/20, cs_probability=t["id"]/50))
        rows += [dict(rows[0], opponent="OLD", kickoff="2026-12-12T15:00:00Z"),
                 dict(rows[0], opponent="PLAYED", finished=True),
                 dict(rows[0], opponent="LIVE", started=True)]
        return dict(season="2026-27", as_of_utc="2026-12-12T16:00:00Z",
                    teams=teams, rows=rows, gameweeks=list(range(1,39)),
                    events=[dict(id=w, finished=w<15) for w in range(1,39)],
                    supplemental_schedule={"events":[{"opponent":"CUP ONLY"}]})

    def test_cutoff_and_eight_gameweeks(self):
        p=self.fixture()
        cutoff,weeks,rows=tomorrow_window(p)
        self.assertEqual(cutoff.isoformat(),"2026-12-13T00:00:00-05:00")
        self.assertEqual(weeks,list(range(15,23)))
        self.assertEqual(len(rows),160)
        self.assertTrue(all(r["opponent"]=="FUT" for r in rows))

    def test_html_only_future_and_clickable_columns(self):
        p=self.fixture()
        doc=page(p,{"badges":{},"background":"data:image/png;base64,AAAA"},load()["presentation"],"FDR","fdr","overall_fdr")
        self.assertIn("From 13 Dec 2026 ET",doc)
        self.assertIn('data-sort="gw15"',doc)
        self.assertIn('data-sort="average"',doc)
        for text in ("OLD [H]","PLAYED [H]","LIVE [H]","CUP ONLY",'data-sort="gw23"'):
            self.assertNotIn(text,doc)

    def test_browser_planning_exports_and_sort(self):
        import os
        if os.getenv("FPL_FDR_TEST_BROWSER") != "1":
            self.skipTest("browser regression runs in CI")
        from fpl_fdr.assets import load as load_assets
        from playwright.sync_api import sync_playwright
        p=self.fixture()
        config=load()["presentation"]
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            assets=load_assets(None,root/"assets",[],config)
            manifest=export(p,assets,root,config)
            self.assertEqual(len(manifest),3)
            self.assertTrue(all(m["weeks"]==list(range(15,23)) for m in manifest))
            with sync_playwright() as play:
                options={"headless":True,"args":["--no-sandbox"]}
                if os.getenv("FPL_FDR_CHROMIUM"):
                    options["executable_path"]=os.environ["FPL_FDR_CHROMIUM"]
                browser=play.chromium.launch(**options)
                tab=browser.new_page()
                tab.set_content((root/"01-next-8-fdr.html").read_text())
                header=tab.locator('th[data-sort="gw15"]')
                header.click()
                self.assertEqual(tab.locator("tbody tr").first.get_attribute("data-name"),"Club 01")
                header.click()
                self.assertEqual(tab.locator("tbody tr").first.get_attribute("data-name"),"Club 20")
                browser.close()

    def test_annual_only_presentation_and_internal_state(self):
        from fpl_fdr.planning import VIEWS
        d=Drive.__new__(Drive);d.root="root";d.year="2026";d.files=Mock()
        d.folder=Mock(side_effect=lambda parent,name:name)
        d.find=Mock(return_value=None);d.execute=Mock()
        d.upload=Mock(side_effect=lambda parent,path:{"id":path.name,"name":path.name})
        with tempfile.TemporaryDirectory() as temp:
            out=Path(temp)
            for slug,*_ in VIEWS:
                for suffix in (".png",".html","-caption.txt","-hashtags.txt"):
                    (out/(slug+suffix)).write_text("test")
            state=out/"state.json";state.write_text("{}")
            (out/"forecasts.json").write_text("{}")
            result=d.publish_planning(out,"2026-27",state,summary_report={"status":"generated"})
            annual=[c.args[1].name for c in d.upload.call_args_list if c.args[0]=="2026"]
            self.assertEqual(len(annual),12)
            self.assertTrue(all(Path(n).suffix in (".png",".html",".txt") for n in annual))
            self.assertEqual({c.args[1].name for c in d.upload.call_args_list if c.args[0]=="INTERNAL"},
                             {"state-2026-27.json","publication-2026.json"})
            self.assertEqual(len(result["files"]),12)
            self.assertEqual(result['delivery_contract'],'planning-v1')
            self.assertEqual(result['internal_state']['name'],'state-2026-27.json')
