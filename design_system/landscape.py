"""Requested native landscape profile, separate from legacy and vertical outputs."""
from __future__ import annotations
import json
import os
from fractions import Fraction
from pathlib import Path
from .theme import _blob_hash

ROOT = Path(__file__).resolve().parent

def enabled() -> bool:
    return os.environ.get("VORTEX_LANDSCAPE_4K40") == "1"

def profile() -> dict:
    raw = (ROOT / "landscape_video.json").read_bytes()
    pin = json.loads((ROOT / "landscape_video.lock.json").read_text())
    if _blob_hash(raw) != pin["git_blob_sha"]:
        raise ValueError("Landscape profile checksum mismatch")
    return json.loads(raw)

def require_video_stream(stream: dict) -> None:
    p = profile()
    try:
        fps = Fraction(stream["avg_frame_rate"])
        sar = stream.get("sample_aspect_ratio")
        valid = (int(stream["width"]), int(stream["height"])) == (p["width"], p["height"]) and fps == p["fps"] and sar in ("1:1", "1/1")
    except (KeyError, ValueError, TypeError, ZeroDivisionError):
        valid = False
    if not valid:
        raise ValueError("Expected native landscape 3840x2160, 40 FPS, square pixels")
