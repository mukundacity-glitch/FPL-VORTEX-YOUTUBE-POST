"""Prepare the four missing chip labels and stage only the sealed episode."""
import base64
import io
import os
from pathlib import Path
import re


def restore_chip_icons(source):
    from PIL import Image, ImageDraw, ImageFont
    from day3.prepare_assets import approved_font
    font = ImageFont.truetype(str(approved_font("BarlowCondensed-Bold.ttf")), 76)
    labels = {"bboost": "BB", "3xc": "TC", "wildcard": "WC", "freehit": "FH"}

    def icon(match):
        image = Image.new("RGBA", (160, 112))
        draw = ImageDraw.Draw(image)
        draw.rounded_rectangle((0, 0, 159, 111), radius=22, fill="#102233", outline="#d2ad62", width=5)
        draw.text((80, 56), labels[match[2]], anchor="mm", font=font, fill="#f9f8f2")
        stream = io.BytesIO()
        image.save(stream, "PNG")
        return match[1] + base64.b64encode(stream.getvalue()).decode("ascii")

    source = re.sub(r'("(\w+)":"data:image/png;base64,)ARCHIVE_ONLY_LEGACY_PNG_REMOVED', icon, source)
    if "ARCHIVE_ONLY_LEGACY_PNG_REMOVED" in source:
        raise ValueError("Unresolved notebook artwork")
    return source


def stage(root):
    from day3.publish_private import _one_final_video, _probe_video
    import subprocess
    video = _one_final_video(root)
    info = _probe_video(video)
    if (info["width"], info["height"]) != (3840, 2160) or info["duration"] <= 0:
        raise ValueError("Expected a complete UHD episode")
    subprocess.run(["ffmpeg", "-v", "error", "-xerror", "-i", str(video),
                    "-map", "0:v:0", "-map", "0:a:0", "-c", "copy", "-f", "null", "-"], check=True)
    final = root / "final.mp4"
    if not final.exists() or not final.samefile(video):
        final.unlink(missing_ok=True)
        os.link(video, final)


if __name__ == "__main__":
    stage(Path(os.environ["DAY3_OUTPUT_ROOT"]))
