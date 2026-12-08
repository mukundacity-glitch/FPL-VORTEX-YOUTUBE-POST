"""Exact, fail-closed source adapters for protected video notebooks."""
from __future__ import annotations
from .landscape import enabled, profile

def once(source: str, old: str, new: str) -> str:
    if source.count(old) != 1:
        raise ValueError("Landscape source contract changed: " + old[:100])
    return source.replace(old, new, 1)

def patch_day1(source: str) -> str:
    if not enabled(): return source
    p = profile()
    source = once(source, "VIDEO_WIDTH, VIDEO_HEIGHT, VIDEO_FPS = 3840, 2160, 24", f"VIDEO_WIDTH, VIDEO_HEIGHT, VIDEO_FPS = {p['width']}, {p['height']}, {p['fps']}")
    source = once(source, 'globals().get("GW_REVIEW_MOTION_CAPTURE_FPS", min(FPS, 20))', 'FPS')
    source = once(source, 'globals().get("CELL20_MOTION_CAPTURE_FPS", FPS)', 'FPS')
    source = once(source, 'if os.environ.get("VORTEX_DAY1_PREMIUM_BROADCAST") == "1":', 'if os.environ.get("VORTEX_DAY1_PREMIUM_BROADCAST") == "1" and os.environ.get("VORTEX_LANDSCAPE_4K40") != "1":')
    return source

def patch_day3(cell_index: int, source: str) -> str:
    if not enabled(): return source
    fps = profile()["fps"]
    if cell_index == 1:
        for name in ("fps", "cell20_capture_fps", "gw_review_capture_fps"):
            source = once(source, f'"{name}": 24,', f'"{name}": {fps},')
        source = once(source, "(3840, 2160, 24)", f"(3840, 2160, {fps})")
    if cell_index == 35:
        source = once(source, "(3840, 2160, 24)", f"(3840, 2160, {fps})")
        source = source.replace("3840x2160 at 24fps", f"3840x2160 at {fps}fps").replace("native 4K/24fps", f"native 4K/{fps}fps")
    return source

def patch_wc_setup(source: str) -> str:
    if not enabled(): return source
    fps = profile()["fps"]
    source = once(source, "if final_fps not in (24,30):raise ValueError('Final FPS must be 24 or 30')", f"if final_fps != {fps}:raise ValueError('Final FPS must be {fps}')")
    return source
