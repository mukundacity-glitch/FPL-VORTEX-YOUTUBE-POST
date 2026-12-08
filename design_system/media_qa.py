"""Offline media acceptance checks. No provider calls or publishing."""
from __future__ import annotations
import hashlib
import json
import math
import re
import subprocess
from fractions import Fraction
from pathlib import Path


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()


def run(args: list[str], timeout: int = 1800) -> str:
    result = subprocess.run(args, capture_output=True, text=True, timeout=timeout, check=False)
    if result.returncode:
        raise ValueError(f'{args[0]} failed ({result.returncode})')
    return result.stdout if args[0] == 'ffprobe' else result.stderr


def measure(path: Path, *, final: bool = True) -> dict:
    path = Path(path)
    if not path.is_file():
        raise ValueError('Media file missing')
    raw = json.loads(run(['ffprobe', '-v', 'error', '-show_streams', '-show_format', '-of', 'json', str(path)]))
    videos = [s for s in raw['streams'] if s['codec_type'] == 'video' and not s.get('disposition', {}).get('attached_pic')]
    audios = [s for s in raw['streams'] if s['codec_type'] == 'audio']
    if len(videos) != 1 or len(audios) != 1:
        raise ValueError('Exactly one video and one audio stream required')
    v, a = videos[0], audios[0]
    duration = float(raw['format']['duration'])
    fps = float(Fraction(v['avg_frame_rate']))
    if not math.isfinite(duration) or duration <= 0 or not math.isfinite(fps) or fps <= 0:
        raise ValueError('Invalid media duration or frame rate')
    from .landscape import enabled as landscape_enabled, profile as landscape_profile, require_video_stream
    expected_fps = landscape_profile()["fps"] if landscape_enabled() else 24
    if final and landscape_enabled():
        require_video_stream(v)
    if final and ((v['width'], v['height']) != (3840, 2160) or abs(fps-expected_fps) > 0.01 or v['codec_name'] != 'h264' or v.get('pix_fmt') != 'yuv420p' or a['codec_name'] != 'aac' or int(a['sample_rate']) != 48000 or a['channels'] != 2):
        raise ValueError(f'Final media must be 4K{expected_fps} H.264 yuv420p and 48kHz stereo AAC')
    vd, ad = float(v.get('duration', duration)), float(a.get('duration', duration))
    if not all(math.isfinite(x) and x > 0 for x in (vd, ad)) or abs(vd-ad) > max(0.25, 2/fps):
        raise ValueError('Audio/video stream duration mismatch')
    run(['ffmpeg', '-v', 'error', '-xerror', '-threads', '2', '-i', str(path), '-map', '0:v:0', '-map', '0:a:0', '-f', 'null', '-'])
    log = run(['ffmpeg', '-hide_banner', '-nostats', '-i', str(path), '-vn', '-af', 'loudnorm=print_format=json', '-f', 'null', '-'])
    blocks = re.findall(r'\{\s*"input_i".*?\}', log, re.S)
    if not blocks:
        raise ValueError('Audio loudness measurement unavailable')
    loud = json.loads(blocks[-1])
    lufs, peak = float(loud['input_i']), float(loud['input_tp'])
    if not all(map(math.isfinite, (lufs, peak))) or lufs < -45 or peak > 0:
        raise ValueError('Silence or clipping detected')
    return dict(sha256=sha256(path), width=v['width'], height=v['height'], fps=fps,
                duration=duration, video_codec=v['codec_name'], audio_codec=a['codec_name'],
                sample_rate=int(a['sample_rate']), channels=a['channels'],
                loudness_lufs=lufs, true_peak_dbtp=peak, decode_ok=True, final_profile=final)


def write_receipt(path: Path, receipt: dict) -> None:
    pending = path.with_suffix(path.suffix + '.pending')
    pending.write_text(json.dumps(receipt, indent=2, allow_nan=False) + '\n', encoding='utf-8')
    pending.replace(path)
