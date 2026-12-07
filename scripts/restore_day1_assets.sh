#!/usr/bin/env bash
# Build canonical Day 1 media from the approved public artwork and Creative Claw audio.
# This step deliberately does not restore or read media from any Google Drive folder.
set -euo pipefail

: "$DAY1_ASSET_DIR"
if [[ -z "$DAY1_ASSET_DIR" ]]; then
  echo "DAY1_ASSET_DIR must be set" >&2
  exit 1
fi

mkdir -p "$DAY1_ASSET_DIR"
python -m vortex.day1_prepare_assets "$DAY1_ASSET_DIR"

python - "$DAY1_ASSET_DIR" <<'PY'
import json
import math
import subprocess
import sys
from pathlib import Path
from PIL import Image

folder = Path(sys.argv[1])
required = (
    "opening.mp4", "outro.mp4", "popup.mp4", "trans.mp4",
    "opening.mp3", "outro.mp3", "Background_music.mp3",
    "1.png", "2.png", "3.png", "4.png", "5.png",
    "6.png", "7.png", "8.png", "9.png", "10.png",
)
missing = [
    name for name in required
    if not (folder / name).is_file() or (folder / name).stat().st_size <= 0
]
if missing:
    raise SystemExit("Generated Day 1 assets are missing: " + ", ".join(missing))

for index in range(1, 11):
    name = str(index) + ".png"
    with Image.open(folder / name) as image:
        if image.format != "PNG" or image.size != (3840, 2160):
            raise SystemExit(name + " is not a 16:9 3840x2160 PNG: " + str(image.size))
        image.verify()

def probe(path):
    data = subprocess.check_output(
        ["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)],
        text=True,
    )
    return json.loads(data)

def duration(payload, name):
    value = float(payload.get("format", {}).get("duration", 0))
    if not math.isfinite(value) or value <= 0:
        raise SystemExit(name + " has an invalid duration")
    return value

for name in ("opening.mp4", "outro.mp4", "popup.mp4", "trans.mp4"):
    info = probe(folder / name)
    video = next((s for s in info.get("streams", []) if s.get("codec_type") == "video"), None)
    if video is None or (video.get("width"), video.get("height")) != (3840, 2160):
        raise SystemExit(name + " is not 16:9 3840x2160")
    if str(video.get("avg_frame_rate") or "") != "30/1":
        raise SystemExit(name + " is not 30fps")
    if name in ("opening.mp4", "outro.mp4") and not any(
        s.get("codec_type") == "audio" for s in info.get("streams", [])
    ):
        raise SystemExit(name + " must contain its Creative Claw audio ident")
    duration(info, name)

for name in ("opening.mp3", "outro.mp3", "Background_music.mp3"):
    info = probe(folder / name)
    if not any(s.get("codec_type") == "audio" for s in info.get("streams", [])):
        raise SystemExit(name + " has no audio stream")
    measured = duration(info, name)
    if name in ("opening.mp3", "outro.mp3") and measured < 7.0:
        raise SystemExit(name + " is shorter than the eight-second ident target")
    if name == "Background_music.mp3" and measured < 30.0:
        raise SystemExit("Background music is too short for production mixing")

manifest = json.loads((folder / "day1_asset_manifest.json").read_text(encoding="utf-8"))
if manifest.get("aspect_ratio") != "16:9" or manifest.get("fps") != 30:
    raise SystemExit("Day 1 media manifest does not confirm 16:9 at 30fps")
if manifest.get("all_required_assets_present") is not True:
    raise SystemExit("Day 1 media manifest did not pass required asset validation")
print("[DAY 1 MEDIA] All assets verified: 16:9 artwork, 4K@30fps motion, Creative Claw MP3s.")
PY

echo "Day 1 production assets generated from FPL-SHORTS-1 and Creative Claw: PASS"
