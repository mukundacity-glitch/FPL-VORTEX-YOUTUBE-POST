"""Production HTML replay of the clipped Market Outlook screenshots (fixture data)."""
import os
from pathlib import Path
import unittest

from test_day1_transfer_outlook import market_price_example
from vortex.day1_transfer_outlook import comparison_plan, render, spoken_card_players


class MarketBrowser(unittest.TestCase):
    def assert_visible_market_rows_fit(self, page, expected):
        panels = page.locator("main > .panel:visible")
        self.assertEqual(panels.count(), expected)
        for panel in panels.all():
            self.assertEqual(panel.locator(".transfers tbody tr").count(), 6)
            self.assertEqual(panel.locator(".price-table tbody tr").count(), 5)
            # Cell-local overflow checks alone miss clipping by the parent.
            clipped = panel.evaluate("""panel => {
                const outer = panel.getBoundingClientRect();
                return [...panel.querySelectorAll('thead tr,tbody tr')].filter(row => {
                    const r = row.getBoundingClientRect();
                    return r.top < outer.top - 1 || r.bottom > outer.bottom - 1 ||
                           r.left < outer.left - 1 || r.right > outer.right + 1;
                }).map(row => [row.id, row.innerText.slice(0,80),
                    row.getBoundingClientRect().bottom, outer.bottom]);
            }""")
            self.assertEqual(clipped, [])
            self.assertTrue(panel.evaluate("e=>e.scrollHeight<=e.clientHeight+2"))

    def test_one_hero_at_left_and_graph_at_right_for_all_narrated_market_rows(self):
        from playwright.sync_api import sync_playwright

        board = market_price_example()
        side, _, player, alternative = next(
            item for item in comparison_plan(board) if item[0] == "in" and item[3]
        )
        riser = board["risers"][0]
        cues = [
            dict(row=f"{side}-{player['id']}", start=1, end=5),
            dict(row=f"rise-{riser['id']}", start=5, end=9),
        ]
        player_cues = [
            dict(player=player["id"], start=1, end=5),
            dict(player=riser["id"], start=5, end=9),
        ]
        photo = ("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' "
                 "width='600' height='700'%3E%3Crect width='600' height='700' "
                 "fill='%23345678'/%3E%3C/svg%3E")
        assets = {pid: (photo, "") for pid in spoken_card_players(board)}
        player["fixture_run"] = [dict(gw=16, opponent="TOT", venue="H", rating=2)]
        player["hero_weekly"] = {16:4.7}
        readouts = [dict(topic="fdr",label="Fixture difficulty",text="Fixture difficulty is two",start=3.2,end=4.7)]
        html = render(board, cues, assets, [], "", player_cues=player_cues, hero_readouts=readouts)
        folder = Path(os.environ.get("DAY1_BRIEF_SCREENSHOT_DIR", "."))
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            try:
                for name, scale in (("draft", 480 / 2160), ("final", 1)):
                    with self.subTest(profile=name):
                        ctx = browser.new_context(
                            viewport={"width": 3840, "height": 2160},
                            device_scale_factor=scale,
                        )
                        try:
                            page = ctx.new_page()
                            errors = []
                            page.on("pageerror", lambda exc: errors.append(str(exc)))
                            page.set_content(html)
                            page.add_style_tag(content="body{padding:0!important}")
                            padding = page.locator("body").evaluate("e=>getComputedStyle(e).padding")
                            self.assertEqual(padding, "162px 116px 116px")
                            page.evaluate("document.fonts.ready")
                            page.evaluate("window.__seek(0)")
                            self.assert_visible_market_rows_fit(page, 2)
                            if os.environ.get("DAY1_BRIEF_SCREENSHOT_DIR"):
                                page.screenshot(path=str(folder / f"market-overview-{name}.png"))
                            for moment,label in ((3,"comparison"),(7,"price-focus")):
                                page.evaluate("(t)=>window.__seek(t)",moment)
                                screen = page.locator(".vxh-market-screen:visible")
                                self.assertEqual(screen.count(), 1)
                                hero = screen.locator(".vxh-card")
                                chart = screen.locator(".vxh-market-chart")
                                self.assertEqual(hero.count(), 1)
                                self.assertEqual(page.locator("main > .panel:visible").count(), 0)
                                box, graph = hero.bounding_box(), chart.bounding_box()
                                self.assertLessEqual(box["x"]+box["width"],graph["x"])
                                self.assertLessEqual(graph["x"]+graph["width"],3840)
                                self.assertLessEqual(box["y"]+box["height"],2056)
                                self.assertTrue(chart.evaluate("e=>e.scrollHeight <= e.clientHeight+2"))
                                self.assertTrue(hero.evaluate("e=>e.scrollHeight <= e.clientHeight+2"))
                                if os.environ.get("DAY1_BRIEF_SCREENSHOT_DIR"):
                                    page.screenshot(path=str(folder/f"market-{label}-{name}.png"))
                            page.evaluate("window.__seek(3)")
                            self.assertEqual(page.locator(".vxh-market-screen:visible .vxh-readout").get_attribute("data-active"),"false")
                            page.evaluate("window.__seek(3.5)")
                            readout = page.locator(".vxh-market-screen:visible .vxh-readout")
                            self.assertEqual(readout.get_attribute("data-topic"),"fdr")
                            self.assertIn("Fixture difficulty is two",readout.inner_text())
                            tile = page.locator(".vxh-market-screen:visible .vxh-fixture")
                            self.assertEqual(tile.get_attribute("data-fdr"),"2")
                            self.assertEqual(tile.evaluate("e=>getComputedStyle(e).backgroundColor"),"rgb(135, 223, 189)")
                            self.assertEqual(tile.inner_text().splitlines(),["GW16","TOT[H]","2","XPts 4.7"])
                            page.evaluate("window.__seek(0)")
                            self.assert_visible_market_rows_fit(page, 2)
                            self.assertEqual(page.locator(".vxh-market-screen:visible").count(), 0)
                            self.assertFalse(errors)
                        finally:
                            ctx.close()
            finally:
                browser.close()
