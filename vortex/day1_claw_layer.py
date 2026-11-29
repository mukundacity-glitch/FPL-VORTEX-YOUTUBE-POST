"""Optional, evidence-logged Creative Claw visual layer for the Day 1 opening.

The layer overlays a short, approved Creative Claw MP4 on the opening pictures only.
The existing final-video audio stream is stream-copied without re-encoding. With no
DAY1_CLAW_BUMPER_URL, the final MP4 is left untouched.
"""
from __future__ import annotations

import argparse
import hashlib
import ipaddress
import json
import math
import os
import shutil
import subprocess
import tempfile
from fractions import Fraction
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener


DEFAULT_OUTPUT_ROOT = Path("/content/drive/MyDrive/FPL_VORTEX/FIRST VIDEO")
MAX_BUMPER_BYTES = 120 * 1024 * 1024
MAX_BUMPER_SECONDS = 8.0
MIN_BUMPER_SECONDS = 0.5
MANIFEST_NAME = "day1_creative_claw.json"


def _validate_https_url(value: str) -> tuple[str, str]:
    parts = urlsplit(str(value).strip())
    if parts.scheme.lower() != "https" or not parts.hostname:
        raise ValueError("Creative Claw bumper URL must use HTTPS")
    if parts.username or parts.password or parts.port not in (None, 443):
        raise ValueError("Creative Claw bumper URL contains an unsupported authority")
    host = parts.hostname.lower().rstrip(".")
    if host in {"localhost"} or host.endswith((".localhost", ".local", ".internal")):
        raise ValueError("Creative Claw bumper URL cannot target a local host")
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        pass
    else:
        if not address.is_global:
            raise ValueError("Creative Claw bumper URL cannot target a private or reserved IP")
    return parts.geturl(), host


class _SafeHTTPSRedirect(HTTPRedirectHandler):
    def redirect_request(self, request, fp, code, message, headers, newurl):
        _validate_https_url(newurl)
        return super().redirect_request(request, fp, code, message, headers, newurl)


def _download_bumper(url: str, destination: Path) -> tuple[str, str]:
    safe_url, source_host = _validate_https_url(url)
    opener = build_opener(_SafeHTTPSRedirect())
    request = Request(
        safe_url,
        headers={"User-Agent": "FPL-VORTEX-Day1/1.0", "Accept": "video/mp4,application/octet-stream"},
    )
    total = 0
    digest = hashlib.sha256()
    with opener.open(request, timeout=30) as response:
        _validate_https_url(response.geturl())
        length = response.headers.get("Content-Length")
        if length:
            try:
                if int(length) > MAX_BUMPER_BYTES:
                    raise ValueError("Creative Claw bumper exceeds the 120 MiB download limit")
            except ValueError as error:
                if "120 MiB" in str(error):
                    raise
                raise ValueError("Creative Claw bumper has an invalid Content-Length") from error
        with Path(destination).open("wb") as target:
            while True:
                chunk = response.read(1024 * 1024)
                if not chunk:
                    break
                total += len(chunk)
                if total > MAX_BUMPER_BYTES:
                    raise ValueError("Creative Claw bumper exceeds the 120 MiB download limit")
                target.write(chunk)
                digest.update(chunk)
    if total <= 0:
        raise RuntimeError("Creative Claw returned an empty bumper file")
    return digest.hexdigest(), source_host


def _run(command: list[str]) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(command, check=True, capture_output=True, text=True)
    except subprocess.CalledProcessError as error:
        detail = (error.stderr or error.stdout or "unknown media command failure").strip()
        raise RuntimeError(f"Creative Claw media command failed: {detail[-3000:]}") from error


