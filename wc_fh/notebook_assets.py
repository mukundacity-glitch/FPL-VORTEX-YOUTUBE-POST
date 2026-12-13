"""Recover only PNGs stripped from the repository notebook archive."""
from base64 import b64encode
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageDraw


def archived_artwork():
    master = Path(__file__).resolve().parents[1] / "day3/assets/master.png"
    pitch = Image.new("RGB", (1920, 1080), "#155540")
    draw = ImageDraw.Draw(pitch)
    for y in range(0, 1080, 180):
        draw.rectangle((0, y, 1919, y + 89), fill="#1e654f")
    stream = BytesIO()
    pitch.save(stream, "PNG")
    return {"WC_clean.png": b64encode(master.read_bytes()).decode("ascii"),
            "grass_pitch.png": b64encode(stream.getvalue()).decode("ascii")}


def patch_artwork(source):
    if "ARCHIVE_ONLY_LEGACY_PNG_REMOVED" not in source:
        return source
    lines = source.splitlines(keepends=True)
    for i, line in enumerate(lines):
        if line.startswith("_vx_asset_payloads = ") and line.count("ARCHIVE_ONLY_LEGACY_PNG_REMOVED") == 2:
            lines[i] = ("from wc_fh.notebook_assets import archived_artwork\n"
                        "_vx_asset_payloads = archived_artwork()\n")
    result = "".join(lines)
    if "ARCHIVE_ONLY_LEGACY_PNG_REMOVED" in result:
        raise ValueError("Unresolved WC/FH notebook artwork")
    return result
