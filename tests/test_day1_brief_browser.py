"""Real Chromium checks for mobile, reduced motion, keyboard and review handoff."""
import ast
import base64
import json
import os
from pathlib import Path
import shutil
import tempfile
import unittest

from test_day1_brief import NOW, cards, snapshot
from vortex.day1_brief import build_brief, render_brief


class BriefBrowser(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from playwright.sync_api import sync_playwright
        cls.driver=sync_playwright().start()
        executable=os.environ.get('CHROMIUM_PATH') or shutil.which('chromium')
        cls.browser=cls.driver.chromium.launch(headless=True,
            **({'executable_path':executable} if executable else {}),args=['--no-sandbox'])

    @classmethod
    def tearDownClass(cls):
        cls.browser.close();cls.driver.stop()

    def page(self, width=1920, height=1080, reduced=False, **kwargs):
        context=self.browser.new_context(viewport=dict(width=width,height=height),
            reduced_motion='reduce' if reduced else 'no-preference')
        self.addCleanup(context.close)
        page=context.new_page()
        page.set_content(render_brief(build_brief(snapshot(),next_gw=10,now=NOW),cards=cards(),**kwargs))
        return page

    def test_desktop_and_mobile_have_no_overflow_or_clipped_agenda(self):
        for width,height in ((3840,2160),(1920,1080),(390,844),(320,740)):
            with self.subTest(width=width):
                page=self.page(width,height)
                self.assertEqual(page.locator('.agenda-card').count(),5)
                self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth'),width)
                screenshots=os.environ.get('DAY1_BRIEF_SCREENSHOT_DIR')
                if screenshots:
                    folder=Path(screenshots);folder.mkdir(parents=True,exist_ok=True)
                    page.screenshot(path=str(folder/f'brief-{width}.png'),full_page=True)
                for card in page.locator('.agenda-card').all():
                    box=card.bounding_box()
                    self.assertGreaterEqual(box['x'],0)
                    self.assertLessEqual(box['x']+box['width'],width)
                    self.assertTrue(card.evaluate('(e)=>e.scrollWidth<=e.clientWidth'))

    def test_keyboard_agenda_goes_to_real_review_and_no_motion_autoplays(self):
        page=self.page(390,844,reduced=True)
        page.keyboard.press('Tab');page.keyboard.press('Enter')
        self.assertEqual(page.evaluate('document.activeElement.id'),'gameweek-review')
        self.assertIn('16',page.locator('.score-grid').inner_text())
        self.assertFalse(page.evaluate('document.body.classList.contains("video")'))
        page.locator('#play').click()
        self.assertFalse(page.evaluate('document.body.classList.contains("video")'))

    def test_timed_handoff_is_ready_and_same_origin(self):
        timeline=dict(hook=0,brand=4,title=9,cards=[9,12,15,18,21],transition=24,handoff=25.5,end=26)
        child='<html><body id="actual-review">Verified review<script>window.__ready=true;window.__seek=t=>{document.body.dataset.seek=t}</script></body></html>'
        uri='data:text/html;base64,'+base64.b64encode(child.encode()).decode()
        page=self.page(timeline=timeline,review_uri=uri)
        page.wait_for_function('window.__ready===true')
        page.evaluate('(t)=>window.__setBriefTimeline(t,[])',timeline)
        page.evaluate('window.__seek(0)')
        self.assertEqual(page.locator('.brand').evaluate('(e)=>getComputedStyle(e).opacity'),'0')
        page.evaluate('window.__seek(10)')
        self.assertTrue(all(card.evaluate('(e)=>getComputedStyle(e).opacity') == '1'
                            for card in page.locator('.agenda-card').all()))
        page.evaluate('window.__seek(26)')
        self.assertEqual(page.locator('.handoff').evaluate('(e)=>getComputedStyle(e).opacity'),'1')
        self.assertEqual(page.evaluate('document.querySelector("iframe").contentDocument.body.dataset.seek'),'0')
        self.assertEqual(page.locator('.agenda-card.active').inner_text().splitlines()[1],'THE VALUE BOARD')

    def test_early_thoughts_cues_stay_inside_the_unchanged_intro_crop(self):
        from test_day1_brief import _early_sample
        from vortex.day1_intro_feature import choose_player, feature
        from vortex.day1_brief import build_opening

        boot, fixtures, history = _early_sample()
        brief = build_brief(snapshot(), next_gw=10, now=NOW)
        brief["headlineDilemma"] = "Old question?"
        png = ("data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0"
               "lEQVR42mP8/x8AAwMCAO+a/1sAAAAASUVORK5CYII=")
        picked = choose_player(boot, now=NOW)
        live = feature(boot, fixtures, picked, history, review=9, now=NOW,
                       name_for=lambda p: p["name"], photo=png, badge=png)
        live.update(clubShort="MCI", fixtures=[dict(gw=10, opponent="TOT", venue="H", rating=2)], weekly={10:4.7})
        _, agenda = build_opening(brief, cards(), bootstrap=boot, fixtures=fixtures,
                                  hook={"gameweek": 10}, live_feature=live,
                                  agenda_motion={"reviewPlayer":dict(live, points=12),
                                                 "matchups":[(png,"Leeds",png,"Chelsea"),
                                                             (png,"Liverpool",png,"Arsenal")]})
        timeline = dict(brand=15, title=17, cards=[19,21,23,25,27], question=14,
                        transition=29, handoff=30.5, end=31,
                        feature=dict(player=1, signal=3, chart=6, league=10),
                        agendaReview=[19.8,22.0],agendaFixtures=[23.5,25.0])
        page = self.browser.new_page(viewport={"width": 3840, "height": 2160})
        self.addCleanup(page.close)
        errors = []
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        logo = '<img alt="FPL Vortex logo" src="' + png + '">'
        page.set_content(render_brief(brief, cards=agenda, timeline=timeline, logo_html=logo))
        page.evaluate("(t)=>window.__setBriefTimeline(t,[])", timeline)
        page.evaluate("document.fonts.ready")
        seek = lambda t: page.evaluate("t=>window.__seek(t)",t)
        opacity = lambda sel: float(page.locator(sel).evaluate("(e)=>getComputedStyle(e).opacity"))
        seek(.98)
        self.assertEqual(opacity("#intro-player"), 0)
        self.assertEqual(page.locator(".early-board > .intro-logo").count(), 1)
        seek(1.7)
        self.assertEqual(opacity("#intro-player"), 1)
        photo = page.locator("#intro-player .intro-popup-photo")
        self.assertEqual(photo.evaluate("e=>getComputedStyle(e).backgroundColor"), "rgb(131, 188, 227)")
        self.assertEqual(photo.evaluate("e=>getComputedStyle(e).overflow"), "hidden")
        crest = photo.locator(".intro-popup-watermark").bounding_box()
        player = photo.locator(".vxh-portrait").bounding_box()
        block = photo.bounding_box()
        for box in (crest, player):
            self.assertGreaterEqual(box["x"], block["x"]-1)
            self.assertGreaterEqual(box["y"], block["y"]-1)
            self.assertLessEqual(box["x"]+box["width"], block["x"]+block["width"]+1)
            self.assertLessEqual(box["y"]+box["height"], block["y"]+block["height"]+1)
        mark = page.locator("#intro-player .intro-popup-brand img")
        self.assertEqual(mark.get_attribute("alt"), "FPL Vortex logo")
        title = page.locator("#intro-player .vxh-header h2").bounding_box()
        self.assertGreater(mark.bounding_box()["x"], title["x"] + title["width"])
        self.assertEqual(page.locator(".early-board > .intro-logo").count(), 0)
        tile = page.locator("#intro-player .vxh-fixture")
        self.assertEqual(tile.inner_text().splitlines(), ["GW10","TOT[H]","2","XPts 4.7"])
        self.assertEqual(tile.evaluate("e=>getComputedStyle(e).backgroundColor"), "rgb(135, 223, 189)")
        self.assertEqual(page.locator("#intro-review-player .intro-popup-photo").count(),0)
        self.assertEqual(opacity("#intro-signal"), 0)
        seek(5.99)
        self.assertEqual(opacity("#intro-chart"), 0)
        seek(7.2)
        self.assertEqual(opacity("#intro-chart"), 1)
        self.assertEqual(page.locator(".intro-bar b").all_text_contents(), ["-2","-1","0","1","2","3"])
        self.assertEqual(page.locator(".intro-bars strong").all_text_contents(), ["GW4","GW5","GW6","GW7","GW8","GW9"])
        left = page.locator("#intro-player").bounding_box()
        right = page.locator("#intro-chart").bounding_box()
        self.assertLess(left["x"] + left["width"], right["x"])
        for sel in ("#intro-early-title","#intro-brief-title",".intro-logo","#intro-player","#intro-chart"):
            box = page.locator(sel).bounding_box()
            self.assertGreaterEqual(box["y"], 300, sel)
            self.assertLessEqual(box["y"]+box["height"], 2160, sel)
        self.assertEqual(page.locator("#intro-player").get_by_text("19.2%", exact=True).count(), 1)
        self.assertEqual(page.locator("#intro-player").get_by_text("£7.6m", exact=True).count(), 1)
        self.assertTrue(page.locator(".early-board").get_by_text("£7.6m", exact=True)
                        .evaluate_all("rows=>rows.every(row=>row.closest('.intro-premium-card'))"))
        self.assertFalse(page.locator("#intro-review-player").is_visible())
        folder = os.environ.get("DAY1_BRIEF_SCREENSHOT_DIR")
        if folder:
            page.screenshot(path=str(Path(folder) / "day1-early-thoughts-chart-4k.png"))
        seek(11.5)
        self.assertEqual(opacity("#intro-league"), 1)
        self.assertEqual(page.locator("#intro-league b").inner_text(), "1")
        if folder:
            page.screenshot(path=str(Path(folder) / "day1-early-thoughts-league-4k.png"))
        seek(19.6)
        self.assertEqual(opacity(".agenda-card:first-child"), 1)
        self.assertEqual(opacity(".agenda-card:nth-child(2)"), 0)
        seek(16.5)
        self.assertEqual(opacity("#intro-player"), 1)
        seek(20.4)
        self.assertEqual(page.locator(".early-board > .intro-logo").count(), 1)
        self.assertEqual(opacity("#intro-review-player"),1)
        self.assertEqual(opacity("#intro-brief-side"),0)
        seek(22.0)
        self.assertFalse(page.locator("#intro-review-player").is_visible())
        seek(23.9)
        self.assertEqual(page.locator(".intro-matchup:not([hidden]) img").count(),2)
        self.assertEqual(page.locator(".intro-matchup:not([hidden]) img").first.get_attribute("alt"), "Leeds")
        seek(24.25)
        self.assertEqual(page.locator(".intro-matchup:not([hidden]) img").first.get_attribute("alt"), "Liverpool")
        seek(27.7)
        self.assertFalse(page.locator(".intro-matchup:not([hidden])").count())
        self.assertTrue(page.locator("#intro-brief-side p span").evaluate_all("(els)=>els.every(e=>e.scrollWidth<=e.clientWidth+2)"))
        self.assertEqual(opacity("#intro-player"), 0)
        self.assertEqual(opacity("#intro-brief-title"), 1)
        self.assertEqual(page.locator("#intro-analysis").inner_text(), "VORTEX ANALYSIS")
        seek(.3)
        self.assertEqual(page.locator(".early-board > .intro-logo").count(), 1)
        seek(5.2)
        self.assertEqual(page.locator("#intro-player .intro-popup-brand .intro-logo").count(), 1)
        self.assertFalse(errors)

    def test_review_metrics_chip_art_and_pitch_stay_in_video_crop(self):
        import subprocess
        import sys
        from vortex.day1_review_header import apply_review_header, review_metrics

        with tempfile.TemporaryDirectory() as directory:
            subprocess.run([sys.executable, "tools/hero_card_audit/build_harness.py", directory],
                           capture_output=True, check=True)
            base = (Path(directory) / "harness.html").read_text()
            original = json.loads((Path(directory) / "vx.json").read_text())
            raw = (Path(directory) / "vx.json").read_text()
            # Exercise a legal five-midfield XI, at the actual review coordinates.
            for i, player in enumerate(original["starters"]):
                row = ("GK", "DEF", "DEF", "DEF", "MID", "MID", "MID", "MID", "MID", "FWD", "FWD")[i]
                player["pos"] = row
                player["pitch_y"] = {"GK":16, "DEF":38, "MID":58, "FWD":74}[row]
            for row, span in (("GK",0),("DEF",64),("MID",80),("FWD",39)):
                players = [p for p in original["starters"] if p["pos"] == row]
                for i, player in enumerate(players):
                    player["pitch_x"] = 50 if len(players)==1 else 50-span/2+span*i/(len(players)-1)
            page_html = base.replace(raw, json.dumps(original))
            css = Path("vortex/day1_review_panels.css").read_text()
            page_html = page_html.replace("</head>", "<style>"+css+"</style></head>")
            snapshot = {"gw":9,"picks":{"entry_history":{"event":9,"value":1034,"bank":27}}}
            page_html = apply_review_header(page_html, review_metrics(snapshot,next_gw=10,verified_next_transfers=2),
                                            [{"name":"wildcard","event":4}])
            page = self.browser.new_page(viewport={"width":3840,"height":2160})
            self.addCleanup(page.close)
            errors=[]
            page.on("pageerror", lambda exc: errors.append(str(exc)))
            page.set_content(page_html)
            page.wait_for_function("window.__ready===true")
            page.evaluate("window.__seek(0)")
            self.assertEqual(page.locator(".pitchBackdrop").evaluate("(e)=>getComputedStyle(e).opacity"),"0")
            page.evaluate("(t)=>window.__seek(t)", original["metrics_t"]+3)
            self.assertEqual(page.locator(".vx-rv-metric b").all_text_contents(),["£103.4m","£2.7m","2"])
            self.assertEqual(page.locator(".vx-chip-code").all_text_contents(),["WC","TC","BB","FT"])
            self.assertEqual(page.locator(".vx-chip-art svg").count(),4)
            self.assertEqual(page.locator(".mini").count(),4)
            self.assertEqual(page.locator("#players .playerCard").count(),11)
            size = page.locator(".pitchSvg").bounding_box()
            self.assertAlmostEqual(size["width"]/size["height"],2512/1978,places=2)
            bench = page.locator(".left .benchPanel").bounding_box()
            self.assertGreaterEqual(bench["x"],size["x"])
            self.assertLessEqual(bench["x"]+bench["width"],size["x"]+size["width"])
            for sel in (".vx-review-metrics",".vx-chip-heading",".pitchShell",".left .benchPanel"):
                box=page.locator(sel).bounding_box()
                self.assertGreaterEqual(box["y"],396,sel)
                self.assertLessEqual(box["y"]+box["height"],2084,sel)
            mids = [page.locator(f'#vxp_{p["id"]}') for p in original["starters"] if p["pos"]=="MID"]
            self.assertEqual(len(mids),5)
            bounds=sorted((m.bounding_box() for m in mids),key=lambda b:b["x"])
            self.assertTrue(all(a["x"]+a["width"]<b["x"] for a,b in zip(bounds,bounds[1:])))
            self.assertFalse(errors)
            if folder := os.environ.get("DAY1_BRIEF_SCREENSHOT_DIR"):
                page.screenshot(path=str(Path(folder) / "day1-review-pitch-and-header-4k.png"))

    def test_approved_spotlight_uses_named_beat_and_fits_scene_two_crop(self):
        import subprocess
        import sys
        from vortex.day1_spotlight import spotlight_markup

        assembly = ast.parse(Path("vortex/day1_broadcast.py").read_text())
        slots = {node.targets[0].id: ast.literal_eval(node.value)
                 for node in assembly.body if isinstance(node, ast.Assign)
                 and isinstance(node.targets[0], ast.Name)
                 and node.targets[0].id in {"CONTENT_HEIGHT", "CONTENT_TOP", "SCENES"}}
        review_css = Path("vortex/day1_review_panels.css").read_text()
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            subprocess.run([sys.executable, "tools/hero_card_audit/build_harness.py", directory],
                           capture_output=True, check=True)
            source = (path / "harness.html").read_text()
            old = (path / "vx.json").read_text()
            review = json.loads(old)
            player = review["starters"][0]
            player["card"]["spotlight_stats"] = [
                {"label": "GOALS CONCEDED PER 90", "value": "0.80"},
                {"label": "CLEAN SHEETS", "value": "7"},
            ]
            player["card"]["recent_matches"] = [
                {"gw": g, "opponent": "LIV", "venue": "H", "points": value, "dnp": i == 3}
                for i, (g, value) in enumerate(zip([5, 6, 6, 7, 8, 9], [-1, 8, 1, 0, 2, 10]))
            ]
            css, js = spotlight_markup()
            actual = source.replace(old, json.dumps(review))
            self.assertNotEqual(source, actual)
            actual = actual.replace("</head>", f"<style>{review_css}</style>" + css + "</head>")
            actual = actual.replace("</body>", js + "</body>")
            page = self.browser.new_page(viewport={"width": 3840, "height": 2160})
            self.addCleanup(page.close)
            errors = []
            page.on("pageerror", lambda exc: errors.append(str(exc)))
            page.set_content(actual)
            page.wait_for_function("window.__ready === true")
            board = page.locator("#vxApprovedSpotlight")
            page.evaluate("window.__seek(4.8)")
            self.assertEqual(board.get_attribute("data-open"), "false")
            self.assertEqual(page.locator(".playerCard.vx-focus").count(), 1)
            page.evaluate("window.__seek(5.01)")
            self.assertEqual(board.get_attribute("data-open"), "true")
            self.assertFalse(page.locator('.vxsp-chart text[visibility="visible"]').count())
            page.evaluate("window.__seek(8)")
            self.assertEqual(page.locator('.vxsp-chart text[visibility="visible"]').all_text_contents(),
                             ['-1', '8', '1', '0', '2', '10'])
            self.assertEqual(page.locator(".vxsp-chart").get_by_text("DNP", exact=True).count(), 1)
            self.assertIn("20 PTS TOTAL", page.locator(".vxsp-chart").text_content())
            _, _, top, bottom = slots["SCENES"]["gw_review"]
            for selector in ("#vxApprovedSpotlight", ".vxsp-card", ".vxsp-chart", ".vxsp-note"):
                box = page.locator(selector).bounding_box()
                self.assertGreaterEqual(box["y"], top * 2)
                self.assertLessEqual(box["y"] + box["height"], bottom * 2)
            self.assertEqual(page.evaluate("document.querySelector('.vxsp-card .vxh-header h2').innerText").upper(), "RAYA")
            screenshots = os.environ.get("DAY1_BRIEF_SCREENSHOT_DIR")
            if screenshots:
                path = Path(screenshots)
                page.screenshot(path=str(path / "day1-spotlight-4k.png"))
                crop = page.screenshot(clip={"x": 0, "y": top*2, "width": 3840, "height": (bottom-top)*2})
                width = 640 * slots["CONTENT_HEIGHT"] / (bottom-top)
                height = slots["CONTENT_HEIGHT"] / 3
                offset = slots["CONTENT_TOP"] / 3
                small = self.browser.new_page(viewport={"width": 640, "height": 360})
                self.addCleanup(small.close)
                uri = "data:image/png;base64," + base64.b64encode(crop).decode()
                small.set_content(f'<body style="margin:0;background:#09162a"><img src="{uri}" '
                                  f'style="display:block;margin:{offset}px auto;width:{width}px;height:{height}px"></body>')
                small.locator("img").evaluate("(e) => e.decode()")
                small.screenshot(path=str(path / "day1-spotlight-phone.png"))
            self.assertFalse(errors)

    def test_market_price_tables_fit_both_with_and_without_spoken_card(self):
        import sys
        from types import SimpleNamespace
        from unittest.mock import patch
        from test_day1_transfer_outlook import market_price_example
        from vortex.day1_transfer_outlook import market_briefing, render

        board = market_price_example()
        _, beats = market_briefing(board, lambda p: p["name"])
        for idx, beat in enumerate(beats):
            beat.update(start=4 + 6*idx, end=10 + 6*idx)
        players = [dict(player=int(beat["row"].split("-")[-1]), start=beat["start"] + 1, end=beat["end"])
                   for beat in beats]
        board["risers"][1]["name"] = "Fernandez-Pardo"
        path = Path(__file__).resolve().parents[1] / "vortex" / "day1_broadcast.py"
        constants = {node.targets[0].id: ast.literal_eval(node.value)
                     for node in ast.parse(path.read_text()).body
                     if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name)
                     and node.targets[0].id in {"SCENES", "CONTENT_HEIGHT", "CONTENT_TOP"}}
        _, _, top, bottom = constants["SCENES"]["02_fdr"]
        with patch.dict(sys.modules, {"vortex.day1_broadcast": SimpleNamespace(**constants)}):
            markup = render(board, beats, {}, [], "", player_cues=players)
        context = self.browser.new_context(viewport={"width":3840,"height":2160})
        self.addCleanup(context.close)
        page = context.new_page()
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.set_content(markup)
        page.evaluate("document.fonts.ready")
        for moment in (0, 18, 24):
            with self.subTest(moment=moment):
                page.evaluate("(t)=>window.__seek(t)",moment)
                header = page.locator("body > header").bounding_box()
                self.assertLessEqual(header["y"] + header["height"], 2 * top)
                footer = page.locator("body > footer").bounding_box()
                self.assertLessEqual(footer["y"] + footer["height"], 2 * bottom)
                all_panels = page.locator("main > .panel")
                self.assertEqual(all_panels.count(), 2)
                self.assertEqual(page.locator("main > .panel:visible").count(), 0 if moment else 2)
                for panel in all_panels.all():
                    self.assertEqual(panel.locator(".transfers tbody tr").count(),6)
                    self.assertEqual(panel.locator(".price-table tbody tr").count(),5)
                    if panel.is_visible():
                        self.assertLessEqual(panel.bounding_box()["y"]+panel.bounding_box()["height"], footer["y"])
                if moment:
                    screen = page.locator(".vxh-market-screen:visible")
                    self.assertEqual(screen.count(), 1)
                    card = screen.locator(".vxh-card").bounding_box()
                    graph = screen.locator(".vxh-market-chart").bounding_box()
                    self.assertLessEqual(card["x"]+card["width"], graph["x"])
                    self.assertGreaterEqual(card["y"],2*top)
                    self.assertLessEqual(card["y"]+card["height"],footer["y"])
        page.evaluate("window.__seek(0)")
        self.assertEqual(page.locator("main > .panel:visible").count(), 2)
        self.assertEqual(page.locator(".vxh-market-screen:visible").count(), 0)
        self.assertFalse(errors)

    def test_scene_three_stats_survive_the_final_rail_crop(self):
        from test_day1_player_hero import example
        from vortex.day1_player_hero import analyze, render

        report = analyze(*example(), 8)
        profiles = report["players"]
        hero = profiles[0]
        hero.update(name="Fernandez-Pardo", club="Newcastle United",
                    takeaway="Goals ran ahead of chance quality. Check whether the chances recur.")
        hero["visual_context"] = {
            "history": [{"gw": g, "points": g} for g in range(1, 9)],
            "fixtures": [{"gw": 9 + i // 2, "opponent": "BRE", "venue": "A", "difficulty": 4}
                         for i in range(8)],
            "transfers_in": 133394, "transfers_out": 103388, "season_points": 22,
            "starts": 5, "minutes": 404,
        }
        stress = profiles[1]
        stress.update(name="Long-Compound Player Surname", club="Wolverhampton Wanderers",
                      takeaway="Goals ran ahead of chance quality in the match. Check whether the chances recur in the next run.")
        stress["fixtures"] = [dict(hero["fixtures"][0], opponent=club)
                              for club in ("Nottingham Forest", "Wolverhampton Wanderers")]
        stress["breakdown"] = {"minutes": 4, "goals_scored": 5, "bonus": 3, "assists": 3,
                               "yellow_cards": -1, "red_cards": -3}
        stress["visual_context"] = hero["visual_context"]
        defender = profiles[2]
        defender["selection"]["category"] = "Defensive standout"
        defender["metrics"].update({"Minutes played": 159, "Saves": 11, "Clean sheets": 2,
                                    "Defensive actions": 28, "Expected goals": .42, "Expected assists": .19})
        defender["breakdown"] = stress["breakdown"]
        defender["fixtures"] = stress["fixtures"]
        defender["takeaway"] = stress["takeaway"]
        defender["visual_context"] = hero["visual_context"]
        assets = {profile["player_id"]: ("", "") for profile in profiles}
        context = self.browser.new_context(viewport={"width": 3840, "height": 2160})
        self.addCleanup(context.close)
        page = context.new_page()
        page.set_content(render(report, [0, 25, 50], assets, ""))
        broadcast = Path(__file__).resolve().parents[1] / "vortex" / "day1_broadcast.py"
        wanted = {"SCENES", "CONTENT_HEIGHT"}
        constants = {node.targets[0].id: ast.literal_eval(node.value)
                     for node in ast.parse(broadcast.read_text()).body
                     if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name)
                     and node.targets[0].id in wanted}
        _, _, top, bottom = constants["SCENES"]["03_projected_goals"]
        ratio = constants["CONTENT_HEIGHT"] / (bottom - top)
        for index, start in enumerate((0, 25, 50)):
            for offset in (0, .20, .70):
                with self.subTest(profile=index, offset=offset):
                    page.evaluate("(t)=>window.__seek(t)", start + offset)
                    card = page.locator(".profile:not([hidden])")
                    self.assertEqual(card.get_attribute("id"), f"hero-{profiles[index]['player_id']}")
                    self.assertEqual(card.evaluate("""card => [...card.querySelectorAll(
                        '.match,.rows div,.fx-tile b,.season-head,.identity,aside'
                    )].filter(e => e.scrollHeight > e.clientHeight + 2 || e.scrollWidth > e.clientWidth + 2)
                      .map(e => [e.className, e.innerText.slice(0, 120), e.scrollWidth, e.clientWidth,
                                 e.scrollHeight, e.clientHeight])"""), [])
                    boxes = card.evaluate("""card => [...card.querySelectorAll(
                      'h1,h2,h3,.identity span,.returns strong,aside span,aside b,aside small,aside p'
                    )].map(e => {const r=e.getBoundingClientRect();
                      return [r.top,r.bottom,parseFloat(getComputedStyle(e).fontSize), e.textContent];})""")
                    for upper, lower, size, label in boxes:
                        self.assertGreaterEqual(upper, 2 * top, label)
                        self.assertLessEqual(lower, 2 * bottom, label)
                        self.assertGreaterEqual(size * ratio, 48, label)
            if screenshots := os.environ.get("DAY1_BRIEF_SCREENSHOT_DIR"):
                folder = Path(screenshots)
                folder.mkdir(parents=True, exist_ok=True)
                page.screenshot(path=str(folder / f"scene3-stats-{index + 1}.png"),
                                clip={"x": 0, "y": 2 * top, "width": 3840, "height": 2 * (bottom-top)})


if __name__=='__main__':unittest.main()

