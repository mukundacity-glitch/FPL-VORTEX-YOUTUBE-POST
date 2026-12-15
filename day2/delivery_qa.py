"""Day 2 delivery: validate actual video presentation cadence after stream-copy joins."""
import json
import subprocess
from fractions import Fraction

# The existing notebook master gate permits 0.05 fps of mux timing drift.
MAX_AVERAGE_DRIFT = Fraction(1, 20)
MAX_SEAMS = 6  # five joins within six scenes, plus the shared opening


def verify_streams(streams, expected, packets, *, max_seams=MAX_SEAMS):
    width, height, fps = expected
    video = [s for s in streams if s.get("codec_type") == "video"]
    audio = [s for s in streams if s.get("codec_type") == "audio"]
    if len(video) != 1 or len(audio) != 1:
        raise RuntimeError("Day 2 delivery requires exactly one video and one audio stream")
    v = video[0]
    if (v.get("width"), v.get("height"), v.get("codec_name")) != (width, height, "h264"):
        raise RuntimeError("Day 2 delivery resolution or H.264 codec mismatch")
    if audio[0].get("codec_name") != "aac":
        raise RuntimeError("Day 2 delivery requires AAC audio")
    try:
        average = Fraction(v["avg_frame_rate"])
        tick = Fraction(v["time_base"])
        pts = sorted(int(p["pts"]) for p in packets)
    except (KeyError, TypeError, ValueError, ZeroDivisionError) as error:
        raise RuntimeError("Day 2 delivery frame timing is invalid") from error
    if tick <= 0 or average <= 0:
        raise RuntimeError(f"Day 2 average cadence mismatch: {average} vs {fps}")
    if len(pts) < fps * 2:
        raise RuntimeError("Day 2 delivery has insufficient video packets")
    if v.get("nb_frames") not in (None, "N/A") and int(v["nb_frames"]) != len(pts):
        raise RuntimeError("Day 2 video packet count disagrees with its container")
    period = Fraction(1, fps)
    # r_frame_rate is a guessed base rate, not necessarily the presentation
    # cadence (e.g. 50/1 for a 10-fps stream with one offset concat join).
    jitter = max(2 * tick, Fraction(1, 1000))
    regular_error = Fraction(0)
    seam_error = Fraction(0)
    seam_budget = max(2 * period, Fraction(1, 8))
    seams = 0
    for left, right in zip(pts, pts[1:]):
        delta = (right - left) * tick
        error = delta - period
        if delta <= 0 or abs(error) > seam_budget:
            raise RuntimeError("Day 2 video contains an invalid frame timestamp gap")
        if abs(error) > jitter:
            seams += 1
            seam_error += abs(error)
        else:
            regular_error += error
    # Container average includes seam delays and rounding at the end of the
    # stream. Bound the implied elapsed-time error, not a fixed fps delta:
    # the same AAC padding has a larger impact on a shorter video.
    nominal_duration = len(pts) * period
    implied_duration = len(pts) / average
    if seam_error > Fraction(2, 5):
        raise RuntimeError("Day 2 total mux join drift exceeds 400 ms")
    if abs(implied_duration - nominal_duration) > seam_error + period + jitter * (max_seams + 1):
        raise RuntimeError(f"Day 2 container duration disagrees with presentation cadence: {average} vs {fps}")
    if seams > max_seams:
        raise RuntimeError("Day 2 video contains excessive cadence discontinuities")
    # A genuinely different rate (including 29.97 instead of 30) drifts
    # throughout each segment; integer timestamp rounding does not accumulate.
    # Sub-millisecond offsets at known joins are indistinguishable from
    # timestamp rounding. Budget for all permitted joins, even if an offset
    # was too small to count as a discontinuity above.
    if abs(regular_error) > jitter * (max_seams + 1):
        raise RuntimeError("Day 2 video presentation cadence differs from its configured rate")
    return {"nominal_fps": float(fps), "average_fps": float(average),
            "packet_count": len(pts), "cadence_discontinuities": seams}


def verify_delivery(path, expected, *, max_seams=MAX_SEAMS):
    """Probe the actual file, including all presentation timestamps, without decoding."""
    def probe(*args):
        return json.loads(subprocess.check_output(
            ["ffprobe", "-v", "error", *args, "-of", "json", str(path)], text=True))
    streams = probe("-show_streams")["streams"]
    packets = probe("-select_streams", "v:0", "-show_packets",
                    "-show_entries", "packet=pts")["packets"]
    return verify_streams(streams, expected, packets, max_seams=max_seams)
