"""Media and FPL helpers for the WC-FH standalone renderer and its tests."""

from __future__ import annotations

import asyncio
import json
import math
import re
import subprocess
import textwrap
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from PIL import Image, ImageFont

WIDTH, HEIGHT = 3840, 2160
VOICE_NAME = "en-GB-RyanNeural"
VOICE_RATE = "+4%"
VOICE_PITCH = "-2Hz"
FPL_API = "https://fantasy.premierleague.com/api"

# Only these verified landscape 16:9 master templates are used. Portrait artwork is excluded.
TEMPLATE_URLS = {
    "A": "https://raw.githubusercontent.com/mukundacity-glitch/FPL-SHORTS-1/main/file_00000000086c81f9a74e655be7455c0c.png",
    "B": "https://raw.githubusercontent.com/mukundacity-glitch/FPL-SHORTS-1/main/file_000000000bac81f99f529f38efcd282a.png",
}

# FPL VORTEX music assets created in Creative Claw for this workflow.
AUDIO_URLS = {
    "opening.mp3": "https://cdn.creativeclaw.co/u/49ca4ab6/audio/9d005a6a-d0d9-43a2-8d29-1de37de99e81.mp3",
    "outro.mp3": "https://cdn.creativeclaw.co/u/49ca4ab6/audio/fe539d51-2024-41e6-bdc2-221e92234201.mp3",
    "Background_music.mp3": "https://cdn.creativeclaw.co/u/49ca4ab6/audio/56f496d2-86f2-4c8f-8e2f-4dba9c591c49.mp3",
}

