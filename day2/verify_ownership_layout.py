"""Render the actual public Ownership Pressure HTML with synthetic data only."""
from copy import deepcopy
from types import SimpleNamespace

from playwright.sync_api import sync_playwright

from .ownership_attack import build_market, packet, render
from .test_ownership_attack import fixture, NOW


def main():
    boot, fixtures, forecasts = fixture()
    seed = deepcopy(boot["elements"][0])
    for pid in range(8, 25):
        boot["elements"].append(dict(seed, id=pid,
            web_name="Fernandez-Pardo" if pid == 8 else f"Player {pid}",
            first_name="Alexander", second_name="Fernandez-Pardo" if pid == 8 else str(pid),
            transfers_in_event=1, transfers_out_event=1))
        forecasts[pid] = SimpleNamespace(total=lambda weeks: 4.6, next_fixture_count=1)
    market = build_market(boot, fixtures, forecasts, 16, now=NOW)
    protect = [dict(id=i, exposure=15.5) for i in range(8, 18)]
    strict = [dict(id=i, exposure=6.0, fixture_fdr=2.5,
                   historical_avg_minutes=83) for i in list(range(18,25))+[4,5,6]]
    board = packet(market=market, protect=protect, strict=strict,
                   eo_status="TOP 1K EO", target=16, footer="",
                   exposure_label="EO")
    cues = [4+3*i for i in range(len(board["featured"]))]
    duration = cues[-1]+3
    photo = "data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='600' height='700'%3E%3Crect width='600' height='700' fill='%23345678'/%3E%3C/svg%3E"
    html = render(board, cues, duration, lambda _: {"src":photo}, "", "", "")
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            for profile, scale in (("draft",480/2160),("final",1)):
                ctx = browser.new_context(viewport={"width":3840,"height":2160},
                                          device_scale_factor=scale)
                try:
                    page = ctx.new_page()
                    errors = []
                    page.on("pageerror", lambda error: errors.append(str(error)))
                    page.set_content(html)
                    page.evaluate("document.fonts.ready")
                    page.evaluate("window.__ownershipSeek(0)")
                    assert page.locator(".row").count() == 29
                    clipped = page.locator(".panel").evaluate_all("""panels=>panels.flatMap(panel=>{
                        const p=panel.getBoundingClientRect();
                        return [...panel.querySelectorAll('h2,.colhead,.row,.bio,.fixture,.name,.signal,.xpts')].filter(e=>{
                            const r=e.getBoundingClientRect();
                            const row=e.closest('.row');
                            const b=row?row.getBoundingClientRect():p;
                            return r.bottom>p.bottom+1 || r.right>p.right+1 ||
                                   r.bottom>b.bottom+1 || r.right>b.right+1 ||
                                   e.scrollWidth>e.clientWidth+2 || e.scrollHeight>e.clientHeight+2;
                        }).map(e=>[e.className,e.textContent.slice(0,60)])
                    })""")
                    assert not clipped, (profile, clipped)
                    for t, player in zip(cues, board["featured"]):
                        page.evaluate("t=>window.__ownershipSeek(t)",t+.6)
                        key = f'[data-group="{player["feature_group"]}"][data-player="{player["id"]}"]'
                        assert page.locator(".row.active").count()==1
                        assert page.locator(".row.active"+key).count()==1
                        card=page.locator(".feature"+key)
                        assert float(card.evaluate("e=>getComputedStyle(e).opacity"))>.99
                        assert card.evaluate("""e=>{
                            const b=e.getBoundingClientRect();
                            return [...e.querySelectorAll('.player-name,.club,.fixture-detail,.hero-points')].every(c=>{
                                const r=c.getBoundingClientRect();
                                return r.bottom<=b.bottom+1 && r.right<=b.right+1 &&
                                       c.scrollWidth<=c.clientWidth+2;
                            })
                        }"""),(profile,player["id"])
                        page.evaluate("t=>window.__ownershipSeek(t)",t+2.9)
                        assert float(card.evaluate("e=>getComputedStyle(e).opacity"))<.3
                    page.evaluate("window.__ownershipSeek(0)")
                    assert page.locator(".row.active").count()==0
                    assert not errors, errors
                    print("PASS Ownership Pressure",profile,"29 rows, exact cue targets, card bounds and rewind")
                finally:
                    ctx.close()
        finally:
            browser.close()


if __name__ == "__main__":
    main()
    # The unchanged PR workflow already runs this entrypoint after installing
    # Chromium. Prove the active new content's live source without publishing.
    from pathlib import Path
    if Path(__file__).with_name("card_content_release.json").is_file():
        from .verify_expert_live import main as verify_expert
        verify_expert()
