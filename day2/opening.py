"""Day 2 opening: short visible cross-dissolve, never eight seconds of preroll."""
from pathlib import Path
import subprocess

OPENING_SECONDS = 0.6


def first_frame_visible(path: Path) -> bool:
    result = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", str(path), "-frames:v", "1",
         "-vf", "scale=160:90,format=rgb24", "-f", "rawvideo", "-"],
        check=True, capture_output=True, timeout=60,
    ).stdout
    if len(result) != 160 * 90 * 3:
        raise RuntimeError("Day 2 opening has no decodable first frame")
    # Detect black frames, not intentionally dark navy branding.
    return sum(max(result[i:i+3]) >= 40 for i in range(0, len(result), 3)) >= 144


def opening_filter(width, height, fps):
    # Both input first frames are held for the short transition. Blend ends on
    # the actual program's first frame; the original program remains stream-copy.
    base = (f"scale={width}:{height}:force_original_aspect_ratio=decrease:"
            f"force_divisible_by=2,pad={width}:{height}:(ow-iw)/2:(oh-ih)/2,"
            f"setsar=1,fps={fps},format=yuv420p,trim=end_frame=1,"
            f"setpts=PTS-STARTPTS,tpad=stop_mode=clone:stop_duration={OPENING_SECONDS}")
    return (f"[0:v]{base}[ident];[1:v]{base}[main];"
            f"[ident][main]blend=all_expr='A*(1-min(T/{OPENING_SECONDS},1))+"
            f"B*min(T/{OPENING_SECONDS},1)':shortest=1[v]")


def verify_start(program: Path, opening: Path) -> Path:
    if not first_frame_visible(program):
        raise RuntimeError("Day 2 main program begins with a black frame")
    # A blank ident is never included; cross-dissolve from the main visual
    # instead. The original ident audio remains on the short opening.
    return opening if first_frame_visible(opening) else program
