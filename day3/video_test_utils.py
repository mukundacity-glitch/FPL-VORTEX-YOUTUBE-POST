from __future__ import annotations

import subprocess
from pathlib import Path


def write_valid_test_mp4(path: Path, *, duration: float = 1.0) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
            "-f", "lavfi", "-i", f"testsrc2=size=640x360:rate=30:duration={duration}",
            "-f", "lavfi", "-i", "anullsrc=channel_layout=stereo:sample_rate=48000",
            "-t", f"{duration:.3f}",
            "-map", "0:v:0", "-map", "1:a:0",
            "-c:v", "libx264", "-preset", "ultrafast", "-crf", "35",
            "-pix_fmt", "yuv420p", "-r", "30",
            "-c:a", "aac", "-b:a", "64k", "-ar", "48000", "-ac", "2",
            "-movflags", "+faststart", str(path),
        ],
        check=True, capture_output=True, text=True, timeout=90,
    )
    if not path.is_file() or path.stat().st_size <= 0:
        raise AssertionError(f"Test fixture MP4 was not generated: {path}")
    return path


def write_valid_test_mp3(text: str, path: Path, *, duration: float = 0.7) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
            "-f", "lavfi", "-i", f"sine=frequency=660:sample_rate=24000:duration={duration}",
            "-c:a", "libmp3lame", "-q:a", "9", str(path),
        ],
        check=True, capture_output=True, text=True, timeout=90,
    )
    if not path.is_file() or path.stat().st_size <= 0:
        raise AssertionError(f"Test fixture MP3 was not generated: {path}")
    return path
