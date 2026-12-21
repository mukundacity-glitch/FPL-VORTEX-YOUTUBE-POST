"""Apply the digest-pinned MY-FPL-DATA profile at the browser capture boundary."""
from __future__ import annotations

from functools import lru_cache
import os
from pathlib import Path
from typing import Any

from .shared import font_faces, tokens


@lru_cache(maxsize=2)
def visual_css(root: Path) -> str:
    design = tokens(root)
    sizes = design["font_sizes_min"]
    variables = [f"--day2-{key.replace('_', '-')}:{value}" for key, value in design["colors"].items()]
    variables.extend(f"--day2-size-{key.replace('_', '-')}:{value}px" for key, value in sizes.items())
    fdr_rules = ""
    for n, (background, color) in design["fdr"].items():
        fdr_rules += (f'html body [data-day2-fdr="{n}"],html body .fdrBg{n},html body :is(.fdrChip,.smallFdr).fdr{n}'
                      f'{{background:{background}!important;color:{color}!important}}')
    return font_faces(root) + "\n:root{" + ";".join(variables) + "}\n" + fdr_rules + """
:root {
  --d2-display: 'Day2 Shared Bebas Neue','Day2 Shared Barlow Condensed',Arial,sans-serif;
  --d2-body: 'Day2 Shared Inter','Day2 Shared Barlow Condensed',Arial,sans-serif;
  --d2-number: 'Day2 Shared Barlow Condensed','Day2 Shared Inter',Arial,sans-serif;
}
html body {font-family:var(--d2-body);font-variant-numeric:tabular-nums}
html body .sceneTitle h1,html body .titleBar h1,html body .mainHeading,html body .outroHero h1 {
  color:#f9f8f2!important;
  font-size:max(var(--day2-size-label), 1.12em);line-height:1.04!important;
  text-wrap:balance;letter-spacing:.008em;
  font-family:var(--d2-number)!important;font-weight:600!important;
}
html body .sceneSub {font-family:var(--d2-body)!important;color:#c1d5d8!important;
  font-size:max(48px, 1em);line-height:1.14!important;white-space:normal!important}
html body .rankName,html body .idText strong,html body .name,
html body .rankMetric strong,html body .metricValue {font-family:var(--d2-number)!important}
html body .sceneTitle h1 :is(.accentGold,.goldAccent) {color:var(--day2-gold)!important}
html body :is(.metricLabel,.dataLabel,.rankLabel,.statsLabel) {
  color:var(--day2-grey-text)!important;
}
/* Bind the rail to the measured speech window, including seeks and draft frames. */
html body .trapRow {
  background:#102233!important;border-color:#365266!important;
  box-shadow:none!important;color:#f9f8f2!important;
}
html body .trapRow.vx-speaking {
  background:#18354a!important;border-color:#d2ad62!important;
  box-shadow:inset 8px 0 #d2ad62!important;
}
html body .trapRow :is(.rankName,.xpts,.score) {
  font-family:var(--d2-number)!important;letter-spacing:.01em;text-shadow:none!important;
}
html body .trapRow .rankName {color:#f9f8f2!important}
html body .trapRow .xpts {color:#9adcd9!important}
html:not(.vx-static) body .trapRow.vx-speaking .rankName {
  translate:calc(10px * (1 - var(--focus-in,1))) 0;
  color:#f8e7b7!important;
}
html:not(.vx-static) body .trapRow.vx-speaking::after {
  content:"";position:absolute;inset:auto 20px 0;width:auto;height:7px;pointer-events:none;
  opacity:1;mask-image:none;
  background:linear-gradient(90deg,#d2ad62,#f8e7b7);border-radius:4px;
  transform-origin:left center;
  transform:scaleX(var(--focus-progress,0));
}
html body .trapRow :is(.score,.xpts,.risk) {font-variant-numeric:tabular-nums}
html body [data-day2-vote="BUY"] {color:var(--day2-green)!important}
html body [data-day2-vote="WATCH"] {color:var(--day2-yellow)!important}
html body [data-day2-vote="SELL"],html body [data-day2-vote="AVOID"] {color:var(--day2-soft-red)!important}
html body [data-day2-vote="HOLD"] {color:var(--day2-grey-text)!important}
"""


APPLY_TOKENS = r"""async () => {
    await Promise.all([
        document.fonts.load('48px "Day2 Shared Bebas Neue"'),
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
