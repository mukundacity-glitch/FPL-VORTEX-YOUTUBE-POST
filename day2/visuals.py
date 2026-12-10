"""Apply the digest-pinned MY-FPL-DATA profile at the browser capture boundary."""
from __future__ import annotations

import base64
from functools import lru_cache
import json
import os
from pathlib import Path
from typing import Any

from .shared import font_faces, tokens

BROADCAST = Path(__file__).resolve().parents[1] / "tools" / "day1-broadcast"
BRAND_LOGO = BROADCAST / "public" / "brand" / "fpl-vortex.png"


@lru_cache(maxsize=2)
def visual_css(root: Path) -> str:
    design = tokens(root)
    brand = json.loads((BROADCAST / "design-system" / "tokens.json").read_text(encoding="utf-8"))["colors"]
    league = base64.b64encode(BRAND_LOGO.with_name("premier-league.png").read_bytes()).decode("ascii")
    sizes = design["font_sizes_min"]
    variables = [f"--day2-{key.replace('_', '-')}:{value}" for key, value in design["colors"].items()]
    variables.extend(f"--day2-size-{key.replace('_', '-')}:{value}px" for key, value in sizes.items())
    variables.extend([f"--d2-frame-edge:{brand['headerEdge']}", f"--d2-frame-center:{brand['headerCenter']}",
                      f"--d2-frame-gold:{brand['gold']}", f"--d2-frame-accent:{brand['framePurple']}"])
    league_rule = f'html body .vx-topHeader::after{{background-image:url(data:image/png;base64,{league})}}'
    fdr_rules = (BROADCAST / "design-system" / "fdr.css").read_text(encoding="utf-8")
    for band, scores in (("easy", (1, 2)), ("medium", (3,)), ("hard", (4,)), ("very-hard", (5,))):
        selector = f'[data-band="{band}"]'
        aliases = [f'[data-day2-fdr="{n}"],.fdrBg{n},:is(.fdrChip,.smallFdr).fdr{n}' for n in scores]
        fdr_rules = fdr_rules.replace(selector, ",".join([selector, *aliases]), 1)
    return font_faces(root) + "\n:root{" + ";".join(variables) + "}\n" + fdr_rules + league_rule + """
:root {
  --d2-display: 'Day2 Shared Barlow Condensed','Day2 Shared Inter',Arial,sans-serif;
  --d2-body: 'Day2 Shared Inter','Day2 Shared Barlow Condensed',Arial,sans-serif;
  --d2-number: 'Day2 Shared Barlow Condensed','Day2 Shared Inter',Arial,sans-serif;
}
html body {font-family:var(--d2-body);font-variant-numeric:tabular-nums}
html body :is(.vx-topHeader,.vx-shared-footer) {
  background:linear-gradient(100deg,var(--d2-frame-edge),var(--d2-frame-center),var(--d2-frame-edge))!important;
  border:3px solid var(--d2-frame-gold)!important;border-radius:30px!important;
  box-shadow:inset 0 0 14px var(--d2-frame-accent)!important;box-sizing:border-box;
}
html body .vx-topHeader {
  padding-inline:20px!important;display:grid!important;grid-template-columns:minmax(0,1fr) auto 280px;
}
html body .vx-topHeader .vx-brandLock {
  display:grid!important;grid-template-columns:320px minmax(0,1fr);width:100%;max-width:none!important;
}
html body .vx-topHeader .vx-brandWords {text-align:center}
html body .vx-topHeader .vx-logoBox {width:320px!important;min-width:320px!important}
html body .vx-topHeader .vx-logoBox img {width:100%!important;height:100%!important;object-fit:contain!important}
html body .vx-topHeader::after {
  content:"";height:90%;background-position:right center;background-size:contain;background-repeat:no-repeat;
}
html body .vx-topHeader .vx-channelName {display:none}
html body .vx-topHeader :is(.vx-channelSub,.vx-gwPill),html body .vx-shared-footer {
  font-family:var(--d2-display)!important;
}
html body :is([data-day2-fdr],.fdrBg1,.fdrBg2,.fdrBg3,.fdrBg4,.fdrBg5),
html body :is(.fdrChip,.smallFdr):is(.fdr1,.fdr2,.fdr3,.fdr4,.fdr5) {
  background:var(--fdr-fill)!important;color:var(--fdr-ink)!important;
}
html body .sceneTitle h1,html body .titleBar h1,html body .mainHeading,html body .outroHero h1 {
  font-family:var(--d2-display)!important;color:var(--day2-white)!important;
  font-size:max(var(--day2-size-label), 1.12em);line-height:1.04!important;
  text-wrap:balance;
}
html body .sceneSub {font-family:var(--d2-body)!important;color:var(--day2-grey-text)!important;
  font-size:max(48px, 1em);line-height:1.14!important;white-space:normal!important}
html body .rankName,html body .idText strong,html body .name,
html body .rankMetric strong,html body .metricValue {font-family:var(--d2-number)!important}
html body .sceneTitle h1 :is(.accentGold,.goldAccent) {color:var(--day2-gold)!important}
html body :is(.metricLabel,.dataLabel,.rankLabel,.statsLabel) {
  color:var(--day2-grey-text)!important;
}
html body [data-day2-vote="BUY"] {color:var(--day2-green)!important}
html body [data-day2-vote="WATCH"] {color:var(--day2-yellow)!important}
html body [data-day2-vote="SELL"],html body [data-day2-vote="AVOID"] {color:var(--day2-soft-red)!important}
html body [data-day2-vote="HOLD"] {color:var(--day2-grey-text)!important}
"""


