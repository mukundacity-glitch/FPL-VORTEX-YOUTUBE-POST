#!/usr/bin/env bash
# Day 2 shares the original landscape idents/music, not Day 3's standalone artwork.
set -euo pipefail
: "${DAY2_ASSET_DIR:?DAY2_ASSET_DIR must be set}"

# Only point the shared restore at Day 2's scratch directory. The canonical
# generator pins the art revision, checks all music hashes and probes the files.
DAY1_ASSET_DIR="$DAY2_ASSET_DIR" bash scripts/restore_day1_assets.sh

# The MP4 durations belong to the Day 2 input contract; the mixer separately
# uses just the last six seconds of the program for the outro *music*.
python - "$DAY2_ASSET_DIR" <<'PY'
import json
import subprocess
import sys
from fractions import Fraction
from pathlib import Path

for filename, seconds in (("outro.mp4", 8),
                          ("popup.mp4", 3), ("trans.mp4", 4)):
    video, = json.loads(subprocess.check_output([
        "ffprobe", "-v", "error", "-select_streams", "v:0",
        "-show_entries", "stream=avg_frame_rate,nb_frames", "-of", "json",
        str(Path(sys.argv[1]) / filename),
    ]))["streams"]
    if Fraction(video["avg_frame_rate"]) != 30 or int(video["nb_frames"]) != seconds * 30:
        raise SystemExit(f"Invalid Day 2 {filename}: expected {seconds}s of 30fps video; got {video}")
# Replace the generated ident with the exact repository opening, after
# restoring the other assets. Never modify the source or a Day 1 output.
from day2.opening import stage_opening
repo = Path(subprocess.check_output(["git", "rev-parse", "--show-toplevel"], text=True).strip())
seconds = stage_opening(repo / "opening.mp4", Path(sys.argv[1]) / "opening.mp4")
print(f"[DAY 2] Original opening staged: {seconds:.6f}s; outro, popup, transition and music verified.")
PY
