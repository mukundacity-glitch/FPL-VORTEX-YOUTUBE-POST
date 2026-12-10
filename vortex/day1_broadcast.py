"""Frame the current Day 1 scene outputs with the shared broadcast rails."""

from datetime import datetime, timezone
import hashlib
import json
import os
from io import BytesIO
import base64
from pathlib import Path
import subprocess

from PIL import Image, ImageDraw

REVIEW_PANEL_CSS = Path(__file__).with_name("day1_review_panels.css")
PROJECT = Path(__file__).resolve().parents[1] / "tools" / "day1-broadcast"
# Crop windows describe the native renderer's furniture at 1920×1080.
SCENES = {
    "00_intro": (1, "The Gameweek Brief", 150, 1080),
    "gw_review": (2, "Gameweek Review", 198, 1042),
    "03_projected_goals": (3, "The Numbers Behind the Points", 170, 1020),
    "02_fdr": (4, "Market Outlook", 76, 1028),
    "04_value_board": (5, "The Value Board", 0, 1080),
}


# Approved landscape master A is downloaded by the existing asset-preparation
# step from the pinned FPL-SHORTS-1 raw URL. Use its native pixels, never the
# upscaled template or a reconstructed logo. No access to the source repo to write.
MASTER_A_BLOB = "8db2748ee2665af5035ebfb6f63aa7c55c7a230f"
MASTER_A_SIZE = (1672, 941)
BRAND_CROPS = ((16, 4, 590, 147), (1387, 7, 1644, 130))


def approved_brand_images(asset_dir=None):
    root = Path(asset_dir or os.environ.get("DAY1_ASSET_DIR",
                    "/content/drive/MyDrive/FPL_VORTEX/Assets"))
    source = root / "_templates" / "template_a_source.png"
    raw = source.read_bytes()
    if hashlib.sha1(f"blob {len(raw)}".encode() + b"\x00" + raw).hexdigest() != MASTER_A_BLOB:
        raise ValueError("Day 1 branding source differs from approved landscape master A")
    with Image.open(BytesIO(raw)) as master:
        if master.format != "PNG" or master.size != MASTER_A_SIZE:
            raise ValueError("Day 1 branding requires the approved landscape PNG")
        result = []
        for box in BRAND_CROPS:
            output = BytesIO()
            master.crop(box).save(output, format="PNG")
            result.append(output.getvalue())
    return tuple(result)


def approved_brand_uris(asset_dir=None):
    return tuple("data:image/png;base64," + base64.b64encode(raw).decode("ascii")
                 for raw in approved_brand_images(asset_dir))


def season_label(season_start=None):
    if season_start is None:
        now = datetime.now(timezone.utc)
        season_start = now.year if now.month >= 7 else now.year - 1
    return f"{season_start}/{(season_start + 1) % 100:02d}"


def scene_manifest(reports, review_gw, next_gw, fps, logo, *, review_status, latest_completed,
                   league_logo="", season_start=None):
    if not isinstance(review_gw, int) or not isinstance(next_gw, int) or not 1 <= review_gw < next_gw <= 38:
        raise ValueError("Expected a completed review gameweek and an upcoming planning gameweek")
    if review_gw != next_gw - 1 or review_status not in {"FINAL", "LIVE/PARTIAL"}:
        raise ValueError("Premium Day 1 needs the Gameweek immediately preceding the preview")
    if review_status == "FINAL" and review_gw != latest_completed:
        raise ValueError("Premium Day 1 final review must match the score-checked Gameweek")
    result = []
    for report in reports:
        key = report["key"]
        if key not in SCENES:
            continue
        number, title, top, bottom = SCENES[key]
        frames = round(report["duration"] * fps)
        if frames < 1:
            raise ValueError(f"{key} has no usable video frames")
        entry = dict(number=number, title=title, top=top, bottom=bottom, frames=frames,
                     label=f"GW{review_gw if key in {'gw_review', '03_projected_goals'} else next_gw}", logo=logo,
                     leagueLogo=league_logo, season=season_label(season_start))
        if key == "04_value_board" and report.get("value_board") is not None:
            payload = report["value_board"]
            if payload.get("nextGameweek") != next_gw:
                raise ValueError("Scene 05 board and episode gameweek disagree")
            if len(payload.get("starters", [])) != 11 or len(payload.get("bench", [])) != 4:
                raise ValueError("Scene 05 board must include 11 starters and four bench players")
            entry["valueBoard"] = payload
        result.append(entry)
    return result


def presentation_digest():
    digest = hashlib.sha256()
    for path in (Path(__file__), PROJECT / "index.jsx", PROJECT / "broadcast.css",
                 PROJECT / "render-rails.cjs", PROJECT / "package-lock.json"):
        digest.update(path.read_bytes())
    return digest.hexdigest()


def render_rails(scenes, work):
    work.mkdir(parents=True, exist_ok=True)
    manifest = work / "scenes.json"
    manifest.write_text(json.dumps(scenes), encoding="utf-8")
    if scenes:
        subprocess.run(["node", str(PROJECT / "render-rails.cjs"), str(manifest.resolve())], check=True)


def video_filter(scene, index, rails_index, work, width, height, fps):
    """Keep source timing and aspect ratio. Rail rasters have transparent content windows."""
    number = scene["number"]
    scale = min(1, 868 / (scene["bottom"] - scene["top"]))
    out_w = 2 * int(width * scale / 2)
    out_h = 2 * int(height * (scene["bottom"] - scene["top"]) * scale / 2160)
    x = 2 * ((width - out_w) // 4)
    y = 2 * int((112 * height / 1080 + (868 * height / 1080 - out_h) / 2) / 2)
    crop_y = 2 * int(scene["top"] * height / 2160)
    crop_h = 2 * int((scene["bottom"] - scene["top"]) * height / 2160)
    inputs = []
    for label in ("settled", "entrance"):
        source = work / f"rail-{number}-{label}.png"
        target = work / f"alpha-{number}-{label}.png"
        with Image.open(source) as rail:
            rgba = rail.convert("RGBA").resize((width, height), Image.Resampling.LANCZOS)
            ImageDraw.Draw(rgba).rectangle((x, y, x + out_w - 1, y + out_h - 1), fill=(0, 0, 0, 0))
            rgba.save(target)
        inputs += ["-framerate", str(fps), "-i", str(target)]
    filters = [
        f"[{index}:v:0]scale={width}:{height}:flags=lanczos,crop={width}:{crop_h}:0:{crop_y},"
        f"scale={out_w}:{out_h},pad={width}:{height}:{x}:{y},fps={fps},setsar=1,setpts=PTS-STARTPTS[b{index}]",
        f"[b{index}][{rails_index}:v]overlay=eof_action=repeat[r{index}]",
        f"[{rails_index + 1}:v]format=rgba,loop=loop={round(.8 * fps)}:size=1:start=0,fade=t=out:st=0:d=0.8:alpha=1[e{index}]",
        f"[r{index}][e{index}]overlay=eof_action=pass,format=yuv420p[v{index}]",
    ]
    return inputs, filters
