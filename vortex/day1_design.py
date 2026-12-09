"""One digest-pinned MY-FPL-DATA visual profile for Day 1's production renderers."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re

from .day1_master_presentation import font_css, verified_fonts
from .day1_shared_inputs import INPUTS, materialize_source

ENV = "VORTEX_DAY1_DESIGN_PROFILE"
PROFILE = "design_system/premium_4k/tokens.json"


def load_profile(root):
    root = Path(root)
    raw = (root / "tokens.json").read_bytes()
    if hashlib.sha256(raw).hexdigest() != INPUTS[PROFILE]:
        raise ValueError("Day 1 design token file does not match approved MY-FPL-DATA")
    return json.loads(raw)


def master_theme(kind):
    """Preview CLI/tests may omit env; both hosted production routes require it."""
    root = os.environ.get(ENV)
    if not root:
        return ""
    return render_theme(kind, load_profile(root), font_css(root))


def render_theme(kind, tokens, faces):
    if kind not in {"market", "review", "numbers", "broadcast"}:
        raise ValueError("Unknown Day 1 design surface")
    colors = tokens["colors"]
    sizes = tokens["font_sizes_min"]
    variables = {f"--d1-{k.replace('_','-')}": v for k, v in colors.items()}
    if any(not isinstance(v, str) or not re.fullmatch(r"#[0-9A-Fa-f]{6}", v) for v in variables.values()):
        raise ValueError("Invalid MY-FPL-DATA color")
    for key, pair in tokens["fdr"].items():
        if key not in "12345" or len(pair) != 2 or any(not re.fullmatch(r"#[0-9A-Fa-f]{6}", v) for v in pair):
            raise ValueError("Invalid MY-FPL-DATA FDR tile")
        variables[f"--d1-fdr-{key}"], variables[f"--d1-fdr-text-{key}"] = pair
    for k in ("generic", "label", "chip", "pitch_name", "fdr_tile"):
        if type(sizes[k]) is not int or not 32 <= sizes[k] <= 100:
            raise ValueError("Invalid MY-FPL-DATA type size")
        variables["--d1-size-"+k.replace("_","-")] = f"{sizes[k]}px"
    variables["--d1-display"] = "'Day1Shared Bebas Neue','Day1Shared Barlow Condensed',Arial,sans-serif"
    variables["--d1-label"] = "'Day1Shared Inter','Day1Shared Barlow Condensed',Arial,sans-serif"
    variables["--d1-number"] = "'Day1Shared Barlow Condensed',Arial,sans-serif"
    css = ":root{" + ";".join(f"{k}:{v}" for k,v in variables.items()) + "}"
    rules = Path(__file__).with_name("day1_master_surfaces.css").read_text()
    # Deliver only selectors for the requested renderer, so one theme cannot spill into another.
    surface = rules.split(f"/* surface:{kind} */", 1)[1].split("/* surface:", 1)[0]
    fdr = "".join(f".d1-fdr-{n}{{color:var(--d1-fdr-text-{n});background:var(--d1-fdr-{n})}}"
                  for n in range(1, 6))
    return "\n".join((faces, css, surface, fdr))


def boundary_theme():
    root = os.environ.get(ENV)
    if not root:
        return None
    tokens = load_profile(root)
    fonts = verified_fonts(root)
    inter = next(font["file"] for font, _ in fonts if font["family"] == "Inter")
    return tokens, Path(root) / "fonts" / inter


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--profile-root", required=True, type=Path)
    args = p.parse_args()
    materialize_source(args.profile_root, os.environ.get("FPL_DATA_READ_TOKEN"), design_only=True)
    root = args.profile_root / Path(PROFILE).parent
    for kind in ("market", "review", "numbers", "broadcast"):
        render_theme(kind, load_profile(root), font_css(root))
    print("Day 1: verified MY-FPL-DATA palette, FDR and font files.")


if __name__ == "__main__":
    main()
