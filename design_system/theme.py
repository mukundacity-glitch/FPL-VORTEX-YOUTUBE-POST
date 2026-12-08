"""Version-pinned universal presentation helpers. Never modifies forecast math."""
from __future__ import annotations
import hashlib
import json
import math
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent

def _blob_hash(raw: bytes) -> str:
    return hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest()

def load_tokens() -> dict:
    raw = (ROOT / "design_tokens.json").read_bytes()
    pin = json.loads((ROOT / "source_lock.json").read_text(encoding="utf-8"))
    if _blob_hash(raw) != pin["git_blob_sha"]:
        raise ValueError("Universal design token checksum mismatch")
    result = json.loads(raw)
    if result["version"] != pin["version"]:
        raise ValueError("Universal design token version mismatch")
    return result

def enabled() -> bool:
    return os.environ.get("VORTEX_UNIVERSAL_DESIGN") == "1"

def luminance(color: str) -> float:
    if len(color) != 7 or not color.startswith("#"):
        raise ValueError("Expected opaque #RRGGBB")
    values = [int(color[i:i+2], 16) / 255 for i in (1, 3, 5)]
    values = [v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4 for v in values]
    return sum(v * w for v, w in zip(values, (.2126, .7152, .0722)))

def contrast(fg: str, bg: str) -> float:
    a, b = sorted((luminance(fg), luminance(bg)))
    return (b + .05) / (a + .05)

def fdr_style(tier: int, *, accent: bool = False) -> tuple[str, str]:
    if type(tier) is not int or not 1 <= tier <= 5:
        raise ValueError("FDR tier must be an integer from 1 to 5")
    entries = load_tokens()["color_system"]["fdr_and_probability_scale"]
    value = list(entries.values())[tier - 1]
    bg, fg = (value["accent_fill"], value["text_on_accent"]) if accent else (value["fill"], value["text_on_fill"])
    if contrast(fg, bg) < 4.5:
        raise ValueError("Unsafe FDR contrast")
    return bg, fg

def palette() -> dict[str, str]:
    c = load_tokens()["color_system"]
    return {**c["surfaces"], **c["text"], **c["brand_and_semantic"]}

def css_variables() -> str:
    return (ROOT / "theme.css").read_text(encoding="utf-8")

def safe_bounds(width: int, height: int, platform: str) -> tuple[int, int, int, int]:
    if width <= 0 or height <= 0:
        raise ValueError("Invalid canvas dimensions")
    z = load_tokens()["layout_and_pacing"]["safe_zones_percent"][platform]
    return (math.ceil(width*z["left"]/100), math.ceil(height*z["top"]/100),
            math.floor(width*(100-z["right"])/100), math.floor(height*(100-z["bottom"])/100))
