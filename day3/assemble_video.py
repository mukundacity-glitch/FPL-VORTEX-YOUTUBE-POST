from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import math
import re
import subprocess
import tempfile
import textwrap
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont

WIDTH = 1920
HEIGHT = 1080
FPS = 30
VOICE_NAME = "en-GB-RyanNeural"
VOICE_RATE = "+4%"
VOICE_PITCH = "-2Hz"
FPL_API = "https://fantasy.premierleague.com/api"
POSITIONS = {1: "GK", 2: "DEF", 3: "MID", 4: "FWD"}


def _get_json(path: str) -> Any:
    request = urllib.request.Request(
        f"{FPL_API}/{path.lstrip('/')}",
        headers={"User-Agent": "FPL-VORTEX-Day3/1.0"},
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


def _number(value: Any, default: float = 0.0) -> float:
    try:
        result = float(value)
    except (TypeError, ValueError, OverflowError):
        return default
    return result if math.isfinite(result) else default


def source_data_sha256(data: dict[str, Any]) -> str:
    """Hash the exact official FPL snapshot used by the standalone render."""
    source = {
        "next_gameweek": int(data["next_gameweek"]),
        "deadline": data.get("deadline"),
        "events": data.get("events") or [],
        "teams": data.get("teams") or [],
        "element_types": data.get("element_types") or [],
        "elements": data.get("elements") or [],
        "fixtures": data.get("fixtures") or [],
    }
    encoded = json.dumps(
        source, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False,
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _team_lookup(data: dict[str, Any]) -> dict[int, str]:
    return {int(team["id"]): str(team.get("short_name") or team.get("name") or "Club")
            for team in data.get("teams", []) if team.get("id") is not None}


def _players(data: dict[str, Any]) -> list[dict[str, Any]]:
    teams = _team_lookup(data)
    positions = {int(row["id"]): row.get("singular_name_short", POSITIONS.get(int(row["id"]), "PLAYER"))
                 for row in data.get("element_types", []) if row.get("id") is not None}
    rows = []
    for row in data.get("elements", []):
        status = str(row.get("status") or "a").lower()
        chance = row.get("chance_of_playing_next_round")
        chance_value = None if chance is None else _number(chance, -1)
        # Retain the complete roster for the availability screen.
        player = {
            "id": int(row.get("id") or 0),
            "name": str(row.get("web_name") or row.get("second_name") or "Player"),
            "team": teams.get(int(row.get("team") or 0), "Club"),
            "position": positions.get(int(row.get("element_type") or 0), "PLAYER"),
            "price": _number(row.get("now_cost")) / 10,
            "ep": _number(row.get("ep_next"), -1),
            "form": _number(row.get("form")),
            "ownership": _number(row.get("selected_by_percent")),
            "status": status,
            "chance": chance_value,
            "news": str(row.get("news") or "").strip(),
        }
        rows.append(player)
    return rows


def _fixture_board(data: dict[str, Any]) -> list[str]:
    gw = int(data["next_gameweek"])
    teams = _team_lookup(data)
    bucket: dict[int, list[tuple[float, str]]] = {}
    for fixture in data.get("fixtures", []):
        if fixture.get("event") != gw or fixture.get("finished"):
            continue
        home_id, away_id = int(fixture["team_h"]), int(fixture["team_a"])
        home = teams.get(home_id, f"Team {home_id}")
        away = teams.get(away_id, f"Team {away_id}")
        home_fdr = _number(fixture.get("team_h_difficulty"), 3)
        away_fdr = _number(fixture.get("team_a_difficulty"), 3)
        bucket.setdefault(home_id, []).append((home_fdr, f"{home} v {away} (H)"))
        bucket.setdefault(away_id, []).append((away_fdr, f"{away} at {home} (A)"))
    ranked = []
    for team_id, matches in bucket.items():
        average = sum(row[0] for row in matches) / max(1, len(matches))
        ranked.append((average, teams.get(team_id, "Club"), matches))
    ranked.sort(key=lambda item: (item[0], item[1]))
    return [
        f"{name}: {', '.join(match[1] for match in matches)} · FDR {average:.1f}"
        for average, name, matches in ranked[:5]
    ]


def build_slide_copy(data: dict[str, Any], plan: str, transfer_mode: str) -> list[dict[str, Any]]:
    gw = int(data["next_gameweek"])
    players = _players(data)
    eligible = [
        player for player in players
        if player["status"] not in {"u", "s"}
        and not (player["chance"] is not None and player["chance"] <= 0)
    ]
    projected = sorted(
        (p for p in eligible if p["ep"] >= 0),
        key=lambda p: (-p["ep"], -p["form"], p["name"]),
    )
    form_watch = sorted(eligible, key=lambda p: (-p["form"], -p["ownership"], p["name"]))
    leaders = projected[:5] if projected else form_watch[:5]
    projection_label = "Official FPL next-round estimate" if projected else "Recent-form watch (EP unavailable)"
    player_lines = [
        f"{rank}. {p['name']} · {p['team']} · {p['position']} · £{p['price']:.1f}m · "
        f"{'EP ' + format(p['ep'], '.1f') if p['ep'] >= 0 else 'Form ' + format(p['form'], '.1f')} · "
        f"{p['ownership']:.1f}% owned"
        for rank, p in enumerate(leaders, 1)
    ] or ["No player projection was available in the official snapshot."]

    availability = [
        p for p in players
        if p["status"] != "a" or (p["chance"] is not None and 0 <= p["chance"] < 100)
    ]
    availability.sort(key=lambda p: (
        100 if p["chance"] is None else p["chance"], p["name"]
    ))
    availability_lines = []
    for player in availability[:5]:
        status_text = "status " + player["status"].upper()
        if player["chance"] is not None and player["chance"] >= 0:
            status_text += f" · {player['chance']:.0f}% chance"
        if player["news"]:
            status_text += " · " + player["news"]
        availability_lines.append(f"{player['name']} ({player['team']}) — {status_text}")
    if not availability_lines:
        availability_lines = ["No reduced-availability flag was present in the public snapshot."]

    differentials = sorted(
        (p for p in eligible if p["ownership"] < 10 and p["ep"] > 0),
        key=lambda p: (-p["ep"], p["ownership"], p["name"]),
    )[:5]
    differential_lines = [
        f"{p['name']} · {p['team']} · EP {p['ep']:.1f} · {p['ownership']:.1f}% owned"
        for p in differentials
    ] or ["No clear low-ownership, positive-EP differential met the screen."]

    ownership = sorted(players, key=lambda p: (-p["ownership"], -p["ep"], p["name"]))[:5]
    ownership_lines = [
        f"{p['name']} · {p['team']} · {p['ownership']:.1f}% owned · "
        f"{'EP ' + format(p['ep'], '.1f') if p['ep'] >= 0 else 'Form ' + format(p['form'], '.1f')}"
        for p in ownership
    ] or ["Ownership data was not available."]

    fixture_lines = _fixture_board(data)
    if not fixture_lines:
        fixture_lines = ["The official fixture endpoint returned no upcoming fixtures for this Gameweek."]

    first = leaders[0] if leaders else None
    second = leaders[1] if len(leaders) > 1 else None
    if projected:
        captain_kicker = "START WITH PROJECTION, THEN CHECK THE CONTEXT"
        captain_lines = [
            f"First projection to review: {first['name']} ({first['team']}) · "
            f"{first['ep']:.1f} EP · {first['ownership']:.1f}% owned."
            if first else "No eligible projection leader is available.",
            f"Second projection comparison: {second['name']} ({second['team']}) · "
            f"{second['ep']:.1f} EP · {second['ownership']:.1f}% owned."
            if second else "Compare minutes, role and fixture before choosing a captain.",
            "Official FPL expected points are estimates, not guaranteed returns.",
        ]
    else:
        captain_kicker = "RECENT FORM ONLY · NEXT-ROUND PROJECTIONS UNAVAILABLE"
        captain_lines = [
            f"Strongest recent-form comparison: {first['name']} ({first['team']}) · "
            f"Form {first['form']:.1f} · {first['ownership']:.1f}% owned."
            if first else "No eligible recent-form comparison is available.",
            f"Next recent-form comparison: {second['name']} ({second['team']}) · "
            f"Form {second['form']:.1f} · {second['ownership']:.1f}% owned."
            if second else "Compare minutes, role and fixture before choosing a captain.",
            "Recent form is historical context, not a next-round points projection.",
        ]

    plan_label = "Transfer plan" if plan == "TRANSFER" else "Roll plan" if plan == "ROLL" else "No transfer plan"
    if plan == "TRANSFER":
        plan_label += f" · {transfer_mode.lower()} mode"
    slides = [
        {"title": f"GAMEWEEK {gw}", "kicker": "DAY 3 · THE FINAL DECISION BRIEFING",
         "lines": ["FPL VORTEX", "Live public data · player projections · availability · fixtures"]},
        {"title": "THE GAMEWEEK PICTURE", "kicker": "OFFICIAL FPL SNAPSHOT",
         "lines": [f"Upcoming Gameweek: {gw}", f"Fixtures on the schedule: {sum(1 for f in data.get('fixtures', []) if f.get('event') == gw and not f.get('finished'))}",
                   f"Snapshot captured: {str(data.get('captured_at') or 'not recorded')[:19]} UTC",
                   "Use the deadline and latest team news before locking your squad."]},
        {"title": "PROJECTED POINTS WATCH", "kicker": projection_label, "lines": player_lines},
        {"title": "AVAILABILITY WATCH", "kicker": "OFFICIAL STATUS AND CHANCE-OF-PLAYING FLAGS",
         "lines": availability_lines + ["A flag is not a confirmed team-sheet decision; recheck press conferences."]},
        {"title": "FIXTURE CHECK", "kicker": "LOWER OFFICIAL FDR FIRST", "lines": fixture_lines},
        {"title": "DIFFERENTIAL RADAR", "kicker": "LOW OWNERSHIP + POSITIVE OFFICIAL EP", "lines": differential_lines},
        {"title": "OWNERSHIP WATCH", "kicker": "MOST-OWNED PLAYERS IN THE CURRENT SNAPSHOT", "lines": ownership_lines},
        {"title": "CAPTAINCY CROSS-CHECK", "kicker": captain_kicker,
         "lines": captain_lines},
        {"title": "THE TRANSFER DECISION DESK", "kicker": plan_label.upper(),
         "lines": ["Confirm expected minutes and current availability.",
                   "Compare the fixture and the player's role.",
                   "Check price, ownership and the next deadline.",
                   "Make a move only when the evidence improves your squad.",
                   "Do not treat one projection as a guaranteed return."]},
        {"title": "MAKE THE NEXT MOVE COUNT", "kicker": f"FPL VORTEX · GAMEWEEK {gw}",
         "lines": ["Research the data. Check the team news. Trust the process.", "Thanks for watching."]},
    ]
    return slides


def briefing_data_sha256(data: dict[str, Any], plan: str, transfer_mode: str) -> str:
    """Digest the actual published slide facts, not unrelated live API counters."""
    stable = {**data, "captured_at": "snapshot"}
    slides = build_slide_copy(stable, plan, transfer_mode)
    payload = {"deadline": data.get("deadline"), "slides": slides}
    return hashlib.sha256(json.dumps(
        payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")).hexdigest()


def _spoken_line(value: Any) -> str:
    text = str(value)
    text = re.sub(r"£(\d+(?:\.\d+)?)m\b", r"\1 million pounds", text)
    text = re.sub(r"\b(\d+(?:\.\d+)?) EP\b", r"\1 expected points", text)
    substitutions = (
        ("·", ", "),
        ("—", ": "),
        ("(H)", " at home"),
        ("(A)", " away"),
        (" v ", " versus "),
        ("FDR", "fixture difficulty rating"),
        ("EP ", "expected points "),
        ("£", " pounds "),
        ("%", " per cent"),
        ("GK", "goalkeeper"),
        ("DEF", "defender"),
        ("MID", "midfielder"),
        ("FWD", "forward"),
    )
    for old, new in substitutions:
        text = text.replace(old, new)
    return re.sub(r"\s+", " ", text).strip()


def build_narration_segments(slides: list[dict[str, Any]], gameweek: int) -> list[str]:
    if len(slides) != 10:
        raise RuntimeError(f"Day 3 narration expects ten slides, received {len(slides)}")
    lines = [[_spoken_line(line) for line in slide.get("lines", [])] for slide in slides]
    return [
        f"Gameweek {gameweek}: is your next transfer worth it, or is keeping your options open the smarter play? "
        "Here is the FPL VORTEX decision briefing, built on the official Fantasy Premier League data.",
        f"Let's start with the Gameweek {gameweek} picture. "
        + " ".join(line for line in lines[1] if not line.startswith("Snapshot captured:")) ,
        "Start with the strongest players on the board, then weigh up the risk. "
        + " ".join(lines[2])
        + " Treat expected points as estimates, not guaranteed returns.",
        "Availability comes before any transfer. "
        + " ".join(lines[3])
        + " These are public-data flags, so recheck the latest team news before the deadline.",
        "Next, the fixture check. "
        + " ".join(lines[4])
        + " Fixture difficulty is a guide, not a prediction of the score.",
        "Here is the differential radar. "
        + " ".join(lines[5])
        + " Lower ownership can offer a route to rank gains, but only when the minutes and role make sense.",
        "The ownership watch shows where managers are concentrated. "
        + " " .join(lines[6])
        + " High ownership can protect rank, while a lower-owned pick carries more risk.",
        "For captaincy, start with the strongest available comparison. "
        + " ".join(lines[7])
        + " Then check minutes, role, fixture and the latest availability news.",
        "At the Transfer Decision Desk, confirm expected minutes and current availability, "
        "compare the fixture and the player's role, check price and ownership, "
        "and only move when the evidence improves your squad.",
        f"That is your Gameweek {gameweek} FPL VORTEX briefing. "
        "Research the data, check the team news and trust the process. Thanks for watching.",
    ]


def _configure_edge_transport():
    try:
        import edge_tts
        from edge_tts import communicate as edge_communicate
        from edge_tts import constants as edge_constants
    except ImportError as error:
        raise RuntimeError("Edge TTS is required to generate the British Day 3 voiceover.") from error

    if edge_tts.__version__ != "7.2.8":
        raise RuntimeError(
            "Day 3 Edge transport requires the tested edge-tts 7.2.8 endpoint contract."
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
        raise ValueError("Day 3 narration text cannot be empty.")
    destination.parent.mkdir(parents=True, exist_ok=True)

    async def generate() -> None:
        edge_tts = _configure_edge_transport()
        communication = edge_tts.Communicate(
            text,
            voice=VOICE_NAME,
            rate=VOICE_RATE,
            pitch=VOICE_PITCH,
            connect_timeout=10,
            receive_timeout=60,
        )
        await communication.save(str(destination))

    try:
        asyncio.run(generate())
    except Exception as error:
        destination.unlink(missing_ok=True)
        raise RuntimeError(f"Day 3 British voiceover generation failed: {error}") from error
    if not destination.is_file() or destination.stat().st_size < 1_000:
        raise RuntimeError(f"Day 3 voiceover is missing or incomplete: {destination.name}")
    return destination


def _caption_chunks(text: str, *, max_words: int = 8) -> list[str]:
    words = str(text).split()
    return [" ".join(words[index:index + max_words]) for index in range(0, len(words), max_words)]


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
) -> None:
    if not (len(narration) == len(speech_durations) == len(slide_durations)):
        raise RuntimeError("Day 3 caption timing does not match the voiceover segments.")
    entries: list[str] = []
    cue_number = 1
    slide_start = start_offset
    for text, speech_duration, slide_duration in zip(narration, speech_durations, slide_durations):
        chunks = _caption_chunks(text)
        total_words = max(1, len(text.split()))
        elapsed = 0.0
        for chunk in chunks:
            chunk_words = len(chunk.split())
            chunk_duration = speech_duration * chunk_words / total_words
            cue_start = slide_start + elapsed
            cue_end = min(slide_start + speech_duration, cue_start + chunk_duration)
            wrapped = "\n".join(textwrap.wrap(chunk, width=40)) or chunk
            entries.append(
                f"{cue_number}\n{_srt_time(cue_start)} --> {_srt_time(cue_end)}\n{wrapped}\n"
            )
            cue_number += 1
            elapsed += chunk_duration
        slide_start += slide_duration
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text("\n".join(entries), encoding="utf-8")


def _escape_filter_path(path: Path) -> str:
    return str(path.resolve()).replace("\\", "\\\\").replace(":", "\\:").replace("'", "\\'")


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


def _wrap_pixels(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.ImageFont,
                 max_width: int) -> list[str]:
    words = str(text).split()
    lines: list[str] = []
    current = ""
    for word in words:
        candidate = f"{current} {word}".strip()
        if current and draw.textbbox((0, 0), candidate, font=font)[2] > max_width:
            lines.append(current)
            current = word
        else:
            current = candidate
    if current:
        lines.append(current)
    return lines or [""]


def render_graphic(background_path: Path, destination: Path, slide: dict[str, Any],
                   *, gameweek: int) -> None:
    with Image.open(background_path) as source:
        background = source.convert("RGB").resize((WIDTH, HEIGHT), Image.Resampling.LANCZOS)
    canvas = background.convert("RGBA")
    overlay = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    # The source master artwork and logos remain untouched. All copy lives in a
    # centred lower-third panel, clear of the approved top-corner brand marks.
    panel = (105, 255, 1815, 955)
    draw.rounded_rectangle(panel, radius=34, fill=(4, 13, 27, 226),
                           outline=(34, 213, 190, 230), width=3)
    draw.rounded_rectangle((105, 255, 124, 955), radius=8, fill=(34, 213, 190, 245))
    title_font = _font(62, bold=True)
    kicker_font = _font(24, bold=True)
    body_font = _font(31, bold=False)
    footer_font = _font(18, bold=True)

    kicker = str(slide.get("kicker") or f"FPL VORTEX · GAMEWEEK {gameweek}").upper()
    draw.text((165, 300), kicker[:95], font=kicker_font, fill=(76, 229, 207, 255))
    title = str(slide.get("title") or "FPL VORTEX")
    draw.text((160, 355), title, font=title_font, fill=(255, 255, 255, 255),
              stroke_width=1, stroke_fill=(5, 10, 18, 255))

    y = 455
    for index, line in enumerate(slide.get("lines") or []):
        color = (255, 255, 255, 255) if index == 0 else (215, 226, 238, 255)
        for segment in _wrap_pixels(draw, str(line), body_font, 1510):
            if y > 850:
                break
            draw.ellipse((165, y + 12, 177, y + 24), fill=(255, 190, 74, 255))
            draw.text((198, y), segment, font=body_font, fill=color)
            y += 44
        y += 6
        if y > 850:
            break

    footer = "OFFICIAL FPL PUBLIC DATA  ·  PROJECTIONS ARE NOT GUARANTEES"
    draw.text((165, 900), footer, font=footer_font, fill=(143, 164, 185, 255))
    canvas = Image.alpha_composite(canvas, overlay).convert("RGB")
    destination.parent.mkdir(parents=True, exist_ok=True)
    pending = destination.with_name(destination.stem + ".pending.png")
    try:
        canvas.save(pending, format="PNG", optimize=True)
        pending.replace(destination)
    finally:
        pending.unlink(missing_ok=True)


def _run_ffmpeg(arguments: list[str], timeout: int = 900) -> None:
    subprocess.run(
        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", *arguments],
        check=True,
        timeout=timeout,
        capture_output=True,
        text=True,
    )


def _normalise_video_clip(source: Path, destination: Path, *, duration: float | None) -> None:
    arguments = ["-i", str(source)]
    if duration is not None:
        arguments += ["-t", f"{duration:.3f}"]
    arguments += [
        "-map", "0:v:0", "-map", "0:a:0",
        "-vf", f"scale={WIDTH}:{HEIGHT}:force_original_aspect_ratio=decrease,"
               f"pad={WIDTH}:{HEIGHT}:(ow-iw)/2:(oh-ih)/2:color=black,"
               f"fps={FPS},setsar=1,format=yuv420p",
        "-af", "aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo",
        "-r", str(FPS), "-c:v", "libx264", "-preset", "veryfast", "-crf", "21",
        "-g", str(FPS * 2), "-keyint_min", str(FPS * 2), "-sc_threshold", "0",
        "-pix_fmt", "yuv420p", "-threads", "4",
        "-c:a", "aac", "-b:a", "160k", "-ar", "48000", "-ac", "2",
        "-movflags", "+faststart", str(destination),
    ]
    _run_ffmpeg(arguments)


def _render_still_clip(source: Path, destination: Path, duration: float) -> None:
    _run_ffmpeg([
        "-loop", "1", "-framerate", str(FPS), "-i", str(source),
        "-f", "lavfi", "-i", "anullsrc=channel_layout=stereo:sample_rate=48000",
        "-t", f"{duration:.3f}",
        "-vf", f"scale={WIDTH}:{HEIGHT}:force_original_aspect_ratio=decrease,"
               f"pad={WIDTH}:{HEIGHT}:(ow-iw)/2:(oh-ih)/2:color=black,"
               f"zoompan=z='min(zoom+0.00018,1.035)':"
               f"x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':"
               f"d=1:s={WIDTH}x{HEIGHT}:fps={FPS},setsar=1,format=yuv420p",
        "-map", "0:v:0", "-map", "1:a:0",
        "-r", str(FPS), "-c:v", "libx264", "-preset", "veryfast", "-crf", "21",
        "-g", str(FPS * 2), "-keyint_min", str(FPS * 2), "-sc_threshold", "0",
        "-pix_fmt", "yuv420p", "-threads", "4",
        "-c:a", "aac", "-b:a", "160k", "-ar", "48000", "-ac", "2",
        "-shortest", "-movflags", "+faststart", str(destination),
    ])


def _probe_duration(path: Path) -> float:
    result = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "json", str(path)],
        check=True, capture_output=True, text=True, timeout=60,
    )
    return float(json.loads(result.stdout)["format"]["duration"])


def _sha256(path: Path) -> str:
    hasher = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            hasher.update(block)
    return hasher.hexdigest()


def assemble_video(
    asset_dir: Path,
    output_root: Path,
    *,
    plan: str = "ROLL",
    transfer_mode: str = "AUTO",
    data: dict[str, Any] | None = None,
    slide_seconds: float = 2.5,
    intro_seconds: float | None = None,
    outro_seconds: float | None = None,
) -> Path:
    asset_dir = asset_dir.resolve()
    output_root = output_root.resolve()
    if not asset_dir.is_dir():
        raise FileNotFoundError(f"Day 3 asset directory does not exist: {asset_dir}")
    required = [
        "opening.mp4", "outro.mp4", "Background_music.mp3",
        *(f"{index}.png" for index in range(1, 11)),
    ]
    missing = [name for name in required if not (asset_dir / name).is_file()
               or (asset_dir / name).stat().st_size <= 0]
    if missing:
        raise RuntimeError("Day 3 FFmpeg assembly is missing repository assets: " + ", ".join(missing))
    if plan not in {"ROLL", "TRANSFER", "NEITHER"}:
        raise ValueError(f"Unsupported Day 3 plan: {plan}")
    if transfer_mode not in {"AUTO", "MANUAL"}:
        raise ValueError(f"Unsupported transfer mode: {transfer_mode}")
    if not 0.1 <= slide_seconds <= 30:
        raise ValueError("slide_seconds must be between 0.1 and 30 seconds")

    live = data or fetch_live_fpl_data()
    gameweek = int(live["next_gameweek"])
    slides = build_slide_copy(live, plan, transfer_mode)
    output_mp4 = output_root / "MP4" / "COMBINED.mp4"
    slide_dir = output_root / "SLIDE"
    data_dir = output_root / "DATA"
    output_mp4.parent.mkdir(parents=True, exist_ok=True)
    slide_dir.mkdir(parents=True, exist_ok=True)
    data_dir.mkdir(parents=True, exist_ok=True)

    generated_slides: list[Path] = []
    for index, slide in enumerate(slides, 1):
        source_png = asset_dir / f"{index}.png"
        slide_path = slide_dir / f"day3_{index:02d}_gw{gameweek}.png"
        render_graphic(source_png, slide_path, slide, gameweek=gameweek)
        generated_slides.append(slide_path)

    narration = build_narration_segments(slides, gameweek)
    narration_script = data_dir / "Day3_Narration.txt"
    narration_script.write_text("\n\n".join(narration) + "\n", encoding="utf-8")
    narration_manifest = {
        "voice": VOICE_NAME,
        "rate": VOICE_RATE,
        "pitch": VOICE_PITCH,
        "language": "en-GB",
        "captions": "Day3_Captions.srt",
        "script": "Day3_Narration.txt",
        "captions_burned_in": True,
    }

    with tempfile.TemporaryDirectory(prefix="day3-ffmpeg-", dir=output_mp4.parent) as temp_name:
        temp = Path(temp_name)
        clips: list[Path] = []
        padded_voice_segments: list[Path] = []
        speech_durations: list[float] = []
        slide_durations: list[float] = []
        opening = temp / "000-opening.mp4"
        closing = temp / "999-outro.mp4"
        _normalise_video_clip(asset_dir / "opening.mp4", opening, duration=intro_seconds)
        clips.append(opening)

        for index, (slide_path, spoken_text) in enumerate(zip(generated_slides, narration), 1):
            raw_voice = temp / f"{index:03d}-voice.mp3"
            _synthesise_narration(spoken_text, raw_voice)
            speech_duration = _probe_duration(raw_voice)
            visual_duration = max(slide_seconds, speech_duration + 0.25)
            padded_voice = temp / f"{index:03d}-voice.m4a"
            _run_ffmpeg([
                "-i", str(raw_voice),
                "-af", f"aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo,"
                       f"apad,atrim=duration={visual_duration:.3f}",
                "-ar", "48000", "-ac", "2", "-c:a", "aac", "-b:a", "160k",
                "-movflags", "+faststart", str(padded_voice),
            ])
            if not padded_voice.is_file() or padded_voice.stat().st_size <= 0:
                raise RuntimeError(f"Day 3 voiceover segment {index} could not be padded.")
            padded_voice_segments.append(padded_voice)
            speech_durations.append(speech_duration)
            slide_durations.append(visual_duration)

            clip = temp / f"{index:03d}-slide.mp4"
            _render_still_clip(slide_path, clip, visual_duration)
            clips.append(clip)

        _normalise_video_clip(asset_dir / "outro.mp4", closing, duration=outro_seconds)
        clips.append(closing)

        voice_concat_file = temp / "voice-concat.txt"
        voice_concat_file.write_text(
            "".join("file '" + str(path).replace("'", "'\\''") + "'\n"
                    for path in padded_voice_segments),
            encoding="utf-8",
        )
        voiceover_path = data_dir / "Day3_Voiceover.m4a"
        _run_ffmpeg([
            "-f", "concat", "-safe", "0", "-i", str(voice_concat_file),
            "-vn", "-c:a", "aac", "-b:a", "160k", "-ar", "48000", "-ac", "2",
            "-movflags", "+faststart", str(voiceover_path),
        ])

        intro_duration = _probe_duration(opening)
        captions_path = data_dir / "Day3_Captions.srt"
        _write_captions(
            narration, speech_durations, slide_durations,
            start_offset=intro_duration, destination=captions_path,
        )

        concat_file = temp / "concat.txt"
        concat_file.write_text(
            "".join("file '" + str(path).replace("'", "'\\''") + "'\n" for path in clips),
            encoding="utf-8",
        )
        joined = temp / "joined.mp4"
        _run_ffmpeg([
            "-f", "concat", "-safe", "0", "-i", str(concat_file),
            "-c", "copy", "-movflags", "+faststart", str(joined),
        ])
        duration = _probe_duration(joined)
        pending = output_mp4.with_name("COMBINED.pending.mp4")
        fade_start = max(0.0, duration - 1.25)
        intro_delay_ms = int(round(intro_duration * 1000))
        filter_complex = (
            "[0:a]aresample=48000,aformat=channel_layouts=stereo,volume=0.58[ident];"
            f"[1:a]aresample=48000,volume=0.14,atrim=duration={duration:.3f},"
            f"afade=t=out:st={fade_start:.3f}:d={max(0.1, duration-fade_start):.3f}[bed];"
            f"[2:a]aresample=48000,aformat=channel_layouts=stereo,"
            f"adelay={intro_delay_ms}|{intro_delay_ms},"
            f"apad=pad_dur={duration:.3f},atrim=duration={duration:.3f},volume=1.0[voice];"
            "[ident][bed][voice]amix=inputs=3:duration=first:dropout_transition=0:normalize=0,"
            "alimiter=limit=0.96[a]"
        )
        subtitle_path = _escape_filter_path(captions_path)
        subtitle_filter = (
            f"subtitles=filename='{subtitle_path}':"
            "force_style='FontName=DejaVu Sans,FontSize=22,PrimaryColour=&H00FFFFFF,"
            "OutlineColour=&H90000000,BorderStyle=1,Outline=2,Shadow=1,Alignment=2,MarginV=46'"
        )
        try:
            _run_ffmpeg([
                "-i", str(joined),
                "-stream_loop", "-1", "-i", str(asset_dir / "Background_music.mp3"),
                "-i", str(voiceover_path),
                "-filter_complex", filter_complex,
                "-map", "0:v:0", "-map", "[a]", "-t", f"{duration:.3f}",
                "-vf", f"fps={FPS},setsar=1,format=yuv420p,{subtitle_filter}",
                "-r", str(FPS), "-fps_mode", "cfr",
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "21",
                "-threads", "4", "-pix_fmt", "yuv420p",
                "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2",
                "-movflags", "+faststart", str(pending),
            ])
            if not pending.is_file() or pending.stat().st_size <= 0:
                raise RuntimeError("FFmpeg did not create a non-empty Day 3 final MP4.")
            from day3.verify_evidence import assert_video_is_16x9
            assert_video_is_16x9(pending)
            pending.replace(output_mp4)
        finally:
            pending.unlink(missing_ok=True)

    manifest = {
        "version": 1,
        "gameweek": gameweek,
        "next_gameweek": gameweek,
        "deadline": live.get("deadline"),
        "captured_at": live.get("captured_at"),
        "source": live.get("source", "Official Fantasy Premier League public API"),
        "source_sha256": source_data_sha256(live),
        "briefing_sha256": briefing_data_sha256(live, plan, transfer_mode),
        "plan": plan,
        "transfer_mode": transfer_mode,
        "output": "MP4/COMBINED.mp4",
        "width": WIDTH,
        "height": HEIGHT,
        "aspect_ratio": "16:9",
        "fps": FPS,
        "duration_seconds": round(_probe_duration(output_mp4), 3),
        "bytes": output_mp4.stat().st_size,
        "sha256": _sha256(output_mp4),
        "slides": [path.name for path in generated_slides],
        "voiceover": {
            **narration_manifest,
            "audio": "Day3_Voiceover.m4a",
            "captions_sha256": _sha256(data_dir / "Day3_Captions.srt"),
            "script_sha256": _sha256(narration_script),
            "audio_sha256": _sha256(voiceover_path),
        },
    }
    (data_dir / "day3_video_manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(
        f"[DAY 3] FFmpeg final MP4 assembled: {output_mp4} "
        f"({manifest['bytes']:,} bytes, {WIDTH}x{HEIGHT}, {FPS} fps, "
        f"{manifest['duration_seconds']:.1f}s)"
    )
    return output_mp4


def main() -> None:
    parser = argparse.ArgumentParser(description="Build the final landscape Day 3 MP4 from repository artwork and Creative Claw audio.")
    parser.add_argument("--assets-dir", type=Path, required=True)
    parser.add_argument("--output-root", type=Path, required=True)
    parser.add_argument("--plan", choices=("ROLL", "TRANSFER", "NEITHER"), default="ROLL")
    parser.add_argument("--transfer-mode", choices=("AUTO", "MANUAL"), default="AUTO")
    parser.add_argument("--slide-seconds", type=float, default=2.5)
    args = parser.parse_args()
    assemble_video(
        args.assets_dir, args.output_root, plan=args.plan,
        transfer_mode=args.transfer_mode, slide_seconds=args.slide_seconds,
    )


if __name__ == "__main__":
    main()