def _get_json(path: str) -> Any:
    request = urllib.request.Request(
        f"{FPL_API}/{path.lstrip('/')}",
        headers={"User-Agent": "FPL-VORTEX-WC-FH/1.0"},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.load(response)


def fetch_live_fpl_data() -> dict[str, Any]:
    bootstrap = _get_json("bootstrap-static/")
    fixtures = _get_json("fixtures/")
    events = bootstrap.get("events") or []
    now = datetime.now(timezone.utc)
    upcoming = []
    for event in events:
        deadline = event.get("deadline_time")
        try:
            deadline_at = datetime.fromisoformat(str(deadline).replace("Z", "+00:00"))
        except (TypeError, ValueError):
            deadline_at = None
        if event.get("is_next") or (not event.get("finished") and deadline_at and deadline_at >= now):
            upcoming.append(event)
    if not upcoming:
        raise RuntimeError("The official FPL API did not identify an upcoming Gameweek.")
    selected = next((event for event in upcoming if event.get("is_next")), upcoming[0])
    return {
        "next_gameweek": int(selected["id"]),
        "deadline": selected.get("deadline_time"),
        "events": events,
        "teams": bootstrap.get("teams") or [],
        "elements": bootstrap.get("elements") or [],
        "element_types": bootstrap.get("element_types") or [],
        "fixtures": fixtures or [],
        "source": "Official Fantasy Premier League public API",
        "captured_at": datetime.now(timezone.utc).isoformat(),
    }


def _spoken_line(value: Any) -> str:
    text = str(value)
    text = re.sub(r"£(\d+(?:\.\d+)?)m\b", r"\1 million pounds", text)
    text = re.sub(r"\b(\d+(?:\.\d+)?) EP\b", r"\1 expected points", text)
    for old, new in (("·", ", "), ("—", ": "), ("(H)", " at home"),
                     ("(A)", " away"), (" v ", " versus "), ("%", " per cent")):
        text = text.replace(old, new)
    terms = {"FDR": "fixture difficulty rating", "EP": "expected points",
             "GK": "goalkeeper", "DEF": "defender", "MID": "midfielder", "FWD": "forward"}
    text = re.sub(r"\b(FDR|EP|GK|DEF|MID|FWD)\b", lambda match: terms[match.group(0)], text)
    text = text.replace("£", " pounds ").replace("&", " and ")
    return re.sub(r"\s+", " ", text).strip()


def _configure_edge_transport():
    try:
        import edge_tts
        from edge_tts import communicate as edge_communicate
        from edge_tts import constants as edge_constants
    except ImportError as error:
        raise RuntimeError("Edge TTS is required to generate the British WC-FH voiceover.") from error

    if edge_tts.__version__ != "7.2.8":
        raise RuntimeError(
            "WC-FH Edge transport requires the tested edge-tts 7.2.8 endpoint contract."
        )

    # The default Bing websocket endpoint returns HTTP 403 in GitHub-hosted runners.
    # Day 2 already uses this Microsoft Edge speech service endpoint successfully.
    endpoint = (
        "wss://api.msedgeservices.com/tts/cognitiveservices/websocket/v1"
        f"?Ocp-Apim-Subscription-Key={edge_constants.TRUSTED_CLIENT_TOKEN}"
    )
    edge_constants.WSS_URL = endpoint
    edge_communicate.WSS_URL = endpoint
    edge_constants.WSS_HEADERS["Sec-WebSocket-Protocol"] = "synthesize"
    edge_communicate.WSS_HEADERS["Sec-WebSocket-Protocol"] = "synthesize"
    return edge_tts


def _synthesise_narration(text: str, destination: Path) -> Path:
    if not text.strip():
        raise ValueError("WC-FH narration text cannot be empty.")
    destination.parent.mkdir(parents=True, exist_ok=True)

    async def generate() -> None:
        edge_tts = _configure_edge_transport()
        communication = edge_tts.Communicate(
            text,
            voice=VOICE_NAME,
            rate=VOICE_RATE,
            pitch=VOICE_PITCH,
            boundary="WordBoundary",
            connect_timeout=10,
            receive_timeout=60,
        )
        words = []
        with destination.open("wb") as audio:
            async for chunk in communication.stream():
                if chunk["type"] == "audio":
                    audio.write(chunk["data"])
                elif chunk["type"] == "WordBoundary":
                    words.append({key: chunk[key] for key in ("text", "offset", "duration")})
        destination.with_suffix(".timing.json").write_text(json.dumps(words), encoding="utf-8")

    try:
        asyncio.run(generate())
    except Exception as error:
        destination.unlink(missing_ok=True)
        destination.with_suffix(".timing.json").unlink(missing_ok=True)
        raise RuntimeError(f"WC-FH British voiceover generation failed: {error}") from error
    if not destination.is_file() or destination.stat().st_size < 1_000:
        raise RuntimeError(f"WC-FH voiceover is missing or incomplete: {destination.name}")
    return destination


def _caption_chunks(text: str, *, max_words: int = 7) -> list[str]:
    chunks, words = [], []
    for word in str(text).split():
        words.append(word)
        if len(words) >= max_words or word.endswith((".", "?", "!", "…")):
            chunks.append(" ".join(words))
            words = []
    if words:
        chunks.append(" ".join(words))
    return chunks


def _measured_cues(text: str, duration: float, words: list[dict]) -> list[tuple[float, float, str]]:
    """Use measured speech offsets only when every scripted token matches."""
    script = text.split()
    normalize = lambda value: re.sub(r"[\W_]+", "", str(value).casefold())
    if len(script) != len(words) or any(
        normalize(token) != normalize(word.get("text")) for token, word in zip(script, words)
    ):
        return []
    try:
        spans = [(float(word["offset"]) / 10_000_000,
                  (float(word["offset"]) + float(word["duration"])) / 10_000_000)
                 for word in words]
    except (KeyError, TypeError, ValueError, OverflowError):
        return []
    if any(not (math.isfinite(begin) and math.isfinite(end) and 0 <= begin < end <= duration + 0.15)
           for begin, end in spans):
        return []
    if any(a[0] > b[0] for a, b in zip(spans, spans[1:])):
        return []
    cues, index = [], 0
    for chunk in _caption_chunks(text):
        count = len(chunk.split())
        end = min(duration, spans[index + count - 1][1])
        if index + count < len(spans):
            end = min(end + 0.12, spans[index + count][0])
        begin = spans[index][0]
        if end <= begin:
            return []
        cues.append((begin, end, chunk))
        index += count
    return cues


def _srt_time(seconds: float) -> str:
    milliseconds = max(0, int(round(seconds * 1000)))
    hours, remainder = divmod(milliseconds, 3_600_000)
    minutes, remainder = divmod(remainder, 60_000)
    whole_seconds, milliseconds = divmod(remainder, 1000)
    return f"{hours:02d}:{minutes:02d}:{whole_seconds:02d},{milliseconds:03d}"


def _write_captions(
    narration: list[str],
    speech_durations: list[float],
    slide_durations: list[float],
    *,
    start_offset: float,
    destination: Path,
    word_timings: list[list[dict]] | None = None,
) -> list[str]:
    if not (len(narration) == len(speech_durations) == len(slide_durations)):
        raise RuntimeError("WC-FH caption timing does not match the voiceover segments.")
    entries: list[str] = []
    modes = []
    cue_number = 1
    slide_start = start_offset
    for index, (text, speech_duration, slide_duration) in enumerate(zip(narration, speech_durations, slide_durations)):
        words = word_timings[index] if word_timings and index < len(word_timings) else []
        cues = _measured_cues(text, speech_duration, words)
        modes.append("measured" if cues else "estimated")
        if not cues:
            chunks = _caption_chunks(text)
            total_words = max(1, len(text.split()))
            elapsed = 0.0
            for chunk in chunks:
                chunk_duration = speech_duration * len(chunk.split()) / total_words
                cues.append((elapsed, min(speech_duration, elapsed + chunk_duration), chunk))
                elapsed += chunk_duration
        for begin, end, chunk in cues:
            wrapped = "\n".join(textwrap.wrap(chunk, width=40)) or chunk
            entries.append(f"{cue_number}\n{_srt_time(slide_start + begin)} --> "
                           f"{_srt_time(slide_start + end)}\n{wrapped}\n")
            cue_number += 1
        slide_start += slide_duration
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text("\n".join(entries), encoding="utf-8")
    return modes


def _font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    paths = (
        ["/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
         "/usr/share/fonts/truetype/liberation2/LiberationSans-Bold.ttf"]
        if bold else
        ["/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
         "/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf"]
    )
    for path in paths:
        if Path(path).is_file():
            return ImageFont.truetype(path, size=size)
    return ImageFont.load_default()


def _run_ffmpeg(arguments: list[str], timeout: int = 900) -> None:
    subprocess.run(
        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", *arguments],
        check=True,
        timeout=timeout,
        capture_output=True,
        text=True,
    )


def _probe_duration(path: Path) -> float:
    result = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "json", str(path)],
        check=True, capture_output=True, text=True, timeout=60,
    )
    return float(json.loads(result.stdout)["format"]["duration"])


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


def _probe_video(video_path: Path) -> dict[str, Any]:
    completed = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-select_streams",
            "v:0",
            "-show_entries",
            "stream=width,height,codec_name,avg_frame_rate",
            "-show_entries",
            "format=duration",
            "-of",
            "json",
            str(video_path),
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    payload = json.loads(completed.stdout)
    stream = (payload.get("streams") or [{}])[0]
    return {
        "width": int(stream.get("width") or 0),
        "height": int(stream.get("height") or 0),
        "codec": str(stream.get("codec_name") or ""),
        "duration": float((payload.get("format") or {}).get("duration") or 0.0),
        "frame_rate": str(stream.get("avg_frame_rate") or ""),
    }
