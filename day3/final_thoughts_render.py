"""Render native 4K cards and measure speech before committing to an episode length."""
import asyncio
import json
import math
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image, ImageDraw, ImageFont

from day3.final_thoughts import MAX_SECONDS
from day3.prepare_assets import SOURCE, approved_font
from day3.short_video import FPS, _duration, _speak, _wrap

SIZE = (3840, 2160)
MIN_CHAPTER_SECONDS = 12


def fit_narration(chapters, synthesize, measure):
    """Measure the original read, then the concise read if needed. Keep every card."""
    for concise in (False, True):
        result = []
        for index, chapter in enumerate(chapters):
            narration = chapter.concise if concise else chapter.narration
            audio = synthesize(index, narration)
            spoken = measure(audio)
            if not math.isfinite(spoken) or spoken <= 0:
                raise ValueError("Final Thoughts narration has an invalid duration")
            duration = math.ceil(max(MIN_CHAPTER_SECONDS, len(chapter.rows) * 1.2, spoken + .35) * FPS) / FPS
            result.append((narration, audio, duration))
        if sum(row[2] for row in result) <= MAX_SECONDS - 1:
            return result
    raise ValueError("Final Thoughts cannot fit all seven chapters within 12 minutes")


def draw_card(path, gameweek, chapter, caption):
    image = Image.new("RGB", SIZE, "#091522")
    draw = ImageDraw.Draw(image)
    face = approved_font("BarlowCondensed-Bold.ttf")
    label, heading, caption_font = [ImageFont.truetype(face, size) for size in (72, 136, 62)]
    draw.rounded_rectangle((160, 110, 3680, 2030), radius=70, fill="#112739", outline="#225369", width=6)
    draw.text((260, 175), f"FPL VORTEX   /   GW{gameweek} FINAL THOUGHTS", font=label, fill="#9deaf4")
    draw.text((260, 300), chapter.title, font=heading, fill="#83f1ce")
    two_columns = len(chapter.rows) > 12
    for size in (57, 52, 47, 42):
        body = ImageFont.truetype(face, size)
        rows = [_wrap(draw, row, body, 1580 if two_columns else 3200) for row in chapter.rows]

        def height(column):
            return sum(size * (row.count("\n") + 1) + 14 for row in column)

        if two_columns:
            cut = min(range(1, len(rows)), key=lambda i: abs(height(rows[:i]) - height(rows[i:])))
            columns = (rows[:cut], rows[cut:])
        else:
            columns = (rows,)
        if max(map(height, columns)) <= 1250:
            break
    else:
        raise ValueError(f"Final Thoughts card exceeds safe area: {chapter.title}")
    for index, column in enumerate(columns):
        x, y = 260 + index * 1690, 525
        for row in column:
            draw.multiline_text((x, y), row, font=body, fill="#ffffff", spacing=4)
            y += height([row])
    text = _wrap(draw, caption, caption_font, 3200)
    if text.count("\n") > 2:
        raise ValueError("Final Thoughts captions exceed safe area")
    draw.multiline_text((260, 1815), text, font=caption_font, fill="#9deaf4", spacing=8)
    image.save(path)


def _segment(card, audio, duration, output):
    subprocess.run([
        "ffmpeg", "-nostdin", "-v", "error", "-loop", "1", "-framerate", str(FPS), "-i", str(card),
        "-i", str(audio), "-stream_loop", "-1", "-i", str(SOURCE / "Background_music.mp3"),
        "-filter_complex", "[1:a]apad[voice];[2:a]volume=0.12[music];[voice][music]amix=normalize=0[audio]",
        "-map", "0:v", "-map", "[audio]", "-t", str(duration),
        "-vf", "scale=out_color_matrix=bt709,format=yuv420p,fade=t=in:d=0.15",
        "-c:v", "libx264", "-threads", "4", "-preset", "slow", "-crf", "17",
        "-colorspace", "bt709", "-color_trc", "bt709", "-color_primaries", "bt709",
        "-c:a", "aac", "-b:a", "320k", "-aac_ms", "0", "-aac_is", "0", "-aac_pns", "0",
        "-ar", "48000", "-ac", "2", str(output),
    ], check=True, timeout=1200)


def render_episode(root: Path, gameweek: int, chapters):
    from day3.publish_private import validate_master

    data, slides, video = (root / name for name in ("DATA", "SLIDE", "MP4"))
    for directory in (data, slides, video):
        directory.mkdir(parents=True, exist_ok=True)
    exports, timeline = [], []
    with TemporaryDirectory(prefix=".final-thoughts-", dir=video) as temporary:
        work = Path(temporary)

        def synthesize(index, narration):
            path = work / f"chapter-{index}.mp3"
            asyncio.run(_speak(path, narration))
            return path

        narration = fit_narration(chapters, synthesize, _duration)
        files = []
        for index, (chapter, (caption, audio, duration)) in enumerate(zip(chapters, narration)):
            print(f"[day3] Rendering chapter {index + 1}/{len(chapters)}: {chapter.title}", flush=True)
            card = slides / f"final_thoughts_{index:02d}.png"
            draw_card(card, gameweek, chapter, caption)
            segment = work / f"chapter-{index}.mp4"
            _segment(card, audio, duration, segment)
            files.extend([f"file {segment.name}", f"duration {duration:.9f}"])
            export = data / f"final_thoughts_{index:02d}.txt"
            export.write_text(caption, encoding="utf-8")
            exports.append(export)
            timeline.append({"kind": "chapter", "label": chapter.title, "duration": duration})
        concat = work / "chapters.ffconcat"
        concat.write_text("\n".join(files) + "\n", encoding="utf-8")
        assembled = work / "assembled.mp4"
        subprocess.run([
            "ffmpeg", "-nostdin", "-v", "error", "-f", "concat", "-i", str(concat),
            "-c", "copy", "-bsf:v", "h264_metadata=colour_primaries=1:transfer_characteristics=1:matrix_coefficients=1",
            "-movflags", "+faststart", str(assembled),
        ], check=True, timeout=120)
        validate_master(assembled, max_duration=MAX_SECONDS)
        assembled.replace(video / f"Day3_GW{gameweek}_FINAL_THOUGHTS_COMBINED.mp4")
    qa = data / "final_thoughts_timeline.json"
    qa.write_text(json.dumps({"timeline": timeline}), encoding="utf-8")
    return exports, qa