def _probe(path: Path) -> dict:
    result = _run([
        "ffprobe", "-v", "error", "-show_streams", "-show_format",
        "-of", "json", str(path),
    ])
    payload = json.loads(result.stdout)
    streams = payload.get("streams") or []
    videos = [item for item in streams if item.get("codec_type") == "video"]
    audios = [item for item in streams if item.get("codec_type") == "audio"]
    if len(videos) != 1:
        raise RuntimeError(f"Expected one video stream in {path.name}; found {len(videos)}")
    video = videos[0]
    try:
        duration = float(payload.get("format", {}).get("duration") or video.get("duration") or 0)
    except (TypeError, ValueError):
        duration = 0.0
    if not math.isfinite(duration) or duration <= 0:
        raise RuntimeError(f"Media duration is missing or invalid: {path.name}")
    try:
        fps = Fraction(str(video.get("avg_frame_rate") or video.get("r_frame_rate") or "0/1"))
    except (ValueError, ZeroDivisionError):
        fps = Fraction(0, 1)
    if fps <= 0:
        raise RuntimeError(f"Video frame rate is missing or invalid: {path.name}")
    return {
        "width": int(video.get("width") or 0),
        "height": int(video.get("height") or 0),
        "fps": fps,
        "duration": duration,
        "audio": [
            {
                "codec": str(item.get("codec_name") or ""),
                "sample_rate": str(item.get("sample_rate") or ""),
                "channels": int(item.get("channels") or 0),
            }
            for item in audios
        ],
        "has_audio": bool(audios),
    }


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def build_overlay_filter(width: int, height: int, fps: Fraction, seconds: float) -> str:
    if width <= 0 or height <= 0 or fps <= 0 or not MIN_BUMPER_SECONDS <= seconds <= MAX_BUMPER_SECONDS:
        raise ValueError("Creative Claw overlay dimensions, frame rate or duration are invalid")
    rate = f"{fps.numerator}/{fps.denominator}"
    return (
        f"[0:v]setpts=PTS-STARTPTS[base];"
        f"[1:v]scale={width}:{height}:force_original_aspect_ratio=increase,"
        f"crop={width}:{height},setsar=1,fps={rate},format=yuv420p,"
        f"setpts=PTS-STARTPTS[claw];"
        f"[base][claw]overlay=0:0:eof_action=pass:repeatlast=0:shortest=0:"
        f"enable='between(t,0,{seconds:.6f})',format=yuv420p[v]"
    )


def _write_json_atomic(path: Path, payload: dict) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp")
    temporary.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(temporary, path)


def _resolve_final_video(output_root: Path, mp4_dir: Path, qa: dict) -> Path:
    configured = str(qa.get("final_file") or "").strip()
    if configured:
        candidate = Path(configured)
        if candidate.is_absolute():
            candidate = candidate.resolve()
            if candidate.parent != mp4_dir.resolve():
                raise RuntimeError("Final QA points outside the Day 1 MP4 directory")
        else:
            if candidate.parent != Path("."):
                raise RuntimeError("Final QA must identify a file in the MP4 directory")
            candidate = mp4_dir / candidate.name
    else:
        matches = sorted(path for path in mp4_dir.glob("*COMBINED*.mp4") if path.is_file())
        if len(matches) != 1:
            raise RuntimeError("Expected exactly one Day 1 combined MP4")
        candidate = matches[0]
    if not candidate.is_file() or candidate.stat().st_size <= 0:
        raise FileNotFoundError(f"Day 1 final MP4 is missing or empty: {candidate.name}")
    return candidate


