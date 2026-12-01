from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import urllib.request
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image, ImageEnhance

ARTWORK = (
    "https://raw.githubusercontent.com/mukundacity-glitch/Vortexnews-bot-Xpost/"
    "4be24d3dbcc5ba158bc02a04240228544c722165/assets/branding/"
    "file_000000000bac81f99f529f38efcd282a.png",
    "67b52ffaefbe6530420f9857d818e75252a9b50baf4b49660e42e98f9129ad03",
)
AUDIO_ROOT = "https://cdn.creativeclaw.co/u/49ca4ab6/audio"
AUDIO = {
    "opening.mp3": (
        "9d005a6a-d0d9-43a2-8d29-1de37de99e81",
        "4f14399d07aa80f1314329541032b44261ea1f9468741c33dd92abc56fe85f3f",
    ),
    "outro.mp3": (
        "fe539d51-2024-41e6-bdc2-221e92234201",
        "9e0a84bc61d40fa618b7f471fcee651b1ce1d0e01a7c24505c49745f4dafcb16",
    ),
    "Background_music.mp3": (
        "56f496d2-86f2-4c8f-8e2f-4dba9c591c49",
        "355c7956f7f1e7af4c622b19e7ae48ab4f8798de239a1294d169e6904f52312b",
    ),
}
# One restrained tint per existing notebook asset slot. Card HTML stays unchanged.
BACKGROUNDS = (
    "#0c1420", "#151a27", "#122021", "#201b2b", "#161f2c",
    "#142225", "#201f27", "#151e30", "#212129", "#171e26",
)
WIDTH, HEIGHT, FPS = 3840, 2160, 24
SIZE = (WIDTH, HEIGHT)


def _download(url: str, digest: str, target: Path) -> None:
    request = urllib.request.Request(url, headers={"User-Agent": "FPL-VORTEX-Day3"})
    with urllib.request.urlopen(request, timeout=45) as response, target.open("wb") as output:
        shutil.copyfileobj(response, output)
    with target.open("rb") as supplied:
        actual = hashlib.file_digest(supplied, "sha256").hexdigest()
    if actual != digest:
        raise RuntimeError(f"Unexpected contents for Day 3 media file {target.name}")


def _backgrounds(source: Path, staging: Path) -> None:
    with Image.open(source) as artwork:
        if artwork.format != "PNG" or abs(artwork.width / artwork.height - 16 / 9) > .003:
            raise ValueError("Day 3 master artwork must be a landscape 16:9 PNG")
        master = artwork.convert("RGB").resize(SIZE, Image.Resampling.LANCZOS)

    muted = ImageEnhance.Color(master).enhance(.40)
    muted = ImageEnhance.Brightness(muted).enhance(.64)
    for index, tint in enumerate(BACKGROUNDS, start=1):
        Image.blend(muted, Image.new("RGB", SIZE, tint), .44).save(
            staging / f"{index}.png"
        )
    ImageEnhance.Color(master).enhance(.72).save(staging / "ident.png")


def _render(image: Path, target: Path, duration: int, audio: Path | None = None) -> None:
    inputs = ["-i", str(audio)] if audio else []
    sound = [
        "-map", "1:a:0", "-af",
        f"apad,atrim=duration={duration},afade=t=in:d=0.12,"
        f"afade=t=out:st={duration - .55}:d=0.55",
        "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2",
    ] if audio else ["-an"]
    # Fade luminance only. Keep the framing and typography of the supplied artwork.
    picture = "setsar=1,format=yuv420p"
    if audio:
        picture += f",fade=t=in:d=0.12,fade=t=out:st={duration - .35}:d=0.35"
    subprocess.run([
        "ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-y",
        "-loop", "1", "-framerate", str(FPS), "-i", str(image), *inputs,
        "-map", "0:v:0", "-vf", picture, "-t", str(duration), *sound,
        "-c:v", "libx264", "-preset", "ultrafast", "-crf", "21", "-threads", "4",
        "-movflags", "+faststart", str(target),
    ], check=True, timeout=300)


def prepare_assets(asset_dir: Path) -> None:
    asset_dir.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".day3-media-", dir=asset_dir) as temporary:
        staging = Path(temporary)
        artwork = staging / "master.png"
        _download(*ARTWORK, artwork)
        for filename, (identifier, digest) in AUDIO.items():
            _download(f"{AUDIO_ROOT}/{identifier}.mp3", digest, staging / filename)
        _backgrounds(artwork, staging)

        _render(staging / "ident.png", staging / "opening.mp4", 8, staging / "opening.mp3")
        _render(staging / "ident.png", staging / "outro.mp4", 8, staging / "outro.mp3")
        _render(staging / "8.png", staging / "popup.mp4", 3)
        _render(staging / "1.png", staging / "trans.mp4", 4)
        output_names = [
            *(f"{index}.png" for index in range(1, 11)),
            *AUDIO, "opening.mp4", "outro.mp4", "popup.mp4", "trans.mp4",
        ]
        for name in output_names:
            if not (staging / name).stat().st_size:
                raise RuntimeError(f"Empty Day 3 media file: {name}")
        for name in output_names:
            (staging / name).replace(asset_dir / name)
        manifest = staging / "day3_asset_manifest.json"
        manifest.write_text(json.dumps({
            "artwork": ARTWORK[0],
            "artwork_sha256": ARTWORK[1],
            "background_tints": dict(zip(output_names[:10], BACKGROUNDS)),
            "audio_sha256": {name: spec[1] for name, spec in AUDIO.items()},
            "video_fps": FPS,
            "files": output_names,
        }, indent=2) + "\n", encoding="utf-8")
        manifest.replace(asset_dir / manifest.name)
    print(f"Prepared {len(output_names)} Day 3 media files from GitHub and Creative Claw.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("asset_dir", type=Path)
    prepare_assets(parser.parse_args().asset_dir)
