"""Apply shared presentation without touching Day 1's header, footer or motion."""
import base64
import hashlib
import json
from pathlib import Path
import re

FONT_MANIFEST = "748fa97af8c7fec6b0f16855b5a1c4a85ade9f18"
FONT_FAMILIES = {"Inter", "Barlow Condensed", "Bebas Neue"}


def git_blob(raw):
    return hashlib.sha1(f"blob {len(raw)}\0".encode() + raw).hexdigest()


def verified_fonts(profile):
    profile = Path(profile)
    manifest = (profile / "fonts.json").read_bytes()
    if git_blob(manifest) != FONT_MANIFEST:
        raise ValueError("Day 1 master font manifest identity mismatch")
    files = []
    for font in json.loads(manifest)["fonts"]:
        if font["family"] not in FONT_FAMILIES:
            continue
        raw = (profile / "fonts" / font["file"]).read_bytes()
        if git_blob(raw) != font["git_blob"]:
            raise ValueError("Day 1 master font bytes do not match")
        files.append((font, raw))
    return files


def font_css(profile):
    faces = []
    for font, raw in verified_fonts(profile):
        encoded = base64.b64encode(raw).decode()
        # Distinct aliases ensure the original header/footer do not get restyled.
        faces.append("@font-face{font-family:" + json.dumps("Day1Shared " + font["family"]) +
                     ";font-style:normal;font-weight:" + font["weight"] +
                     ";src:url(data:font/ttf;base64," + encoded + ") format('truetype');}")
    return "\n".join(faces)


def market_css(graphics, profile):
    """Legacy market table adapter for offline/reference use."""
    faces = [font_css(profile)]
    colors = graphics["colors"]
    paints = {k: colors[k] for k in ("navy", "navy_end", "green", "red", "soft_red", "white", "grey_text")}
    if any(re.fullmatch(r"#[0-9a-fA-F]{6}", v) is None for v in paints.values()):
        raise ValueError("Day 1 master palette contains an invalid color")
    c = paints
    # Match the current grid/rows; selectors are limited to the existing main panels.
    faces.extend([
        f"main .panel{{--accent:{c['green']};--tint:{int(c['green'][1:3],16)},{int(c['green'][3:5],16)},{int(c['green'][5:7],16)};background:{c['navy']};color:{c['white']};font-family:'Day1Shared Inter',Arial,sans-serif;}}",
        f"main .panel.out{{--accent:{c['soft_red']};--tint:{int(c['red'][1:3],16)},{int(c['red'][3:5],16)},{int(c['red'][5:7],16)};border-top-color:{c['red']};}}",
        f"main tbody tr:nth-child(even),main .avatar{{background:{c['navy_end']};}}",
        f"main .panel-heading span,main th,main .meta,main .rank{{color:{c['grey_text']};}}",
        "main h2{font-family:'Day1Shared Bebas Neue','Day1Shared Barlow Condensed',Arial,sans-serif;}",
        "main td,main .name strong{font-family:'Day1Shared Barlow Condensed',Arial,sans-serif;font-weight:700;}",
        f"main .positive{{color:{c['green']};}} main .negative{{color:{c['soft_red']};}}",
    ])
    return "\n".join(faces)


def speech_arguments(profile, variant="default"):
    """Select the approved engine parameters; the Day 1 script is unchanged."""
    row = profile["profiles"][variant]
    fields = {"rate": r"[+-]\d{1,2}%", "pitch": r"[+-]\d{1,2}Hz", "volume": r"[+-]\d{1,2}%"}
    if profile["voice"] != "en-GB-RyanNeural" or any(
        not isinstance(row[k], str) or not re.fullmatch(pattern, row[k]) for k, pattern in fields.items()
    ):
        raise ValueError("Invalid shared Ryan speech profile")
    return {"voice": profile["voice"], **{k: row[k] for k in fields}}
