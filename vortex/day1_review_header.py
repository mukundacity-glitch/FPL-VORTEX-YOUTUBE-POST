"""Display-only Day 1 review header. Never derives or changes fantasy decisions."""
from __future__ import annotations

from base64 import b64decode, b64encode
from html import escape
from io import BytesIO
import json
from pathlib import Path
import re
import struct

# The existing embedded artwork is only 46–54 px wide. At least this many
# nontransparent pixels are needed before a PNG can replace the 4K-safe art.
MIN_BADGE_PIXELS = 120
CHIP_KEYS = {"WC": "wildcard", "TC": "3xc", "BB": "bboost", "FT": None}
ASSET_DIRS = ("vortex/assets/chips", "assets/chips", "day3/assets/chips", "day2/assets/chips", "")
SHAPES = {
    "WC": '<path d="m24 12 3.2 7.7 8.3.7-6.4 5.3 2 8-7.1-4.4-7.1 4.4 2-8-6.4-5.3 8.3-.7Z" fill="currentColor" stroke="none"/>',
    "TC": '<path d="M15 16h18v5H15zm0 8h18m-18 5h18m-14-8v16m5-16v16m5-16v16"/>',
    "BB": '<path d="M24 32V14m-7 7 7-7 7 7M15 32h18m-15 0v5m12-5v5"/>',
    "FT": '<path d="M12 18h23m-6-6 6 6-6 6M36 30H13m6-6-6 6 6 6"/>',
}
FRAME = '<path d="m24 3 17 9.8v21L24 45 7 33.8v-21Z" />'


def _counter(value, upper):
    """The API fields are signed, integer tenths/whole counts, not estimates."""
    return value if type(value) is int and 0 <= value <= upper else None


def review_metrics(review, *, next_gw, verified_next_transfers=None):
    """Value and bank at the reviewed deadline; FT only from verified next-GW state."""
    gw = review.get("gw")
    if type(gw) is not int or not 1 <= gw <= 38:
        return {"value": None, "bank": None, "ft": None, "ft_gw": None}
    event = (review.get("picks") or {}).get("entry_history") or {}
    rows = [row for row in (review.get("history") or {}).get("current", [])
            if row.get("event") == gw]
    sources = [event] if event.get("event") == gw else []
    if len(rows) == 1:
        sources.extend(rows)
    figures = {}
    for field, upper in (("value", 2000), ("bank", 2000)):
        values = [_counter(row.get(field), upper) for row in sources]
        figures[field] = next((n for n in values if n is not None), None)
    ft = _counter(verified_next_transfers, 5) if type(next_gw) is int and next_gw == gw + 1 and next_gw <= 38 else None
    return {**figures, "ft": ft, "ft_gw": next_gw if ft is not None else None}


def _money(value):
    return "—" if value is None else f"£{value / 10:.1f}m"


def header_markup(metrics):
    entries = [
        ("value", "TV", "Team value at the reviewed deadline", _money(metrics["value"])),
        ("bank", "ITB", "ITB at the reviewed deadline", _money(metrics["bank"])),
        ("ft", "FT", f'FT for GW{metrics["ft_gw"]}' if metrics["ft_gw"] else "FT not verified",
         metrics["ft"] if metrics["ft"] is not None else "—"),
    ]
    return '<div class="vx-review-metrics">' + "".join(
        f'<div class="vx-rv-metric" title="{escape(title,quote=True)}">'
        f'<i class="vx-rv-symbol vx-rv-{kind}" aria-hidden="true"></i>'
        f'<span><small>{label}</small><b>{escape(str(value))}</b></span></div>'
        for kind, label, title, value in entries) + "</div>"


def _checked_png(raw):
    if len(raw) < 33 or raw[:16] != b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR":
        return None
    dimensions = struct.unpack(">II", raw[16:24])
    if min(dimensions) < MIN_BADGE_PIXELS or max(dimensions) > 2048:
        return None
    # The video renderer has Pillow; lightweight preview harnesses may not.
    try:
        from PIL import Image
    except ImportError:
        return None
    try:
        with Image.open(BytesIO(raw)) as pic:
            if pic.format != "PNG" or min(pic.size) < MIN_BADGE_PIXELS or max(pic.size) > 2048:
                return None
            box = pic.convert("RGBA").getchannel("A").getbbox()
            if not box or min(box[2]-box[0], box[3]-box[1]) < MIN_BADGE_PIXELS:
                return None
            return "data:image/png;base64," + b64encode(raw).decode("ascii")
    except (OSError, ValueError, Image.DecompressionBombError):
        return None


