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
    # avg_frame_rate is a container statistic, not a playback clock. In
    # particular, reordered H.264 pictures and AAC/TS padding can alter the
    # duration used to derive it without changing any presentation timestamp.
    # Verify the actual packet timeline and, in verify_delivery, the A/V
    # stream spans. Never infer a second clock by dividing count by average.
    if seam_error > Fraction(2, 5):
        raise RuntimeError("Day 2 total mux join drift exceeds 400 ms")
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
            "packet_count": len(pts), "cadence_discontinuities": seams,
            "presentation_seconds": float((pts[-1] - pts[0]) * tick + period),
            "join_drift_seconds": float(seam_error)}


def verify_delivery(path, expected, *, max_seams=MAX_SEAMS):
    """Probe the actual file, including all presentation timestamps, without decoding."""
    def probe(*args):
        return json.loads(subprocess.check_output(
            ["ffprobe", "-v", "error", *args, "-of", "json", str(path)], text=True))
    streams = probe("-show_streams")["streams"]
    packets = probe("-select_streams", "v:0", "-show_packets",
                    "-show_entries", "packet=pts")["packets"]
    receipt = verify_streams(streams, expected, packets, max_seams=max_seams)
    video = next(s for s in streams if s["codec_type"] == "video")
    audio = next(s for s in streams if s["codec_type"] == "audio")
    try:
        vs, vd = Fraction(video["start_time"]), Fraction(video["duration"])
        astart, ad = Fraction(audio["start_time"]), Fraction(audio["duration"])
        present = Fraction(str(receipt["presentation_seconds"]))
    except (KeyError, ValueError, TypeError, ZeroDivisionError) as error:
        raise RuntimeError("Day 2 MP4 is missing a valid audio/video duration") from error
    # Keep the existing media assembly 400 ms duration contract. Check the
    # actual video presentation span and both stream endpoints independently.
    budget = Fraction(2, 5)
    if vd <= 0 or ad <= 0 or abs(vd - present) > budget:
        raise RuntimeError("Day 2 MP4 video duration does not match its frame timeline")
    if abs(vs - astart) > budget or abs(vs + vd - astart - ad) > budget:
        raise RuntimeError("Day 2 MP4 audio and video timelines are misaligned")
    return receipt
