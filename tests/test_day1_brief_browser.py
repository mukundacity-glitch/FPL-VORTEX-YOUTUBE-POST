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