def apply_claw_layer(
    output_root: Path = DEFAULT_OUTPUT_ROOT,
    *,
    bumper_url: str | None = None,
) -> dict:
    root = Path(output_root).resolve()
    data_dir = root / "DATA"
    mp4_dir = root / "MP4"
    data_dir.mkdir(parents=True, exist_ok=True)
    url = (bumper_url if bumper_url is not None else os.environ.get("DAY1_CLAW_BUMPER_URL", "")).strip()
    manifest_path = data_dir / MANIFEST_NAME

    if not url:
        record = {
            "version": "DAY1-CREATIVE-CLAW-V1",
            "provider": "Creative Claw",
            "applied": False,
            "status": "skipped",
            "reason": "No creative_claw_bumper_url input was supplied",
        }
        _write_json_atomic(manifest_path, record)
        qa_path = data_dir / "final_video_qa.json"
        if qa_path.is_file():
            qa = json.loads(qa_path.read_text(encoding="utf-8"))
            qa["creative_claw_layer"] = record
            _write_json_atomic(qa_path, qa)
        print("[DAY 1 CLAW] Skipped: no optional bumper supplied; existing video is unchanged.")
        return record

    safe_url, source_host = _validate_https_url(url)
    qa_path = data_dir / "final_video_qa.json"
    if not qa_path.is_file():
        raise FileNotFoundError("Day 1 final-video QA is missing before Creative Claw overlay")
    qa = json.loads(qa_path.read_text(encoding="utf-8"))
    if qa.get("passed") is not True:
        raise RuntimeError("Day 1 QA has not passed; refusing Creative Claw overlay")
    final_video = _resolve_final_video(root, mp4_dir, qa)
    before_sha = _sha256(final_video)
    original = _probe(final_video)
    if (original["width"], original["height"]) != (3840, 2160):
        raise RuntimeError("Creative Claw overlay requires the existing true-4K Day 1 master")
    if not original["has_audio"]:
        raise RuntimeError("Day 1 master has no audio stream to preserve")

    with tempfile.TemporaryDirectory(prefix=".day1-claw-layer-", dir=str(mp4_dir)) as staging:
        work = Path(staging)
        bumper = work / "claw-bumper.mp4"
        bumper_sha, final_host = _download_bumper(safe_url, bumper)
        if final_host != source_host:
            raise RuntimeError("Creative Claw bumper host changed during download")
        bumper_probe = _probe(bumper)
        if bumper_probe["duration"] < MIN_BUMPER_SECONDS or bumper_probe["duration"] > MAX_BUMPER_SECONDS:
            raise RuntimeError(
                f"Creative Claw bumper must be between {MIN_BUMPER_SECONDS:g} and "
                f"{MAX_BUMPER_SECONDS:g} seconds; found {bumper_probe['duration']:.2f}"
            )
        overlay_seconds = min(bumper_probe["duration"], original["duration"])
        if overlay_seconds < MIN_BUMPER_SECONDS:
            raise RuntimeError("Creative Claw bumper has too little usable opening footage")
        graph = build_overlay_filter(
            original["width"], original["height"], original["fps"], overlay_seconds,
        )
        staged = work / final_video.name
        _run([
            "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
            "-i", str(final_video), "-i", str(bumper),
            "-filter_complex", graph,
            "-map", "[v]", "-map", "0:a?",
            "-map_metadata", "0",
            "-c:v", "libx264", "-preset", "fast", "-crf", "18",
            "-pix_fmt", "yuv420p", "-r", f"{original['fps'].numerator}/{original['fps'].denominator}",
            "-c:a", "copy", "-movflags", "+faststart", str(staged),
        ])
        after = _probe(staged)
        if (after["width"], after["height"]) != (original["width"], original["height"]):
            raise RuntimeError("Creative Claw overlay changed the Day 1 resolution")
        if abs(after["duration"] - original["duration"]) > max(0.15, 2.0 / float(original["fps"])):
            raise RuntimeError("Creative Claw overlay changed the Day 1 programme duration")
        if after["audio"] != original["audio"]:
            raise RuntimeError("Creative Claw overlay changed the original audio stream format")
        output_sha = _sha256(staged)
        os.replace(staged, final_video)

    record = {
        "version": "DAY1-CREATIVE-CLAW-V1",
        "provider": "Creative Claw",
        "applied": True,
        "status": "applied",
        "visual_effect": "video-only overlay over the opening; no extra runtime",
        "source_host": source_host,
        "bumper_sha256": bumper_sha,
        "bumper_duration_seconds": round(bumper_probe["duration"], 3),
        "overlay_duration_seconds": round(overlay_seconds, 3),
        "source_video_sha256": before_sha,
        "final_video_sha256": output_sha,
        "resolution": [original["width"], original["height"]],
        "fps": float(original["fps"]),
        "original_audio": "copied from the Day 1 master without re-encoding",
    }
    qa["creative_claw_layer"] = record
    qa["external_media_integration"] = dict(qa.get("external_media_integration") or {})
    if qa["external_media_integration"].get("applied") is True:
        qa["external_media_integration"]["final_sha256"] = output_sha
        qa["external_media_integration"]["final_duration"] = after["duration"]
    _write_json_atomic(qa_path, qa)
    _write_json_atomic(manifest_path, record)
    print(
        f"[DAY 1 CLAW] PASS: {overlay_seconds:.2f}s visual overlay; "
        "4K dimensions and original audio stream format preserved."
    )
    return record


def main() -> None:
    parser = argparse.ArgumentParser(description="Apply an optional Creative Claw visual layer to Day 1")
    parser.add_argument(
        "--output-root",
        type=Path,
        default=Path(os.environ.get("DAY1_OUTPUT_ROOT", DEFAULT_OUTPUT_ROOT)),
    )
    parser.add_argument("--bumper-url", default=None)
    args = parser.parse_args()
    apply_claw_layer(args.output_root, bumper_url=args.bumper_url)


if __name__ == "__main__":
    main()
