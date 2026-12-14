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

    def test_full_width_comparison_and_separate_price_lane(self):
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
        html = render(board, cues, assets, [], "", player_cues=player_cues)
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
                            page.evaluate("document.fonts.ready")
                            page.evaluate("window.__seek(0)")
                            self.assert_visible_market_rows_fit(page, 2)
                            if os.environ.get("DAY1_BRIEF_SCREENSHOT_DIR"):
                                page.screenshot(path=str(folder / f"market-overview-{name}.png"))
                            page.evaluate("window.__seek(3)")
                            main = page.locator("main")
                            self.assertFalse(main.evaluate("(e)=>e.classList.contains('with-spoken-player')"))
                            cards = page.locator(".decision-screen:visible .decision-card")
                            self.assertEqual(cards.count(), 2)
                            boxes = [c.bounding_box() for c in cards.all()]
                            self.assertTrue(all(b["width"] >= 1500 for b in boxes), boxes)
                            self.assertLessEqual(boxes[0]["x"]+boxes[0]["width"], boxes[1]["x"])
                            self.assertTrue(cards.evaluate_all("""cards=>cards.every(c=>{
                                const outer=c.getBoundingClientRect();
                                return [...c.querySelectorAll('.decision-data h2,.decision-returns,.decision-metric,.decision-fixtures,.decision-transfers')].every(e=>{
                                    const r=e.getBoundingClientRect();
                                    return r.left>=outer.left-2 && r.right<=outer.right+2 &&
                                           r.top>=outer.top-2 && r.bottom<=outer.bottom+2 &&
                                           e.scrollWidth<=e.clientWidth+2;
                                })
                            })"""))
                            self.assertEqual(page.locator("#market-speaking-player .intro-premium-card:visible").count(), 0)
                            if os.environ.get("DAY1_BRIEF_SCREENSHOT_DIR"):
                                page.screenshot(path=str(folder / f"market-comparison-{name}.png"))
                            page.evaluate("window.__seek(7)")
                            self.assert_visible_market_rows_fit(page, 1)
                            self.assertTrue(page.locator(".panel.in").is_visible())
                            card = page.locator("#market-speaking-player .intro-premium-card:visible")
                            self.assertEqual(card.count(), 1)
                            panel_box = main.bounding_box()
                            hero_box = card.bounding_box()
                            self.assertLessEqual(panel_box["x"]+panel_box["width"], hero_box["x"])
                            self.assertLessEqual(hero_box["x"]+hero_box["width"], 3840)
                            self.assertLessEqual(hero_box["y"]+hero_box["height"], 2056)
                            if os.environ.get("DAY1_BRIEF_SCREENSHOT_DIR"):
                                page.screenshot(path=str(folder / f"market-price-focus-{name}.png"))
                            page.evaluate("window.__seek(0)")
                            self.assert_visible_market_rows_fit(page, 2)
                            self.assertEqual(page.locator(".decision-screen:visible").count(), 0)
                            self.assertFalse(errors)
                        finally:
                            ctx.close()
            finally:
                browser.close()