def _chip_image(code, inline, repo):
    for folder in ASSET_DIRS:
        for fname in (f"{code}.png", f"{code.lower()}.png"):
            path = repo / folder / fname
            try:
                if path.is_file() and path.stat().st_size <= 2_000_000:
                    if passed := _checked_png(path.read_bytes()):
                        return passed
            except OSError:
                continue
    uri = inline.get(CHIP_KEYS[code], "")
    if uri.startswith("data:image/png;base64,"):
        try:
            return _checked_png(b64decode(uri.split(",", 1)[1], validate=True))
        except ValueError:
            pass
    return None


def chip_markup(chips, metrics, *, inline=None, repo=None):
    repo = Path(repo) if repo else Path(__file__).resolve().parents[1]
    inline = inline or {}
    by_key = {c.get("name"): _counter(c.get("event"), 38) for c in (chips or ()) if isinstance(c, dict)}
    markup = []
    for code, api_key in CHIP_KEYS.items():
        source = _chip_image(code, inline, repo)
        svg = f'<svg viewBox="0 0 48 48" aria-hidden="true">{FRAME}{SHAPES[code]}</svg>'
        art = (f'<img src="{source}" alt="" class="vx-chip-png" '
               'onerror="this.hidden=true;this.nextElementSibling.hidden=false">'
               f'<span class="vx-chip-art-fallback" hidden>{svg}</span>') if source else svg
        if api_key:
            used = by_key.get(api_key)
            status = f"USED GW{used}" if used else "AVAILABLE"
            status_html = f'<span class="chipStatus {"used" if used else "available"}">{status}</span>'
        else:
            # FT is the allowance, not the separate official FH chip. Preserve
            # the existing FH status alongside the requested FT tile.
            ft = metrics["ft"] if metrics["ft"] is not None else "—"
            fh = by_key.get("freehit")
            fh_label = f"FH · GW{fh}" if fh else "FH · AVAIL"
            status_html = f'<span class="chipStatus">{ft} FT</span><small class="vx-fh-state">{fh_label}</small>'
        markup.append(f'<div class="chip vx-rv-chip" data-badge="{code}"><div class="vx-chip-art">{art}</div>'
                      f'<span class="vx-chip-code">{code}</span>{status_html}</div>')
    return "".join(markup)


def apply_review_header(html, metrics, chips):
    """Decorate the existing review template only, before its normal render."""
    review_title = '<div class="panelTitle"><span>GAMEWEEK REVIEW</span></div>'
    chip_title = '<span>CHIP INTELLIGENCE</span><span class="smallTitle">CURRENT CHIP STATUS</span>'
    if html.count(review_title) != 1 or html.count(chip_title) != 1:
        return html
    original = re.search(r"const CHIP_ICONS\s*=\s*(\{[^\n]*\})\s*;", html)
    try:
        inline = json.loads(original[1]) if original else {}
    except (TypeError, ValueError):
        inline = {}
    rendered = json.dumps(chip_markup(chips, metrics, inline=inline), ensure_ascii=False).replace("<", "\\u003c")
    method = r"function renderChips\(chips, gw\)\{.*?\n\}(?=\nfunction renderFixtures\()"
    if not re.search(method, html, re.S):
        return html
    html = re.sub(method, lambda _: "function renderChips(chips, gw){ $('#chipRow').innerHTML=" + rendered + "; }",
                  html, count=1, flags=re.S)
    html = html.replace(review_title, '<div class="panelTitle vx-review-title"><span>GAMEWEEK REVIEW</span>'
                        + header_markup(metrics) + "</div>", 1)
    html = html.replace(chip_title, '<span class="vx-chip-heading">CHIP INTELLIGENCE</span>', 1)
    css = Path(__file__).with_name("day1_review_header.css").read_text(encoding="utf-8")
    return html.replace("</head>", '<style id="vx-review-header">' + css + "</style></head>", 1)
