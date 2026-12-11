from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image, ImageEnhance

SOURCE = Path(__file__).resolve().parent / "assets"
ARTWORK = "67b52ffaefbe6530420f9857d818e75252a9b50baf4b49660e42e98f9129ad03"
AUDIO = {
    "opening.mp3": "4f14399d07aa80f1314329541032b44261ea1f9468741c33dd92abc56fe85f3f",
    "outro.mp3": "9e0a84bc61d40fa618b7f471fcee651b1ce1d0e01a7c24505c49745f4dafcb16",
    "Background_music.mp3": "355c7956f7f1e7af4c622b19e7ae48ab4f8798de239a1294d169e6904f52312b",
}
FONT_DIGESTS = {
    'BarlowCondensed-Bold.ttf': 'e476562ec9c1e16cf16475895b511f08c804f438cc9a9f80a44ea50a0eeb5b65',
    'BarlowCondensed-ExtraBold.ttf': '724c9c25952d5f4a2d87185d9767aa006144c5f0d944dc05bf7d5d603551c260',
    'BarlowCondensed-Medium.ttf': '262bd143292ce479ee0cd09a42b47ab173fca8e9c6eb5ed0b5c8a845bc371d17',
    'BarlowCondensed-Regular.ttf': '583cec5da3b84bc4dc7c9c72e2a565c94d34e431518b19d7e250b7830ad5f996',
    'BarlowCondensed-SemiBold.ttf': '7b619d14bc2327509a9ef32b0890f709626f7ecc9ff61191c2a4314c5499d2d9',
    'Montserrat[wght].ttf': '0f7b311b2f3279e4eef9b2f968bcdbab6e28f4daeb1f049f4f278a902bcd82f7',
}


def approved_font(filename: str) -> Path:
    if filename not in FONT_DIGESTS:
        raise ValueError("Unapproved Day 3 font")
    path = SOURCE / "fonts" / filename
    with path.open("rb") as font:
        if hashlib.file_digest(font, "sha256").hexdigest() != FONT_DIGESTS[filename]:
            raise RuntimeError("Bundled Day 3 font checksum mismatch")
    return path


# One restrained tint per existing notebook asset slot. Card HTML stays unchanged.
BACKGROUNDS = (
    "#0c1420", "#151a27", "#122021", "#201b2b", "#161f2c",
    "#142225", "#201f27", "#151e30", "#212129", "#171e26",
)
WIDTH, HEIGHT, FPS = 3840, 2160, 60
SIZE = (WIDTH, HEIGHT)


def _copy_verified(source: Path, digest: str, target: Path) -> None:
    with source.open("rb") as supplied, target.open("wb") as output:
        shutil.copyfileobj(supplied, output)
    with target.open("rb") as supplied:
        if hashlib.file_digest(supplied, "sha256").hexdigest() != digest:
            raise RuntimeError(f"Unexpected contents for Day 3 media file {target.name}")


def _backgrounds(source: Path, staging: Path) -> None:
    with Image.open(source) as artwork:
        if artwork.format != "PNG" or abs(artwork.width / artwork.height - 16 / 9) > .003:
            raise ValueError("Day 3 master artwork must be a landscape 16:9 PNG")
        graphic = artwork.convert("RGB")
        graphic.thumbnail(SIZE, Image.Resampling.LANCZOS)
        master = Image.new("RGB", SIZE, "#0c1420")
        master.paste(graphic, ((WIDTH - graphic.width) // 2, (HEIGHT - graphic.height) // 2))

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
        _copy_verified(SOURCE / "master.png", ARTWORK, artwork)
        for filename, digest in AUDIO.items():
            _copy_verified(SOURCE / filename, digest, staging / filename)
        _backgrounds(artwork, staging)

        _render(staging / "ident.png", staging / "opening.mp4", 2, staging / "opening.mp3")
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
            "artwork": "day3/assets/master.png",
            "artwork_sha256": ARTWORK,
            "background_tints": dict(zip(output_names[:10], BACKGROUNDS)),
            "audio_sha256": AUDIO,
            "video_fps": FPS,
            "files": output_names,
        }, indent=2) + "\n", encoding="utf-8")
        manifest.replace(asset_dir / manifest.name)
    print(f"Prepared {len(output_names)} Day 3 media files from checksum-verified repository assets.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("asset_dir", type=Path)
    prepare_assets(parser.parse_args().asset_dir)
