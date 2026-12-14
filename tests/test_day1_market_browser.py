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


class ProductionMarketViewport(unittest.IsolatedAsyncioTestCase):
    async def test_cell20_real_output_viewports_keep_market_geometry(self):
        from playwright.async_api import async_playwright
        from vortex.day1_transfer_outlook import market_briefing

        # Execute the actual protected notebook helper, not a duplicate CSS
        # approximation. Cell 20 uses output-sized viewports, DPR 1, and a
        # transformed fixed design canvas (unlike the older browser fixture).
        source = (Path(__file__).resolve().parents[1] / "1_final_day1.py").read_text()
        start = source.index("async def vx_apply_render_scale(")
        end = source.index("\ndef vx_norm_text(", start)
        namespace = {}
        exec(compile(source[start:end], "cell20-render-scale", "exec"), namespace)
        apply_scale = namespace["vx_apply_render_scale"]
        board = market_price_example()
        _, cues = market_briefing(board, lambda p: p["name"])
        for i, cue in enumerate(cues):
            cue.update(start=4+6*i, end=10+6*i)
        player_cues = [dict(player=int(c["row"].split("-")[-1]),
                            start=c["start"]+1, end=c["end"]) for c in cues]
        photo = ("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' "
                 "width='600' height='700'%3E%3Crect width='600' height='700' "
                 "fill='%23345678'/%3E%3C/svg%3E")
        assets = {pid: (photo, "") for pid in spoken_card_players(board)}
        board["risers"][1]["name"] = "Fernandez-Pardo"
        html = render(board, cues, assets, [], "", player_cues=player_cues)
        folder = Path(os.environ.get("DAY1_BRIEF_SCREENSHOT_DIR", "."))
        moments = [("overview", 0)] + [
            (cue["row"].split("-")[0], cue["start"]+2) for cue in cues
        ] + [("rewind", 0)]
        baseline = {}
        async with async_playwright() as pw:
            browser = await pw.chromium.launch()
            try:
                for profile, w, h in (("final", 3840, 2160), ("draft", 854, 480)):
                    ctx = await browser.new_context(viewport=dict(width=w, height=h),
                                                    device_scale_factor=1)
                    try:
                        page = await ctx.new_page()
                        errors = []
                        page.on("pageerror", lambda e: errors.append(str(e)))
                        await page.set_content(html, wait_until="load")
                        await page.wait_for_function("window.__ready === true")
                        await apply_scale(page, w, h, 3840, 2160)
                        await page.evaluate("document.fonts.ready")
                        await page.wait_for_function("Array.from(document.images).every(img=>img.complete)")
                        for label, moment in moments:
                            with self.subTest(profile=profile, moment=moment):
                                await page.evaluate("t=>window.__seek(t)", moment)
                                result = await page.evaluate("""() => {
                                    const norm = e => {
                                        const r=e.getBoundingClientRect();
                                        return [r.x*3840/innerWidth,r.y*2160/innerHeight,
                                                r.width*3840/innerWidth,r.height*2160/innerHeight];
                                    };
                                    const visible=e=>e.getClientRects().length &&
                                        getComputedStyle(e).visibility!=='hidden';
                                    const panels=[...document.querySelectorAll('main > .panel')].filter(visible);
                                    const cards=[...document.querySelectorAll('.intro-premium-card')].filter(visible);
                                    const decisions=[...document.querySelectorAll('.decision-screen')].filter(visible);
                                    const clipped=panels.flatMap(p=>{
                                        const b=norm(p);
                                        return [...p.querySelectorAll('thead tr,tbody tr')].filter(row=>{
                                            const r=norm(row);
                                            return r[0]<b[0]-2 || r[1]<b[1]-2 ||
                                                r[0]+r[2]>b[0]+b[2]+2 || r[1]+r[3]>b[1]+b[3]+2;
                                        }).map(r=>r.id||r.innerText.slice(0,40));
                                    });
                                    return {body:norm(document.body),main:norm(document.querySelector('main')),
                                            panels:panels.map(norm),cards:cards.map(norm),
                                            decisions:decisions.map(norm),clipped,
                                            side:document.querySelector('main').dataset.marketSide};
                                }""")
                                for a,b in zip(result["body"],[0,0,3840,2160]):
                                    self.assertAlmostEqual(a,b,delta=1)
                                self.assertEqual(result["clipped"],[])
                                if label in ("rise","fall"):
                                    self.assertEqual(len(result["panels"]),1)
                                    self.assertEqual(len(result["cards"]),1)
                                    p,card=result["panels"][0],result["cards"][0]
                                    self.assertGreaterEqual(p[2],2100)
                                    self.assertGreaterEqual(card[2],1150)
                                    self.assertGreaterEqual(p[0],110)
                                    self.assertLessEqual(p[0]+p[2],card[0])
                                    self.assertLessEqual(card[0]+card[2],3840)
                                    self.assertGreaterEqual(card[1],320)
                                    self.assertLessEqual(card[1]+card[3],2056)
                                elif label in ("overview","rewind"):
                                    self.assertEqual(len(result["panels"]),2)
                                    self.assertEqual(result["cards"],[])
                                    self.assertTrue(all(b[2]>1700 for b in result["panels"]))
                                else:
                                    self.assertEqual(len(result["decisions"]),1)
                                    self.assertEqual(result["cards"],[])
                                    self.assertGreater(result["decisions"][0][2],3500)
                                key=(label,moment)
                                if profile=="final":
                                    baseline[key]=result
                                else:
                                    for group in ("main","panels","cards","decisions"):
                                        a,b=result[group],baseline[key][group]
                                        if group=="main":
                                            a,b=[a],[b]
                                        self.assertEqual(len(a),len(b))
                                        for box_a,box_b in zip(a,b):
                                            for x,y in zip(box_a,box_b):
                                                self.assertAlmostEqual(x,y,delta=3)
                                if os.environ.get("DAY1_BRIEF_SCREENSHOT_DIR"):
                                    await page.screenshot(path=str(folder/f"market-production-{profile}-{label}.png"))
                        self.assertEqual(errors,[])
                        print("PASS Market Outlook actual Cell 20",profile,w,h,
                              "both price lanes, comparison and rewind")
                    finally:
                        await ctx.close()
            finally:
                await browser.close()
