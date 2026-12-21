import sys, json, asyncio, os
from playwright.async_api import async_playwright

"""Overlap audit: the hero card must never cover scene text, nor leave the screen.

Usage: python audit.py <output_dir>   (run build_harness.py with the same dir first)
"""
import pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
S = str(pathlib.Path(sys.argv[1]).resolve())
html = S + "/harness.html"
tag = "audit"
vx = json.load(open(S + '/vx.json'))

# Every visible text box on screen, split into "inside the hero card" and "outside".
COLLECT = r"""
() => {
  const spotlight = document.querySelector('#vxApprovedSpotlight');
  const hero = spotlight.querySelector('.vxh-host');
  const card = hero.querySelector('.vxh-card');
  const overlay = spotlight.getBoundingClientRect();
  const accOpacity = el => {
    let o = 1;
    for (let n = el; n && n.nodeType === 1; n = n.parentElement) {
      const cs = getComputedStyle(n);
      if (cs.display === 'none' || cs.visibility === 'hidden') return 0;
      o *= parseFloat(cs.opacity);
    }
    return o;
  };
  const out = {inside: [], outside: [], overflow: [], cardBox: null, heroBox: null};
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  while (walker.nextNode()) {
    const n = walker.currentNode;
    const t = n.textContent.trim();
    const el = n.parentElement;
    if (!t || !el || /^(SCRIPT|STYLE|NOSCRIPT)$/.test(el.tagName)) continue;
    if (accOpacity(el) < 0.05) continue;
    const r = document.createRange(); r.selectNodeContents(n);
    for (const b of r.getClientRects()) {
      if (b.width < 1 || b.height < 1) continue;
      // The opaque spotlight replaces the pitch during featured narration.
      // Text underneath it isn't visible, but everything in the graph and rails is.
      if (!spotlight.contains(el) && b.left >= overlay.left && b.right <= overlay.right &&
          b.top >= overlay.top && b.bottom <= overlay.bottom) continue;
      const rec = {t: t.slice(0, 28), x: b.left, y: b.top, w: b.width, h: b.height};
      (hero.contains(el) ? out.inside : out.outside).push(rec);
    }
  }
  if (card) {
    const cb = card.getBoundingClientRect();
    out.cardBox = {x: cb.left, y: cb.top, w: cb.width, h: cb.height};
    card.querySelectorAll('h2, dt, dd, .vxh-fixture').forEach(e => {
      if (e.scrollWidth > e.clientWidth + 2 || e.scrollHeight > e.clientHeight + 2)
        out.overflow.push(e.textContent.trim().slice(0,30));
    });
  }
  out.tiny = [];
  const hb = hero.getBoundingClientRect();
  out.heroBox = {x: hb.left, y: hb.top, w: hb.width, h: hb.height};
  return out;
}
"""

def inter(a, b):
    w = min(a['x'] + a['w'], b['x'] + b['w']) - max(a['x'], b['x'])
    h = min(a['y'] + a['h'], b['y'] + b['h']) - max(a['y'], b['y'])
    return (w * h) if (w > 0 and h > 0) else 0

def check(label, res, vw=1920, vh=1080):
    problems = []
    cb = res['cardBox']
    for a in res['inside']:
        # every hero text box must sit inside the card
        if a['x'] < cb['x'] - 1 or a['y'] < cb['y'] - 1 or a['x'] + a['w'] > cb['x'] + cb['w'] + 1 or a['y'] + a['h'] > cb['y'] + cb['h'] + 1:
            problems.append(f"text outside card: {a['t']!r}")
        for b in res['outside']:
            if inter(a, b) > 1:
                problems.append(f"OVERLAP {a['t']!r} x {b['t']!r}")
    for b in res['outside']:
        if inter(cb, b) > 1:
            problems.append(f"card box covers outside text {b['t']!r}")
    if res.get('tiny') and not label.startswith('stress'):
        problems.append(f"collapsed text: {res['tiny']}")
    if res['overflow']:
        problems.append(f"fit overflow: {res['overflow']}")
    if cb['x'] < 0 or cb['y'] < 0 or cb['x'] + cb['w'] > vw or cb['y'] + cb['h'] > vh:
        problems.append('card leaves the screen')
    print(('PASS' if not problems else 'FAIL'), label, f"card=({cb['x']:.0f},{cb['y']:.0f},{cb['w']:.0f}x{cb['h']:.0f})", problems[:4])
    return not problems

