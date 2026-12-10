"""Frame the current Day 1 scene outputs with the shared broadcast rails."""

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess

from PIL import Image, ImageDraw

REVIEW_PANEL_CSS = Path(__file__).with_name("day1_review_panels.css")
PROJECT = Path(__file__).resolve().parents[1] / "tools" / "day1-broadcast"
DESIGN_TOKENS = PROJECT / "design-system" / "tokens.json"
FDR_STYLE = PROJECT / "design-system" / "fdr.css"
DESIGN = json.loads(DESIGN_TOKENS.read_text(encoding="utf-8"))
# Crop windows describe the native renderer's furniture at 1920×1080.
SCENES = {
    "00_intro": (1, "The Gameweek Brief", 150, 1080),
    "gw_review": (2, "Gameweek Review", 198, 1042),
    "03_projected_goals": (3, "The Numbers Behind the Points", 170, 1020),
    "02_fdr": (4, "Market Outlook", 76, 1028),
    "04_value_board": (5, "The Value Board", 0, 1080),
}


def season_label(season_start=None):
    if season_start is None:
        now = datetime.now(timezone.utc)
        season_start = now.year if now.month >= 7 else now.year - 1
    return f"{season_start}/{(season_start + 1) % 100:02d}"


def scene_manifest(reports, review_gw, next_gw, fps, *, review_status, latest_completed,
                   season_start=None):
    if not isinstance(review_gw, int) or not isinstance(next_gw, int) or not 1 <= review_gw < next_gw <= 38:
        raise ValueError("Expected a completed review gameweek and an upcoming planning gameweek")
    if review_gw != next_gw - 1 or review_status not in {"FINAL", "LIVE/PARTIAL"}:
        raise ValueError("Premium Day 1 needs the Gameweek immediately preceding the preview")
    if review_status == "FINAL" and review_gw != latest_completed:
        raise ValueError("Premium Day 1 final review must match the score-checked Gameweek")
    result = []
    season = season_label(season_start)
    for report in reports:
        key = report["key"]
        if key not in SCENES:
            continue
        number, title, top, bottom = SCENES[key]
        frames = round(report["duration"] * fps)
        if frames < 1:
            raise ValueError(f"{key} has no usable video frames")
        entry = dict(day=1, number=number, title=title, top=top, bottom=bottom, frames=frames,
                     label=f"GW{review_gw if key in {'gw_review', '03_projected_goals'} else next_gw}",
                     season=season, theme=DESIGN["sceneThemes"][key])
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
    files = [
        Path(__file__), DESIGN_TOKENS, FDR_STYLE, PROJECT / "index.jsx", PROJECT / "BroadcastFrame.jsx",
        PROJECT / "broadcast.css", PROJECT / "render-rails.cjs", PROJECT / "package-lock.json",
        *sorted((PROJECT / "public" / "brand").glob("*.png")),
        *sorted((PROJECT / "design-system" / "fonts").glob("*.woff2")),
    ]
    for path in files:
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
    content = DESIGN["layout"]["content"]
    canvas = DESIGN["canvas"]
    source_height = scene["bottom"] - scene["top"]
    scale = min(1, content["width"] / canvas["width"], content["height"] / source_height)
    height_ratio = height / canvas["height"]
    out_w = 2 * int(width * scale / 2)
    out_h = 2 * int(height_ratio * source_height * scale / 2)
    x = 2 * ((width - out_w) // 4)
    y = 2 * int((content["y"] * height_ratio + (content["height"] * height_ratio - out_h) / 2) / 2)
    crop_y = 2 * int(scene["top"] * height_ratio / 2)
    crop_h = 2 * int(source_height * height_ratio / 2)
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
