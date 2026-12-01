"""Presentation-only improvements to original Day 3 notebook renderer.

Preserves the original model, scenes, analysis and notebook source. Applied
only to GitHub Actions' temporary in-memory code before scene execution.
"""
from __future__ import annotations

import base64

PREMIUM_CSS = r"""
/* FPL VORTEX | DAY 3 | PREMIUM BROADCAST FINISH */
:root { --vortex-ice: #f5fbff; --vortex-teal: #70eadb; --vortex-navy: #081626; }
html, body { -webkit-font-smoothing: antialiased; font-kerning: normal; }
body, body * { text-transform: uppercase !important; }
body :is(h1,h2,h3,.title,.headline,.heading,.sceneTitle,.sectionTitle,.section-title,
         .kicker,.eyebrow,.playerName,.player-name,.teamName) {
  font-variant-numeric: tabular-nums;
  text-shadow: 0 2px 16px rgba(3,10,26,.56), 0 1px 0 rgba(255,255,255,.08);
}
body :is(.card,.playerCard,.statCard,.panel,.tile,.player-card,.metric-card) {
  transition-timing-function: cubic-bezier(.22,1,.36,1) !important;
}
/* Preserve actual official portrait and club artwork; light broadcast-style depth. */
body img:is([class*="photo" i],[class*="portrait" i],[class*="playerimg" i]) {
  filter: drop-shadow(0 7px 16px rgba(3,9,21,.48)) saturate(1.08);
}
body img:is([class*="crest" i],[class*="badge" i],[class*="teamlogo" i]) {
  filter: drop-shadow(0 5px 13px rgba(2,8,20,.50)) saturate(1.04);
}
/* Fixed optical finish; introduces no extra scene timing. */
body::after { content:""; position: fixed; inset: 0; pointer-events: none;
  background: radial-gradient(ellipse at 82% 15%,rgba(44,196,190,.062),transparent 47%),
              linear-gradient(135deg,rgba(6,20,42,.028),transparent 62%);
  mix-blend-mode: screen; z-index: 2147483646;
}
""".strip()


# A data-URI stylesheet avoids literal CSS braces inside the original
# notebook's Python f-strings. It renders offline in Chromium and leaves
# every original script, number and animation timestamp untouched.
PREMIUM_CSS_LINK = (
    '<link rel="stylesheet" href="data:text/css;base64,'
    + base64.b64encode(PREMIUM_CSS.encode("utf-8")).decode("ascii")
    + '" />'
)


def patch_html_presentation(source: str) -> str:
    """Only style literal HTML closers; do not rewrite regex/Python code."""
    result = []
    for line in source.splitlines(keepends=True):
        candidate = line.strip()
        if candidate == "</style>" or (
            "</style>" in line
            and ("Template(r" in line or "</style></head>" in line)
            and ".replace(" not in line
        ):
            line = line.replace("</style>", "</style>" + PREMIUM_CSS_LINK)
        result.append(line)
    return "".join(result)


def patch_intro_narration_anchor(source: str) -> str:
    """Preserve the real intro's literal sync cue across live player aliases.

    December 1 render failed in original Cell 18 on the normalized intro cue
    'Now it is decision time'. Keep that phrase from the original script
    through full-word normalization so narration and animation agree.
    """
    anchor = '    value = _vx_html.unescape(str(text or ""))'
    if source.count(anchor) != 1:
        raise RuntimeError("Day 3 full-word narration normalizer has changed")
    protected = (
        anchor + "\n"
        '    _vx_intro_sync_marker = "vortexintrosyncmarker"\n'
        '    value = _vx_re.sub(\n'
        '        r"\\bNow,?\\s+it is decision time\\b", _vx_intro_sync_marker,\n'
        '        value, flags=_vx_re.IGNORECASE,\n'
        '    )'
    )
    source = source.replace(anchor, protected, 1)
    final_anchor = '    value = _vx_humanize_delivery(value)'
    if source.count(final_anchor) != 1:
        raise RuntimeError("Day 3 narration delivery humanizer has changed")
    return source.replace(
        final_anchor,
        final_anchor + '\n    value = value.replace(_vx_intro_sync_marker, "Now it is decision time")',
        1,
    )


def patch_premium_audio(source: str) -> str:
    """Keep original narration and ducking, use lower music and gentler fades."""
    replacements = (
        ("    BACKGROUND_MUSIC_GAIN = 0.050", "    BACKGROUND_MUSIC_GAIN = 0.028"),
        ("    BACKGROUND_MUSIC_FADE_SECONDS = 1.50", "    BACKGROUND_MUSIC_FADE_SECONDS = 2.20"),
    )
    for old, new in replacements:
        if source.count(old) != 1:
            raise RuntimeError(f"Day 3 music mixing contract changed: {old}")
        source = source.replace(old, new, 1)
    return source


def patch_presentation(cell_index: int, source: str) -> str:
    if cell_index == 28 and "def vx_full_word_narration" in source:
        source = patch_intro_narration_anchor(source)
    if cell_index == 35 and "BACKGROUND_MUSIC_GAIN = 0.050" in source:
        source = patch_premium_audio(source)
    # Existing notebook video graphics already resolve official player photos
    # and club crests. No external fabricated logos or replacement slides.
    if cell_index in {19, 21, 22, 23, 24, 25, 26, 30, 33, 35}:
        source = patch_html_presentation(source)
    return source