PHOTO = "data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' width='600' height='700'><rect width='600' height='700' fill='%23446'/><circle cx='300' cy='230' r='120' fill='%23d9b08c'/></svg>"


def variant(**kw):
    base = {
        'id': 99, 'name': 'Test', 'full_name': 'Test Player', 'first_name': 'Test', 'surname': 'Player',
        'position': 'MID', 'position_label': 'MIDFIELDER', 'club': 'LIVERPOOL', 'club_badge': '',
        'player_image': PHOTO, 'price': '£6.4m', 'ownership': '24.3%',
        'captain': False, 'vice': False, 'verdict_sub': 'GW 9 | 6 PTS | 90 MIN | WHU H 2-1', 'season_label': '2026/27',
        'display_stats': [{'icon': 'ball', 'label': 'xG PER 90', 'value': '0.03'}] * 6,
        'fixtures': [{'gw': 12 + i, 'opponent': 'WHU', 'venue': 'H', 'fdr_value': 2 + i % 3, 'badge': ''} for i in range(6)],
    }
    base.update(kw)
    return base

async def add_shared_spotlight(page):
    from vortex.day1_spotlight import spotlight_markup
    root = pathlib.Path(__file__).resolve().parents[2]
    css, js = spotlight_markup()
    await page.add_style_tag(path=str(root / "vortex/day1_review_panels.css"))
    await page.add_style_tag(content=css.split(">",1)[1].removesuffix("</style>"))
    await page.add_script_tag(content=js.split(">",1)[1].removesuffix("</script>"))


async def verify_final_hold(browser):
    """Exercise the original review JS and real spotlight wrapper at both output sizes."""
    root = pathlib.Path(__file__).resolve().parents[2]
    for profile, height in (("draft", 480), ("final", 2160)):
        context = await browser.new_context(viewport={"width": 3840, "height": 2160},
                                            device_scale_factor=height / 2160)
        pg = await context.new_page()
        try:
            await pg.goto(pathlib.Path(html).as_uri(), wait_until="load")
            await pg.wait_for_function("window.__ready === true")
            # A measured emphasis may overrun the last spoken cue. Deliberately
            # exercise that boundary instead of testing an already static page.
            hold = await pg.evaluate("""() => {
                const r = window.VX;
                r.narration_end = r.segments.at(-1).t1 + 0.7;
                r.total = r.narration_end + 3;
                r.metric_times.hit = [r.narration_end - .2, r.narration_end + .5];
                return r.narration_end;
            }""")
            await add_shared_spotlight(pg)
            earlier = await pg.evaluate("t => window.__auditLayout(t)", hold - .1)
            assert earlier["activeMetrics"] == ["hit"], (profile, earlier)
            snapshots = []
            for index, t in enumerate((hold, hold + .05, hold + 1.5, hold + 2.95, hold)):
                state = await pg.evaluate("t => window.__auditLayout(t)", t)
                await pg.evaluate("t => window.__vxSeekFrame(t)", t)
                assert state["pitchPlayers"] == 11 and state["benchCards"] == 4, state
                assert not state["spotlight"] and state["hero"] <= .05 and not state["activeMetrics"], state
                assert all(state[key] >= .95 for key in
                           ("table", "chipsPanel", "fixturePanel", "benchPanel",
                            "plLogo", "title", "pitch", "brand", "footer")), state
                snapshots.append(await pg.screenshot(type="jpeg", quality=94,
                    path=str(pathlib.Path(S) / f"hold-{profile}-{index}.jpg")))
            if len(set(snapshots)) != 1:
                import hashlib
                from io import BytesIO
                from PIL import Image, ImageChops
                baseline = Image.open(BytesIO(snapshots[0])).convert("RGB")
                for index, frame in enumerate(snapshots):
                    actual = Image.open(BytesIO(frame)).convert("RGB")
                    bbox = ImageChops.difference(baseline, actual).getbbox()
                    print("HOLD FRAME", profile, index,
                          hashlib.sha256(frame).hexdigest(), "pixel diff bounds:", bbox)
            assert len(set(snapshots)) == 1, f"{profile}: actual final hold frames differ"
            # Seeking back into the original cue must restore animation, not
            # leave the whole scene frozen or disable narration-led motion.
            rewind = await pg.evaluate("t => window.__auditLayout(t)", hold - .1)
            assert rewind["activeMetrics"] == ["hit"], rewind
            assert await pg.evaluate("document.documentElement.dataset.vxFinalHold") == "false"
            # A real rewind invalidates the settled cache; return to the hold
            # and prove that an independent screenshot is still identical.
            await pg.evaluate("t => window.__vxSeekFrame(t)", hold + 1)
            returned = await pg.screenshot(type="jpeg", quality=94,
                path=str(pathlib.Path(S) / f"hold-{profile}-after-rewind.jpg"))
            assert returned == snapshots[0], f"{profile}: hold differs after rewind"
            print("PASS", profile, "independently captured final hold frames identical, including rewind")
        finally:
            await context.close()


