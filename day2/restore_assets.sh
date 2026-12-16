#!/usr/bin/env bash
# Day 2 shares the original landscape idents/music, not Day 3's standalone artwork.
set -euo pipefail
: "${DAY2_ASSET_DIR:?DAY2_ASSET_DIR must be set}"

# Only point the shared restore at Day 2's scratch directory. The canonical
# generator pins the art revision, checks all music hashes and probes the files.
DAY1_ASSET_DIR="$DAY2_ASSET_DIR" bash scripts/restore_day1_assets.sh

# Day 2 uses the exact checked-in opening, not the generated Day 1 ident.
# Other shared assets retain their established source. Copy into scratch only.
repo_root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
source_opening="$repo_root/opening.mp4"
[[ -s "$source_opening" && ! "$source_opening" -ef "$DAY2_ASSET_DIR/opening.mp4" ]]
cp -- "$source_opening" "$DAY2_ASSET_DIR/opening.mp4"
cmp -- "$source_opening" "$DAY2_ASSET_DIR/opening.mp4"

# The MP4 durations belong to the Day 2 input contract; the mixer separately
# uses just the last six seconds of the program for the outro *music*.
python - "$DAY2_ASSET_DIR" <<'PY'
import json
import subprocess
import sys
from fractions import Fraction
from pathlib import Path

# The original opening has its own native frame rate and duration. The
# Day 2 mixer converts it to the selected delivery format without trimming.
opening = json.loads(subprocess.check_output([
    "ffprobe", "-v", "error", "-show_streams", "-show_format",
    "-of", "json", str(Path(sys.argv[1]) / "opening.mp4"),
]))
video = next(s for s in opening["streams"] if s["codec_type"] == "video")
if (video["width"] * 9 != video["height"] * 16
        or Fraction(video["avg_frame_rate"]) <= 0
        or float(video["duration"]) <= 0.5
        or not any(s["codec_type"] == "audio" for s in opening["streams"])):
    raise SystemExit("Day 2 checked-in opening is not a valid landscape A/V clip")

for filename, seconds in (("outro.mp4", 8),
                          ("popup.mp4", 3), ("trans.mp4", 4)):
    video, = json.loads(subprocess.check_output([
        "ffprobe", "-v", "error", "-select_streams", "v:0",
        "-show_entries", "stream=avg_frame_rate,nb_frames", "-of", "json",
        str(Path(sys.argv[1]) / filename),
    ]))["streams"]
    if Fraction(video["avg_frame_rate"]) != 30 or int(video["nb_frames"]) != seconds * 30:
        raise SystemExit(f"Invalid Day 2 {filename}: expected {seconds}s of 30fps video; got {video}")
print("[DAY 2] Approved landscape intro, outro, popup, transition and music verified.")
PY
