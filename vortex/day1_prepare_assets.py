"""Day 1 media generation, restored from the 30fps landscape-only generator at
403ce9b0186a854d6104c836cc913511ff039d40. Independent of later Day 3 changes.
Original artwork, Creative Claw sources and rendering settings are preserved.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import urllib.request
from pathlib import Path
from typing import Any

from PIL import Image

# Only these verified landscape 16:9 master templates are used. Portrait artwork is excluded.
TEMPLATE_URLS = {
    "A": "https://raw.githubusercontent.com/mukundacity-glitch/FPL-SHORTS-1/da00456477983494bd7fcd64d927852bc23c4d86/file_00000000086c81f9a74e655be7455c0c.png",
    "B": "https://raw.githubusercontent.com/mukundacity-glitch/FPL-SHORTS-1/da00456477983494bd7fcd64d927852bc23c4d86/file_000000000bac81f99f529f38efcd282a.png",
}

# FPL VORTEX music assets created in Creative Claw for this workflow.
AUDIO_URLS = {
    "opening.mp3": "https://cdn.creativeclaw.co/u/49ca4ab6/audio/9d005a6a-d0d9-43a2-8d29-1de37de99e81.mp3",
    "outro.mp3": "https://cdn.creativeclaw.co/u/49ca4ab6/audio/fe539d51-2024-41e6-bdc2-221e92234201.mp3",
    "Background_music.mp3": "https://cdn.creativeclaw.co/u/49ca4ab6/audio/56f496d2-86f2-4c8f-8e2f-4dba9c591c49.mp3",
}

# Approved audio byte identities are taken from the same Creative Claw asset IDs
# recorded in the repository's 0603f229996f50b5f9728b3f344401f6c7605b94 media source.
AUDIO_SHA256 = {
    "opening.mp3": "4f14399d07aa80f1314329541032b44261ea1f9468741c33dd92abc56fe85f3f",
    "outro.mp3": "9e0a84bc61d40fa618b7f471fcee651b1ce1d0e01a7c24505c49745f4dafcb16",
    "Background_music.mp3": "355c7956f7f1e7af4c622b19e7ae48ab4f8798de239a1294d169e6904f52312b",
}
ASSET_CONTRACT_VERSION = 1

# Reuse only the approved master artwork; never fabricate or redraw the logos.
PNG_TEMPLATE_MAP = {
    "1.png": "A",
    "2.png": "B",
    "3.png": "A",
    "4.png": "A",
    "5.png": "B",
    "8.png": "B",
    "9.png": "A",
    "10.png": "B",
}

WIDTH = 3840
HEIGHT = 2160
FPS = 30
OPENING_SECONDS = 8.0
OUTRO_SECONDS = 8.0
POPUP_SECONDS = 3.0
TRANSITION_SECONDS = 4.0


def _download(url: str, destination: Path, *, minimum_bytes: int = 1024) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    pending = destination.with_name(destination.name + ".pending")
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "FPL-VORTEX-GitHub-Actions/1.0"},
    )
    try:
        with urllib.request.urlopen(request, timeout=90) as response, pending.open("wb") as output:
            while True:
                chunk = response.read(1024 * 1024)
                if not chunk:
                    break
                output.write(chunk)
        if not pending.is_file() or pending.stat().st_size < minimum_bytes:
            raise RuntimeError(f"Downloaded asset is empty or truncated: {url}")
        pending.replace(destination)
    finally:
        pending.unlink(missing_ok=True)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _download_template(label: str, url: str, asset_dir: Path) -> Path:
    raw = asset_dir / "_templates" / f"template_{label.lower()}_source.png"
    normalized = asset_dir / f"template_{label.lower()}.png"
    _download(url, raw, minimum_bytes=10_000)
    with Image.open(raw) as image:
        image.verify()
    with Image.open(raw) as image:
        width, height = image.size
        ratio_error = abs((width / height) - (16 / 9))
        if width < 1280 or height < 720 or ratio_error > 0.003:
            raise RuntimeError(
                f"FPL-SHORTS-1 template {label} must be a usable 16:9 PNG; "
                f"received {width}x{height}."
            )
        rendered = image.convert("RGB").resize(
            (WIDTH, HEIGHT), Image.Resampling.LANCZOS
        )
        pending = normalized.with_name(normalized.name + ".pending")
        try:
            rendered.save(pending, format="PNG", optimize=True)
            with Image.open(pending) as check:
                check.verify()
            pending.replace(normalized)
        finally:
            pending.unlink(missing_ok=True)
    return normalized


def _copy_template_images(templates: dict[str, Path], asset_dir: Path) -> dict[str, str]:
    mapping: dict[str, str] = {}
    for filename, label in PNG_TEMPLATE_MAP.items():
        source = templates[label]
        target = asset_dir / filename
        temporary = target.with_name(target.name + ".pending")
        try:
            shutil.copyfile(source, temporary)
            with Image.open(temporary) as image:
                image.verify()
            temporary.replace(target)
        finally:
            temporary.unlink(missing_ok=True)
        mapping[filename] = f"FPL-SHORTS-1 template {label}"
    # The existing notebook expects these two numbered positions as well.
    for filename, source_name in (("6.png", "5.png"), ("7.png", "8.png")):
        shutil.copyfile(asset_dir / source_name, asset_dir / filename)
        mapping[filename] = f"copy of {source_name}"
    for filename in (*PNG_TEMPLATE_MAP.keys(), "6.png", "7.png"):
        with Image.open(asset_dir / filename) as image:
            if image.size != (WIDTH, HEIGHT):
                raise RuntimeError(
                    f"{filename} is {image.width}x{image.height}, expected {WIDTH}x{HEIGHT}."
                )
    return mapping


def _run_ffmpeg(arguments: list[str]) -> None:
    subprocess.run(
        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", *arguments],
        check=True,
        timeout=600,
    )


def _render_ident(image: Path, audio: Path, destination: Path, duration: float, *, closing: bool) -> None:
    fade_start = max(0.0, duration - 0.8)
    zoom = (
        "zoompan=z='min(zoom+0.00012,1.035)':"
        "x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':"
        f"d=1:s={WIDTH}x{HEIGHT}:fps={FPS},format=yuv420p"
    )
    audio_filter = (
        "aresample=48000,aformat=channel_layouts=stereo,"
        f"apad=pad_dur={duration:.3f},atrim=duration={duration:.3f},"
        "afade=t=in:st=0:d=0.20,"
        f"afade=t=out:st={fade_start:.3f}:d=0.80,"
        "alimiter=limit=0.97"
    )
    temporary = destination.with_name(destination.stem + ".pending.mp4")
    try:
        _run_ffmpeg([
            "-loop", "1", "-framerate", str(FPS), "-i", str(image),
            "-i", str(audio),
            "-vf", zoom, "-af", audio_filter,
            "-map", "0:v:0", "-map", "1:a:0",
            "-t", f"{duration:.3f}", "-r", str(FPS),
            "-c:v", "libx264", "-preset", "medium", "-crf", "20",
            "-pix_fmt", "yuv420p", "-threads", "4",
            "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
            "-movflags", "+faststart", str(temporary),
        ])
        if not temporary.is_file() or temporary.stat().st_size < 100_000:
            raise RuntimeError(f"{destination.name} was not rendered correctly.")
        temporary.replace(destination)
    finally:
        temporary.unlink(missing_ok=True)


def _render_silent_still(image: Path, destination: Path, duration: float) -> None:
    temporary = destination.with_name(destination.stem + ".pending.mp4")
    try:
        _run_ffmpeg([
            "-loop", "1", "-framerate", str(FPS), "-i", str(image),
            "-t", f"{duration:.3f}",
            "-vf", f"scale={WIDTH}:{HEIGHT},setsar=1,format=yuv420p",
            "-r", str(FPS), "-an",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "22",
            "-threads", "4", "-pix_fmt", "yuv420p",
            "-movflags", "+faststart", str(temporary),
        ])
        if not temporary.is_file() or temporary.stat().st_size < 50_000:
            raise RuntimeError(f"{destination.name} was not rendered correctly.")
        temporary.replace(destination)
    finally:
        temporary.unlink(missing_ok=True)


def prepare_assets(asset_dir: Path) -> dict[str, Any]:
    asset_dir = asset_dir.resolve()
    asset_dir.mkdir(parents=True, exist_ok=True)

    templates = {
        label: _download_template(label, url, asset_dir)
        for label, url in TEMPLATE_URLS.items()
    }
    downloaded_audio: dict[str, Path] = {}
    for filename, url in AUDIO_URLS.items():
        destination = asset_dir / filename
        _download(url, destination, minimum_bytes=10_000)
        if _sha256(destination) != AUDIO_SHA256[filename]:
            raise RuntimeError(f"Approved Day 1 audio checksum mismatch: {filename}")
        downloaded_audio[filename] = destination

    # Replace any stale local numbered PNGs with the approved repository artwork.
    image_mapping = _copy_template_images(templates, asset_dir)

    _render_ident(
        asset_dir / "1.png",
        downloaded_audio["opening.mp3"],
        asset_dir / "opening.mp4",
        OPENING_SECONDS,
        closing=False,
    )
    _render_ident(
        asset_dir / "10.png",
        downloaded_audio["outro.mp3"],
        asset_dir / "outro.mp4",
        OUTRO_SECONDS,
        closing=True,
    )
    _render_silent_still(asset_dir / "8.png", asset_dir / "popup.mp4", POPUP_SECONDS)
    _render_silent_still(asset_dir / "1.png", asset_dir / "trans.mp4", TRANSITION_SECONDS)

    required = [
        "opening.mp3", "outro.mp3", "Background_music.mp3",
        "opening.mp4", "outro.mp4", "popup.mp4", "trans.mp4",
        "1.png", "2.png", "3.png", "4.png", "5.png",
        "6.png", "7.png", "8.png", "9.png", "10.png",
    ]
    missing = [filename for filename in required if not (asset_dir / filename).is_file()
               or (asset_dir / filename).stat().st_size == 0]
    if missing:
        raise RuntimeError("Generated Day 1 assets are missing: " + ", ".join(missing))

    manifest = {
        "version": 2,
        "asset_contract_version": ASSET_CONTRACT_VERSION,
        "source_repository": "https://github.com/mukundacity-glitch/FPL-SHORTS-1",
        "source_revision": "da00456477983494bd7fcd64d927852bc23c4d86",
        "aspect_ratio": "16:9",
        "image_size": [WIDTH, HEIGHT],
        "fps": FPS,
        "images": image_mapping,
        "template_sha256": {
            label: _sha256(path) for label, path in templates.items()
        },
        "audio": {
            filename: {
                "source": url,
                "sha256": _sha256(asset_dir / filename),
            }
            for filename, url in AUDIO_URLS.items()
        },
        "generated_video": {
            "opening.mp4": {"duration_seconds": OPENING_SECONDS, "audio": "opening.mp3"},
            "outro.mp4": {"duration_seconds": OUTRO_SECONDS, "audio": "outro.mp3"},
            "popup.mp4": {"duration_seconds": POPUP_SECONDS, "audio": False},
            "trans.mp4": {"duration_seconds": TRANSITION_SECONDS, "audio": False},
        },
        "all_required_assets_present": True,
    }
    manifest_path = asset_dir / "day1_asset_manifest.json"
    pending_manifest = manifest_path.with_name(manifest_path.name + ".pending")
    try:
        pending_manifest.write_text(
            json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        pending_manifest.replace(manifest_path)
    finally:
        pending_manifest.unlink(missing_ok=True)
    print(
        "[DAY 1] Restored branded 16:9 repository artwork and generated opening, "
        "outro, popup, transition and music assets. No Drive media copy was used."
    )
    return manifest


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("asset_dir", type=Path)
    prepare_assets(parser.parse_args().asset_dir)