async def main():
    ok = True
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path=os.environ.get("CHROMIUM_EXECUTABLE"))
        pg = await b.new_page(viewport={'width': 1920, 'height': 1080})
        errs = []
        pg.on('pageerror', lambda e: errs.append(str(e)))
        await pg.goto('file://' + html)
        await pg.wait_for_function('window.__ready===true', timeout=20000)
        await add_shared_spotlight(pg)
        await pg.evaluate('document.fonts.ready')

        # Market cards remain readable after metrics and restore the review on rewind.
        for item in vx.get('market_cards', []):
            seg = next(s for s in vx['segments'] if s['id'] == item['segment_id'])
            for offset in (.13, 3, 11.84):
                await pg.evaluate('t=>window.__auditLayout(t)', seg['t0'] + offset)
                await pg.wait_for_timeout(150)
                res = await pg.evaluate(COLLECT)
                ok &= check('market ' + item['action'] + ' ' + str(offset), res)
                actual = await pg.evaluate("document.querySelector('#vxApprovedSpotlight')?.dataset.playerId")
                ok &= actual == str(item['card']['id'])
            if item['action'] == 'BUY':
                await pg.evaluate('t=>window.__seek(t)', seg['t0'] + 3)
                await pg.screenshot(path=S + '/market_buy.png')
        state = await pg.evaluate('t=>window.__auditLayout(t)', vx['metrics_t'] + 2)
        ok &= state['hero'] == 0 and state['table'] > .99

        # Stress the existing transfer-watchlist component, not the retired review card.
        first_market = vx['market_cards'][0]
        first_market_segment = next(s for s in vx['segments'] if s['id'] == first_market['segment_id'])
        await pg.evaluate('t=>window.__auditLayout(t)', first_market_segment['t0'] + 3.0)
        stress = {
            'long name + long club': variant(name='Alexander-Arnold', first_name='Trent', surname='Alexander-Arnold', club="NOTTINGHAM FOREST", position='DEF', position_label='DEFENDER'),
            'very long single name': variant(name='Gabriel Teodoro Martinelli', first_name='', surname='Gabriel Teodoro Martinelli', club='ARSENAL'),
            'no photo, no crest': variant(player_image='', club_badge=''),
            'goalkeeper + captain': variant(position='GK', position_label='GOALKEEPER', captain=True),
            'double gameweek + blank': variant(fixtures=[
                {'gw': 12, 'opponent': 'ARS+CHE', 'venue': 'H+A', 'fdr_value': 4, 'badges': ['', '']},
                {'gw': 13, 'opponent': 'BLANK', 'venue': '', 'fdr_value': None},
                None, None, None, None]),
            'missing stats': variant(display_stats=[{'icon': 'star', 'label': '—', 'value': '—'}] * 3, price='', ownership=''),
            'awaiting result': variant(verdict_sub='GW 9 | AWAITING RESULT'),
            'long result chip': variant(verdict_sub='GW 9 | 13 PTS SO FAR | 90 MIN | MANCHESTER CITY H 2-1', captain=True),
        }
        for label, payload in stress.items():
            await pg.evaluate('''pl=>window.VXHero.mountHero(document.querySelector('#vxApprovedSpotlight .vxh-host'),{
                name:pl.name, club:pl.club, position:pl.position, price:pl.price, ownership:pl.ownership,
                portrait:pl.player_image, stats:pl.display_stats, fixtures:pl.fixtures
            })''',payload)
            await pg.wait_for_timeout(500)
            res = await pg.evaluate(COLLECT)
            ok &= check('stress: ' + label, res)
            await pg.screenshot(path=f"{S}/{tag}_stress_{label.split(' ')[0].replace('+','')}.png")
        print('page errors:', errs[:3])
        ok &= not errs
        await verify_final_hold(b)
        await b.close()
    print('ALL PASS' if ok else 'FAILURES PRESENT')
    sys.exit(0 if ok else 1)

asyncio.run(main())