APPLY_TOKENS = r"""async () => {
    await Promise.all([
        document.fonts.load('700 48px "Day2 Shared Barlow Condensed"'),
        document.fonts.load('600 48px "Day2 Shared Barlow Condensed"'),
        document.fonts.load('600 48px "Day2 Shared Inter"')
    ]).then(results => {
        if (results.some(items => !items.length || items.some(font => font.status !== "loaded"))) {
            throw new Error("Approved MY-FPL-DATA fonts did not load");
        }
    });
    const compact = [];
    const branding = '.vx-topHeader,.vx-footer,.vx-bottomFooter,.vx-logoBox,.plBug,footer';
    for (const element of document.querySelectorAll('body *')) {
        if (!(element instanceof HTMLElement) || element.closest(branding)) continue;
        if (!element.children.length && element.textContent.trim()) {
            const style = getComputedStyle(element);
            const display = /Bebas|Arial Narrow|Impact|VortexDisplay|Barlow Condensed/i.test(style.fontFamily);
            element.style.setProperty('font-family', display ? 'var(--d2-number)' : 'var(--d2-body)', 'important');
            element.style.setProperty('font-synthesis', 'none', 'important');
            if (style.whiteSpace === 'nowrap' && element.clientWidth > 0) compact.push(element);
        }
        if (element.matches('.fdrTile,.fixtureTile,.fxTile')) {
            const rating = element.dataset.fdr || element.querySelector('.fdrNumber,.fdrNum')?.textContent.trim();
            if (/^[1-5]$/.test(rating ?? '')) element.dataset.day2Fdr = rating;
        }
        if (element.matches('.verdict,.verdictBadge,.vxVerdict')) {
            const value = element.textContent.trim();
            if (/^(BUY|WATCH|SELL|AVOID|HOLD)$/.test(value)) element.dataset.day2Vote = value;
        }
    }
    await document.fonts.ready;
    // Keep font sizes and the grid; choose the approved narrower typefaces
    // for existing compact labels rather than shrinking their text.
    // A legacy header subline can be clipped before any styling is applied.
    // Correct just its font if needed; preserve header and logo geometry.
    compact.push(...document.querySelectorAll('.vx-topHeader .vx-channelSub'));
    for (const element of compact) {
        if (element.scrollWidth <= element.clientWidth + 3) continue;
        element.style.setProperty('font-family', 'var(--d2-number)', 'important');
        if (element.scrollWidth <= element.clientWidth + 3) continue;
        element.style.setProperty('font-family', 'var(--d2-display)', 'important');
    }
    await document.fonts.ready;
}"""


def install_visual_polish(namespace: dict[str, Any]) -> None:
    original = namespace.get("_vx_wait_for_page_assets")
    if original is None or getattr(original, "_day2_visual_polish", False):
        return

    async def wait_with_visual_polish(page: Any, *args: Any, **kwargs: Any) -> Any:
        if not await page.locator("#day2-visual-polish").count():
            await page.evaluate("""css => {
                const style = document.createElement('style');
                style.id = 'day2-visual-polish';
                style.textContent = css;
                document.head.appendChild(style);
            }""", visual_css(Path(os.environ["DAY2_SHARED_ROOT"])))
        result = await original(page, *args, **kwargs)
        await page.evaluate(APPLY_TOKENS)
        return result

    setattr(wait_with_visual_polish, "_day2_visual_polish", True)
    namespace["_vx_wait_for_page_assets"] = wait_with_visual_polish
