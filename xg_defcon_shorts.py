from __future__ import annotations

import asyncio
import json
import math
import re
import subprocess
import textwrap
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont, ImageOps

from xg_defcon_pipeline import REPORTS, read_report_metadata, root_path

WIDTH = 1920
HEIGHT = 1080
FPS = 30
CLIP_SECONDS = 6.5
INTRO_SECONDS = 8.0
OUTRO_SECONDS = 8.0
TRANSITION_SECONDS = 0.40
SECTIONS_PER_REPORT = 3
VOICE = "en-GB-RyanNeural"
VOICE_RATE = "+10%"
VOICE_PITCH = "-2Hz"
TEMPLATE_BY_REPORT = {
    "xG": "template_a.png",
    "DEFCON": "template_b.png",
    "GAME_STATE": "template_c.png",
}


def command(*arguments: str) -> None:
    subprocess.run(arguments, check=True, timeout=900)


def font(size: int, *, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    name = "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"
    try:
        return ImageFont.truetype(name, size)
    except OSError:
        return ImageFont.load_default()


def fit_lines(text: str, max_length: int, max_lines: int) -> list[str]:
    lines: list[str] = []
    normalized = re.sub(r"\s+", " ", text).strip()
    for line in textwrap.wrap(normalized, width=max_length, break_long_words=False):
        if len(lines) >= max_lines:
            break
        lines.append(line)
    return lines


def fit_font(draw: ImageDraw.ImageDraw, text: str, max_width: int, initial: int = 40) -> ImageFont.ImageFont:
    size = initial
    while size >= 20:
        selected = font(size, bold=True)
        bounds = draw.textbbox((0, 0), text, font=selected)
        if bounds[2] - bounds[0] <= max_width:
            return selected
        size -= 1
    return font(20, bold=True)


def clean_caption(caption_path: Path) -> list[str]:
    return [
        re.sub(r"\s+", " ", line).strip()
        for line in caption_path.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    ]


def narration_script(report: str, heading: str, insight: str, gameweek: int) -> str:
    lead = {
        "xG": "Expected goals.",
        "DEFCON": "Defensive contributions.",
        "GAME_STATE": "Game state.",
    }[report]
    phrase = re.sub(r"\s+", " ", insight).strip().strip("•-–— ")
    words = phrase.split()
    if len(words) > 13:
        phrase = " ".join(words[:13]).rstrip(" ,;:.") + "."
    script = (
        f"{lead} {phrase} "
        f"These figures cover all twenty clubs through Gameweek {gameweek}."
    )
    # Keep voice clips comfortably inside each animated card, avoiding clipped speech.
    tokens = script.split()
    if len(tokens) > 22:
        script = " ".join(tokens[:21]).rstrip(" ,;:.") + "."
    return script


async def _synthesise_async(text: str, destination: Path) -> None:
    import edge_tts

    communicate = edge_tts.Communicate(
        text,
        VOICE,
        rate=VOICE_RATE,
        pitch=VOICE_PITCH,
    )
    await communicate.save(str(destination))


def synthesize_narration(text: str, destination: Path) -> float:
    destination.parent.mkdir(parents=True, exist_ok=True)
    asyncio.run(_synthesise_async(text, destination))
    if not destination.is_file() or destination.stat().st_size < 1_000:
        raise RuntimeError(f"British-English narration was not generated: {destination.name}")
    return probe_duration(destination)


def probe_video(path: Path) -> dict[str, Any]:
    completed = subprocess.run(
        ["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)],
        check=True,
        capture_output=True,
        text=True,
    )
    return json.loads(completed.stdout)


def probe_duration(path: Path) -> float:
    completed = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=noprint_wrappers=1:nokey=1", str(path)],
        check=True,
        capture_output=True,
        text=True,
    )
    duration = float(completed.stdout.strip())
    if not math.isfinite(duration) or duration <= 0:
        raise RuntimeError(f"Invalid media duration: {path.name}")
    return duration


def draw_header(canvas: Image.Image, heading: str, gameweek: int, season: str) -> None:
    draw = ImageDraw.Draw(canvas, "RGBA")
    # The source template owns both logos and the footer. Only use the centre gap.
    title = heading.upper()
    selected_font = fit_font(draw, title, max_width=760, initial=40)
    draw.text(
        (960, 67),
        title,
        font=selected_font,
        fill=(255, 255, 255, 255),
        anchor="mm",
        stroke_width=2,
        stroke_fill=(4, 15, 25, 220),
    )
    subtitle = f"GW{gameweek}  •  PREMIER LEAGUE {season}"
    draw.text(
        (960, 122),
        subtitle,
        font=font(22, bold=True),
        fill=(215, 239, 232, 255),
        anchor="mm",
        stroke_width=1,
        stroke_fill=(4, 15, 25, 200),
    )


def render_ident_frame(
    template_path: Path,
    destination: Path,
    heading: str,
    gameweek: int,
    season: str,
) -> None:
    with Image.open(template_path) as source:
        canvas = source.convert("RGBA").resize((WIDTH, HEIGHT), Image.Resampling.LANCZOS)
    draw_header(canvas, heading, gameweek, season)
    destination.parent.mkdir(parents=True, exist_ok=True)
    canvas.convert("RGB").save(destination, format="PNG", optimize=True)


def render_card(
    chart_path: Path,
    caption_path: Path,
    template_path: Path,
    destination: Path,
    report: str,
    heading: str,
    gameweek: int,
    season: str,
    part: int,
) -> str:
    with Image.open(template_path) as source:
        canvas = source.convert("RGBA").resize((WIDTH, HEIGHT), Image.Resampling.LANCZOS)
    draw_header(canvas, heading, gameweek, season)
    painter = ImageDraw.Draw(canvas, "RGBA")

    # Keep the original header logos and footer untouched. The data panel sits only
    # in the central open area specified by the FPL-SHORTS-1 template guidelines.
    panel = (120, 215, 1800, 875)
    painter.rounded_rectangle(
        panel,
        radius=22,
        fill=(3, 12, 22, 224),
        outline=(112, 225, 204, 205),
        width=3,
    )
    painter.text(
        (160, 240),
        f"{report}  /  VIEW {part + 1} OF {SECTIONS_PER_REPORT}",
        font=font(28, bold=True),
        fill=(123, 241, 222, 255),
    )

    chart_x, chart_y = 160, 292
    chart_width, chart_height = 1600, 505
    with Image.open(chart_path) as source:
        chart = source.convert("RGB")
    image_height = max(1, round(chart.height * chart_width / chart.width))
    chart = chart.resize((chart_width, image_height), Image.Resampling.LANCZOS)
    if image_height > chart_height:
        crop_start = round((image_height - chart_height) * part / (SECTIONS_PER_REPORT - 1))
        visible = chart.crop((0, crop_start, chart_width, crop_start + chart_height))
    else:
        visible = ImageOps.pad(
            chart,
            (chart_width, chart_height),
            method=Image.Resampling.LANCZOS,
            color="#F5F4EF",
            centering=(0.5, 0.5),
        )
    canvas.paste(visible.convert("RGBA"), (chart_x, chart_y))

    caption_lines = clean_caption(caption_path)
    candidates = caption_lines[1:] if len(caption_lines) > 1 else caption_lines
    insight = candidates[min(part, len(candidates) - 1)] if candidates else "Validated official Premier League data"
    insight = re.sub(r"\s+", " ", insight).strip()
    for index, line in enumerate(fit_lines(insight, max_length=82, max_lines=1)):
        painter.text(
            (160, 825 + index * 30),
            line,
            font=font(22, bold=True),
            fill=(255, 255, 255, 255),
        )

    destination.parent.mkdir(parents=True, exist_ok=True)
    canvas.convert("RGB").save(destination, format="PNG", optimize=True)
    return insight


def animate_still(source: Path, destination: Path, duration: float) -> None:
    frame_count = math.ceil(duration * FPS)
    effect = (
        "zoompan=z='min(zoom+0.00018,1.035)':"
        "x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':"
        f"d=1:s={WIDTH}x{HEIGHT}:fps={FPS},"
        "setsar=1,format=yuv420p"
    )
    command(
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-loop", "1", "-framerate", str(FPS), "-i", str(source),
        "-vf", effect, "-t", f"{duration:.3f}",
        "-frames:v", str(frame_count), "-r", str(FPS),
        "-an", "-c:v", "libx264", "-preset", "veryfast",
        "-crf", "20", "-pix_fmt", "yuv420p", str(destination),
    )


def vtt_time(seconds: float) -> str:
    milliseconds = max(0, round(seconds * 1000))
    hours, remainder = divmod(milliseconds, 3_600_000)
    minutes, remainder = divmod(remainder, 60_000)
    whole_seconds, millis = divmod(remainder, 1000)
    return f"{hours:02d}:{minutes:02d}:{whole_seconds:02d}.{millis:03d}"


def write_captions(path: Path, cues: list[dict[str, Any]]) -> None:
    lines = ["WEBVTT", ""]
    for index, cue in enumerate(cues, 1):
        lines.extend([
            str(index),
            f"{vtt_time(cue['start'])} --> {vtt_time(cue['end'])}",
            cue["text"],
            "",
        ])
    path.write_text("\n".join(lines), encoding="utf-8")


def assemble_video(
    clips: list[tuple[Path, float]],
    music: Path,
    opening_music: Path,
    outro_music: Path,
    voices: list[dict[str, Any]],
    final_path: Path,
) -> float:
    for path, _ in clips:
        if not path.is_file() or path.stat().st_size < 1_000:
            raise RuntimeError(f"Video segment is missing or empty: {path.name}")
    for audio in (music, opening_music, outro_music):
        if not audio.is_file() or audio.stat().st_size < 1_000:
            raise RuntimeError(f"Creative Claw audio asset is missing or empty: {audio.name}")

    arguments = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error"]
    for path, _ in clips:
        arguments += ["-i", str(path)]

    video_count = len(clips)
    background_index = video_count
    opening_index = video_count + 1
    outro_index = video_count + 2
    arguments += ["-stream_loop", "-1", "-i", str(music)]
    arguments += ["-i", str(opening_music), "-i", str(outro_music)]
    voice_start_index = video_count + 3
    for voice in voices:
        arguments += ["-i", str(voice["path"])]

    filters = [
        f"[{index}:v:0]fps={FPS},settb=AVTB,format=yuv420p[v{index}]"
        for index in range(video_count)
    ]
    length = clips[0][1]
    latest = "v0"
    for index in range(1, video_count):
        next_name = f"cross{index}"
        offset = max(0.0, length - TRANSITION_SECONDS)
        filters.append(
            f"[{latest}][v{index}]xfade=transition=fade:"
            f"duration={TRANSITION_SECONDS:.3f}:offset={offset:.3f}[{next_name}]"
        )
        length += clips[index][1] - TRANSITION_SECONDS
        latest = next_name
    filters.append(f"[{latest}]fps={FPS},format=yuv420p,setsar=1[video]")

    filters.append(
        f"[{background_index}:a:0]aresample=48000,aformat=channel_layouts=stereo,"
        "volume=0.12,"
        f"afade=t=in:st=0:d=1.0,afade=t=out:st={max(0.0, length - 1.5):.3f}:d=1.5,"
        f"atrim=duration={length:.3f},asetpts=PTS-STARTPTS[bed]"
    )
    outro_delay = max(0, round((length - OUTRO_SECONDS) * 48000))
    filters.append(
        f"[{opening_index}:a:0]aresample=48000,aformat=channel_layouts=stereo,"
        "volume=0.72,afade=t=in:st=0:d=0.15,"
        f"afade=t=out:st={max(0.0, OPENING_SECONDS - 0.7):.3f}:d=0.7,"
        f"atrim=duration={OPENING_SECONDS:.3f},adelay=0S:all=1[opening_sting]"
    )
    filters.append(
        f"[{outro_index}:a:0]aresample=48000,aformat=channel_layouts=stereo,"
        "volume=0.78,"
        f"afade=t=in:st=0:d=0.15,afade=t=out:st={max(0.0, OUTRO_SECONDS - 0.8):.3f}:d=0.8,"
        f"atrim=duration={OUTRO_SECONDS:.3f},adelay={outro_delay}S:all=1[outro_sting]"
    )

    voice_labels: list[str] = []
    for index, voice in enumerate(voices):
        label = f"voice{index}"
        voice_labels.append(f"[{label}]")
        delay = max(0, round(float(voice["start"]) * 48000))
        filters.append(
            f"[{voice_start_index + index}:a:0]aresample=48000,"
            "aformat=channel_layouts=stereo,volume=1.0,"
            f"adelay={delay}S:all=1,apad=pad_dur={length:.3f},"
            f"atrim=duration={length:.3f},asetpts=PTS-STARTPTS[{label}]"
        )
    if not voice_labels:
        raise RuntimeError("The 16:9 video requires generated British-English narration.")
    filters.append(
        "".join(voice_labels)
        + f"amix=inputs={len(voice_labels)}:duration=longest:"
        "dropout_transition=0:normalize=0[voice_mix]"
    )
    filters.append(
        "[bed][voice_mix]sidechaincompress=threshold=0.035:ratio=6:"
        "attack=25:release=350[ducked_bed]"
    )
    filters.append(
        "[ducked_bed][opening_sting][outro_sting][voice_mix]"
        "amix=inputs=4:duration=first:dropout_transition=0:normalize=0,"
        "alimiter=limit=0.97:latency=1[audio]"
    )

    arguments += [
        "-filter_complex", ";".join(filters),
        "-map", "[video]", "-map", "[audio]",
        "-t", f"{length:.3f}", "-r", str(FPS),
        "-c:v", "libx264", "-preset", "medium", "-crf", "19",
        "-pix_fmt", "yuv420p", "-threads", "4",
        "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
        "-movflags", "+faststart", str(final_path),
    ]
    command(*arguments)
    return length


def render() -> None:
    root = root_path()
    reports = read_report_metadata(root)
    season = str(reports["xG"]["season"])
    gameweek = int(reports["xG"]["gameweek"])
    source = root / "source"
    frames = root / "video" / "frames"
    segments = root / "video" / "segments"
    narration_dir = root / "video" / "narration"
    for folder in (frames, segments, narration_dir):
        folder.mkdir(parents=True, exist_ok=True)

    for filename in ("template_a.png", "template_b.png", "template_c.png"):
        path = source / filename
        if not path.is_file() or path.stat().st_size < 10_000:
            raise RuntimeError(f"Missing FPL-SHORTS-1 16:9 template: {path}")
        with Image.open(path) as image:
            if image.size != (WIDTH, HEIGHT):
                raise RuntimeError(f"{filename} must be 1920x1080; received {image.size}")

    opening_frame = frames / "opening.png"
    outro_frame = frames / "outro.png"
    render_ident_frame(source / "template_a.png", opening_frame, "PREMIER LEAGUE INTELLIGENCE", gameweek, season)
    render_ident_frame(source / "template_b.png", outro_frame, "THANK YOU FOR WATCHING", gameweek, season)
    opening_video = segments / "opening.mp4"
    outro_video = segments / "outro.mp4"
    animate_still(opening_frame, opening_video, INTRO_SECONDS)
    animate_still(outro_frame, outro_video, OUTRO_SECONDS)

    clips: list[tuple[Path, float]] = [
        (opening_video, INTRO_SECONDS),
    ]
    narration: list[dict[str, Any]] = []
    subtitles: list[dict[str, Any]] = []
    display_names = {
        "xG": "EXPECTED GOALS  /  xG",
        "DEFCON": "DEFENSIVE CONTRIBUTIONS  /  DEFCON",
        "GAME_STATE": "GAME STATE  /  WIN-DRAW-LOSS",
    }
    video_position = INTRO_SECONDS - TRANSITION_SECONDS
    for section in REPORTS:
        template = source / TEMPLATE_BY_REPORT[section]
        for part in range(SECTIONS_PER_REPORT):
            image_path = frames / f"{section.lower()}-{part}.png"
            video_path = segments / f"{section.lower()}-{part}.mp4"
            caption_path = root / "output" / section / "1.txt"
            insight = render_card(
                root / "output" / section / "1.png",
                caption_path,
                template,
                image_path,
                section,
                display_names[section],
                gameweek,
                season,
                part,
            )
            animate_still(image_path, video_path, CLIP_SECONDS)
            clips.append((video_path, CLIP_SECONDS))

            spoken = narration_script(section, display_names[section], insight, gameweek)
            script_path = narration_dir / f"{section.lower()}-{part}.txt"
            voice_path = narration_dir / f"{section.lower()}-{part}.mp3"
            script_path.write_text(spoken + "\n", encoding="utf-8")
            voice_duration = synthesize_narration(spoken, voice_path)
            voice_start = video_position + 0.45
            if voice_duration > CLIP_SECONDS - 0.55:
                raise RuntimeError(
                    f"Narration exceeds its animated scene ({section} view {part + 1}): "
                    f"{voice_duration:.2f}s for {CLIP_SECONDS:.2f}s."
                )
            narration.append({
                "path": voice_path,
                "start": voice_start,
                "duration": voice_duration,
                "text": spoken,
                "script": script_path.name,
                "audio": voice_path.name,
            })
            subtitles.append({
                "start": voice_start,
                "end": voice_start + voice_duration,
                "text": spoken,
            })
            video_position += CLIP_SECONDS - TRANSITION_SECONDS

    clips.append((outro_video, OUTRO_SECONDS))
    planned_duration = (
        INTRO_SECONDS
        + len(REPORTS) * SECTIONS_PER_REPORT * CLIP_SECONDS
        + OUTRO_SECONDS
        - (len(REPORTS) * SECTIONS_PER_REPORT + 1) * TRANSITION_SECONDS
    )
    destination = root / "FPL_VORTEX_XG_DEFCON_GAME_STATE_16x9.mp4"
    measured_length = assemble_video(
        clips,
        source / "Background_music.mp3",
        source / "opening.mp3",
        source / "outro.mp3",
        narration,
        destination,
    )
    if not destination.is_file() or destination.stat().st_size < 100_000:
        raise RuntimeError("16:9 video export failed or generated an incomplete MP4")
    measured = probe_video(destination)
    stream = next((item for item in measured.get("streams", []) if item.get("codec_type") == "video"), {})
    audio_stream = next((item for item in measured.get("streams", []) if item.get("codec_type") == "audio"), {})
    measured_duration = float((measured.get("format") or {}).get("duration", 0))
    rate = str(stream.get("avg_frame_rate") or stream.get("r_frame_rate") or "")
    if (stream.get("width"), stream.get("height")) != (WIDTH, HEIGHT):
        raise RuntimeError(f"Invalid 16:9 video dimensions: {stream}")
    if rate not in ("30/1", "30000/1001"):
        raise RuntimeError(f"Video must render at 30fps; received {rate}")
    if not audio_stream:
        raise RuntimeError("Final 16:9 video is missing its audio stream")
    if measured_duration < 20 or not math.isfinite(measured_duration):
        raise RuntimeError(f"Invalid video duration: {measured_duration}s")

    captions_path = root / "video" / "captions.vtt"
    write_captions(captions_path, subtitles)
    manifest = {
        "format": "youtube_video",
        "orientation": "16:9",
        "width": WIDTH,
        "height": HEIGHT,
        "fps": FPS,
        "duration_seconds": measured_duration,
        "estimated_duration_seconds": planned_duration,
        "rendered_duration_seconds": measured_length,
        "voiceover": True,
        "voice": VOICE,
        "voice_style": "British English, confident and energetic, measured delivery",
        "narration_scripts": [
            item["script"] for item in narration
        ],
        "captions": str(captions_path.relative_to(root)),
        "music_source": "Creative Claw: FPL VORTEX 60-second instrumental underscore",
        "opening_source": "Creative Claw: FPL VORTEX opening ident MP3",
        "outro_source": "Creative Claw: FPL VORTEX outro ident MP3",
        "artwork_source": "mukundacity-glitch/FPL-SHORTS-1",
        "sections": list(REPORTS),
        "gameweek": gameweek,
        "season": season,
    }
    (root / "video_manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    print(
        f"[XG-DEFCON] 16:9 video ready: {measured_duration:.1f}s, "
        f"{WIDTH}x{HEIGHT}@{FPS}fps, British-English narration, VTT captions."
    )


if __name__ == "__main__":
    render()
