"""Offline QA for the transfer board presentation; synthetic numbers only."""
from pathlib import Path
import os
from types import SimpleNamespace
import unittest
from urllib.parse import quote

from day2.transfer_board import build, narrate, render_board


def fixture_board():
    rows, projections, directory = [], {}, {}
    for i in range(1, 10):
        available = i <= 6
        own = "2" if i < 4 else "20"
        points = 5 if available else 0
        rows.append(dict(id=i, status="a" if available else "i", selected_by_percent=own))
        projections[i] = SimpleNamespace(next_minutes=80 if available else 0, next_fixture_count=1,
                                         total=lambda weeks, p=points: p*weeks)
        directory[i] = dict(id=i, name=f"Fernández-Pardo {i}", full_name=f"Alexander Fernández-Pardo {i}",
                            club="SYN", pos="MID", xpts=points, price=5.5,
                            fixtures=[("Long Opponent Name", "home")],
                            short_fixtures=[("LOP", "home")])
    return build({"elements": rows}, {"directory": directory},
                 SimpleNamespace(weeks=(16, 17, 18), players=projections), 16)


class TransferPresentation(unittest.TestCase):
    def test_uses_identical_cue_tokens_and_existing_metrics(self):
        board = fixture_board()
        text, anchors = narrate(board)
        assert len(anchors) == len(board["featured"]) == 9
        assert all(text.count(anchor) == 1 for anchor in anchors)
        assert "15.0 points over the next three Gameweeks" in text
        assert "Availability is the concern" in text
        assert "80 expected minutes and 5.0 projected points" in text
        html = render_board(board, [2+4*i for i in range(9)], 40, lambda _: {}, "", "", "")
        assert html.count('class="transfer-metrics"') == 9
        assert "NEXT 3 GW xPTS" in html and "EXPECTED MIN" in html
        assert "OWNERSHIP" in html and "2.0%" in html

    def test_private_chromium_visuals_and_seek(self):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest("Playwright not installed")
        board = fixture_board()
        times = [2+4*i for i in range(9)]
        photo = "data:image/svg+xml," + quote(
            '<svg xmlns="http://www.w3.org/2000/svg" width="500" height="500">'
            '<circle cx="250" cy="120" r="95" fill="#c1d5d8"/>'
            '<rect x="70" y="225" height="275" width="360" rx="100" fill="#365266"/></svg>')
        html = render_board(board, times, 40, lambda _: {"src": photo},
                            '<div style="position:absolute;top:65px;left:70px;font-size:46px">FPL VORTEX</div>',
                            '', '')
        with sync_playwright() as pw:
            executable = os.getenv("DAY2_TEST_CHROMIUM")
            if not Path(executable or pw.chromium.executable_path).is_file():
                self.skipTest("Playwright Chromium not installed")
            browser = pw.chromium.launch(executable_path=executable)
            try:
                for scale in (480/2160, 1):
                    page = browser.new_page(viewport={"width": 3840, "height": 2160}, device_scale_factor=scale)
                    errors = []
                    page.on("pageerror", lambda error: errors.append(str(error)))
                    page.set_content(html)
                    page.evaluate("document.fonts.ready")
                    for t, row in zip(times, board["featured"], strict=True):
                        page.evaluate("t=>window.__ownershipSeek(t)", t+1)
                        key = f'[data-group="{row["feature_group"]}"][data-player="{row["id"]}"]'
                        assert page.locator(".row.active"+key).count() == 1
                        card = page.locator(".feature"+key)
                        assert float(card.evaluate("e=>getComputedStyle(e).opacity")) > .99
                        assert card.evaluate("""e=>{
                            const b=e.getBoundingClientRect();
                            return [...e.querySelectorAll('.player-name,.club,.fixture-detail,dt,dd')].every(c=>{
                                const r=c.getBoundingClientRect();
                                return r.bottom<=b.bottom+1 && r.right<=b.right+1 &&
                                       c.scrollWidth<=c.clientWidth+2;
                            })
                        }""")
                        assert 0 < float(page.locator(".row.active").evaluate(
                            "e=>e.style.getPropertyValue('--narration-progress')")) < 1
                    assert page.locator(".panel").evaluate_all("""panels => panels.every(p => {
                        const b = p.getBoundingClientRect();
                        return [...p.querySelectorAll('.row,.name,.fixture,.signal,.xpts')].every(e => {
                          const r = e.getBoundingClientRect();
                          return r.right <= b.right+1 && r.bottom <= b.bottom+1 &&
                            e.scrollWidth <= e.clientWidth+2 && e.scrollHeight <= e.clientHeight+2;
                        });
                    })""")
                    if scale == 1 and os.getenv("DAY2_PRIVATE_LAYOUT_STILL"):
                        page.evaluate("window.__ownershipSeek(3)")
                        page.screenshot(path=Path(os.environ["DAY2_PRIVATE_LAYOUT_STILL"]))
                    page.evaluate("window.__ownershipSeek(0)")
                    assert page.locator(".row.active").count() == 0
                    assert not errors, errors
                    page.close()
            finally:
                browser.close()
