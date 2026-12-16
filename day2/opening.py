"""Day 2 only: stage the checked-in opening and use its video clock."""
from __future__ import annotations

from fractions import Fraction
import json
import math
from pathlib import Path
import shutil
import subprocess
import tempfile


def video_duration(stream: dict) -> float:
    """Use video timestamps, not the longer AAC/container duration."""
    try:
        seconds = float(int(stream["duration_ts"]) * Fraction(stream["time_base"]))
    except (KeyError, TypeError, ValueError, ZeroDivisionError):
        try:
            seconds = float(stream["duration"])
        except (KeyError, TypeError, ValueError) as exc:
            raise RuntimeError("Day 2 opening video duration unavailable") from exc
    if not math.isfinite(seconds) or seconds <= 0.5:
        raise RuntimeError("Day 2 opening video duration is invalid")
    return seconds


def stage_opening(source: Path, destination: Path) -> float:
    """Validate and copy the original MP4 byte-for-byte into Day 2 scratch."""
    source = source.resolve(strict=True)
    if source == destination.resolve():
        raise ValueError("Day 2 opening destination must be a separate scratch file")
    with tempfile.TemporaryDirectory(prefix=".opening-", dir=destination.parent) as work:
        staged = Path(work) / "opening.mp4"
        shutil.copyfile(source, staged)
        info = json.loads(subprocess.check_output([
            "ffprobe", "-v", "error", "-show_streams", "-of", "json", str(staged),
        ], text=True))
        streams = info["streams"]
        video = [s for s in streams if s.get("codec_type") == "video" and not s.get("disposition", {}).get("attached_pic")]
        audio = [s for s in streams if s.get("codec_type") == "audio"]
        if len(video) != 1 or not audio:
            raise RuntimeError("Day 2 opening requires one video and an audio stream")
        width, height = int(video[0]["width"]), int(video[0]["height"])
        if height <= 0 or abs(width / height - 16 / 9) > 0.003:
            raise RuntimeError("Day 2 opening must be 16:9")
        seconds = video_duration(video[0])
        staged.replace(destination)
    return seconds
