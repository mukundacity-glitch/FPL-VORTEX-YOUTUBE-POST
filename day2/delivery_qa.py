"""Day 2 delivery gate: verify nominal cadence separately from container average."""
from fractions import Fraction

# MPEG-TS concatenation uses segment duration including AAC packet padding.
# Permit only small mux timing drift, not alternate delivery frame rates.
MAX_AVERAGE_DRIFT = Fraction(1, 50)


def verify_streams(streams, expected):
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
        nominal = Fraction(v["r_frame_rate"])
        average = Fraction(v["avg_frame_rate"])
    except (KeyError, TypeError, ValueError, ZeroDivisionError) as error:
        raise RuntimeError("Day 2 delivery frame-rate metadata is invalid") from error
    if nominal != fps or average <= 0 or abs(average - fps) > MAX_AVERAGE_DRIFT:
        raise RuntimeError(f"Day 2 cadence mismatch: nominal={nominal}, average={average}, expected={fps}")
    return {"nominal_fps": float(nominal), "average_fps": float(average)}
