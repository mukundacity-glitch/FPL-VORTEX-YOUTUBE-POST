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

from vortex.football_identity import full_club_name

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
    result = {}
    for team in data.get("teams", []):
        if team.get("id") is None:
            continue
        canonical = str(team.get("name") or team.get("short_name") or "Club")
        try:
            name = full_club_name(team, canonical, speech=True)
        except ValueError:
            name = canonical
        result[int(team["id"])] = name
    return result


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
        + (f" · {p['chance']:.0f}% chance" if p["chance"] is not None and 0 <= p["chance"] < 100
           else " · Availability flag" if p["status"] != "a" else "")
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
        status_text = {
            "a": "Available flag", "d": "Doubtful", "i": "Injured",
            "s": "Suspended", "u": "Unavailable", "n": "Not in squad",
        }.get(player["status"], "Status " + player["status"].upper())
        if player["chance"] is not None and player["chance"] >= 0:
            status_text += f" · {player['chance']:.0f}% chance"
        if player["news"]:
            # A clearly marked excerpt protects the six-row card and speech pace.
            status_text += " · " + textwrap.shorten(player["news"], width=150, placeholder="…")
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
    plan_lines = {
        "TRANSFER": ["Review the projected gain against the cost of a move.",
                     "Confirm expected minutes, availability and fixture.",
                     "Check your own squad budget and free transfers.",
                     "A transfer hit needs a stronger case than a free move.",
                     "These are general comparisons, not a personalised squad selection."],
        "ROLL": ["Keep the free transfer if your current squad is viable.",
                 "Review injury flags and likely minutes before the deadline.",
                 "Compare the benefit of moving now with future flexibility.",
                 "Do not roll purely because a projection looks close."],
        "NEITHER": ["No transfer action is selected for this briefing.",
                    "Review captaincy, availability and your starting eleven.",
                    "Check the official deadline and any late team news."],
    }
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
         "lines": plan_lines[plan]},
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
    for old, new in (("·", ", "), ("—", ": "), ("(H)", " at home"),
                     ("(A)", " away"), (" v ", " versus "), ("%", " per cent")):
        text = text.replace(old, new)
    terms = {"FDR": "fixture difficulty rating", "EP": "expected points",
             "GK": "goalkeeper", "DEF": "defender", "MID": "midfielder", "FWD": "forward"}
    text = re.sub(r"\b(FDR|EP|GK|DEF|MID|FWD)\b", lambda match: terms[match.group(0)], text)
    text = text.replace("£", " pounds ").replace("&", " and ")
    return re.sub(r"\s+", " ", text).strip()


def _sentence(text: str) -> str:
    text = text.strip()
    return text if text.endswith((".", "!", "?", "…")) else text + "."


def _spoken_rows(rows: list[str], *, limit: int = 3) -> str:
    return " ".join(_sentence(row) for row in rows[:limit])


def _player_comparison(row: str) -> str:
    """Read the evidence conversationally without introducing new claims."""
    parts = [part.strip() for part in row.split("·")]
    if len(parts) < 6:
        return _sentence(_spoken_line(row))
    name = re.sub(r"^\d+\.\s*", "", parts[0])
    club, position, price, estimate, ownership = parts[1:6]
    metric = _spoken_line(estimate)
    if metric.startswith("expected points "):
        metric = metric.removeprefix("expected points ") + " expected points"
    elif metric.startswith("Form "):
        metric = "a recent form rating of " + metric.removeprefix("Form ")
    result = (f"{name} of {club} costs {_spoken_line(price)}, with {metric}. "
              f"Ownership is {_spoken_line(ownership).removesuffix(' owned')}.")
    if len(parts) > 6:
        result += " " + _sentence("Availability check: " + _spoken_line(parts[6]))
    return result


def build_narration_segments(slides: list[dict[str, Any]], gameweek: int) -> list[str]:
    if len(slides) != 10:
        raise RuntimeError(f"Day 3 narration expects ten slides, received {len(slides)}")
    lines = [[_spoken_line(line) for line in slide.get("lines", [])] for slide in slides]
    projection = "estimate" in str(slides[2].get("kicker", "")).lower()
    board = " ".join(_player_comparison(row) for row in slides[2]["lines"][:3])
    remaining = " The other names are on your screen." if len(lines[2]) > 3 else ""
    metric_context = ("Expected points are a starting point, not a guaranteed return." if projection
                      else "These are recent-form numbers, not forecasts for the next round.")
    decision = str(slides[8].get("kicker", "")).upper()
    if decision.startswith("TRANSFER"):
        decision_intro = ("If you're making a transfer, start with the problem you're trying to solve. "
                          "A move needs to improve your own squad, not just win a ranking table.")
    elif decision.startswith("ROLL"):
        decision_intro = ("Thinking about rolling? The value of a free transfer is flexibility, "
                          "provided your current eleven is in good shape.")
    else:
        decision_intro = "No transfer action is selected today. Focus on the starting eleven and captaincy."
    return [
        f"One decision can change your Gameweek {gameweek}. "
        "Do you fix a weakness now, or keep your options open? "
        "Welcome to FPL VORTEX. Here's the evidence to help you decide.",
        f"First, the Gameweek {gameweek} picture. "
        + _spoken_rows([row for row in lines[1] if row.startswith("Fixtures")], limit=1)
        + " Keep the official deadline in mind, because late team news can change your plan.",
        "Here's where the numbers get interesting. " + board + remaining + " " + metric_context,
        "Before spending a transfer, check who might actually play. "
        + _spoken_rows(lines[3], limit=3)
        + (" The remaining flags are on screen." if len(lines[3]) > 3 else "")
        + " A flag is not a confirmed team sheet. Wait for the latest club updates if you can.",
        "Now look at the fixtures. " + _spoken_rows(lines[4], limit=3)
        + (" See the other fixtures on screen." if len(lines[4]) > 3 else "")
        + " A lower difficulty rating can help narrow the search. It doesn't predict the score.",
        "Chasing rank? Here's the differential radar. " + _spoken_rows(lines[5], limit=3)
        + (" The other candidates are on screen." if len(lines[5]) > 3 else "")
        + " Low ownership isn't enough by itself. Look for a reliable role and minutes.",
        "The ownership board shows how concentrated the field is. " + _spoken_rows(lines[6], limit=3)
        + (" The rest of the board is on screen." if len(lines[6]) > 3 else "")
        + " Ownership is context for risk, not a reason to copy everyone else.",
        "For captaincy, start with the strongest available comparison. "
        + _spoken_rows(lines[7]) + " Check likely minutes and the latest availability before locking it in.",
        decision_intro + " " + _spoken_rows(lines[8], limit=4),
        f"That's the Gameweek {gameweek} decision desk. "
        "Make the move that improves your own squad. Check the team news before the deadline, "
        "and trust the process. Thanks for watching FPL VORTEX.",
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
        raise RuntimeError(f"Day 3 British voiceover generation failed: {error}") from error
    if not destination.is_file() or destination.stat().st_size < 1_000:
        raise RuntimeError(f"Day 3 voiceover is missing or incomplete: {destination.name}")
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
        raise RuntimeError("Day 3 caption timing does not match the voiceover segments.")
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


# Inset only: the approved corner branding, outer frame and footer remain still.
CARD_PANEL = (105, 255, 1815, 895)
PROGRESS_BOX = (165, 866, 1755, 874)
SCENE_ACCENTS = ((153, 215, 197), (169, 202, 231), (225, 197, 132),
                 (231, 173, 183), (153, 215, 197), (205, 181, 230),
                 (169, 202, 231), (225, 197, 132), (153, 215, 197), (205, 181, 230))


def _fit_card_rows(draw, rows: list[str]):
    for size in range(34, 19, -1):
        fnt = _font(size)
        wrapped = [_wrap_pixels(draw, row, fnt, 1460) for row in rows]
        step = size + 9
        heights = [max(50, len(row) * step + 16) for row in wrapped]
        if sum(heights) + max(0, len(rows) - 1) * 7 <= 408 and all(
            draw.textlength(line, font=fnt) <= 1460 for row in wrapped for line in row
        ):
            return fnt, wrapped, heights, step
    raise RuntimeError("Day 3 graphic copy exceeds the safe card area; refusing a truncated graphic.")


def render_graphic(background_path: Path, destination: Path, slide: dict[str, Any],
                   *, gameweek: int, scene_index: int = 1) -> None:
    with Image.open(background_path) as source:
        background = source.convert("RGB").resize((WIDTH, HEIGHT), Image.Resampling.LANCZOS)
    canvas = background.convert("RGBA")
    overlay = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    accent = SCENE_ACCENTS[(scene_index - 1) % len(SCENE_ACCENTS)]
    draw.rounded_rectangle(CARD_PANEL, radius=30, fill=(8, 15, 26, 247),
                           outline=(*accent, 255), width=2)
    draw.rounded_rectangle((105, 255, 114, 895), radius=5, fill=(*accent, 255))
    kicker = str(slide.get("kicker") or f"FPL VORTEX · GAMEWEEK {gameweek}").upper()
    title = str(slide.get("title") or "FPL VORTEX")
    for text, y, max_width, font_size, colour in (
        (kicker, 280, 1330, 25, accent),
        (title, 333, 1570, 56, (248, 250, 252)),
    ):
        size = font_size
        while size > 20 and draw.textlength(text, font=_font(size, bold=True)) > max_width:
            size -= 1
        fnt = _font(size, bold=True)
        if draw.textlength(text, font=fnt) > max_width:
            raise RuntimeError("Day 3 heading exceeds the safe card area")
        draw.text((165, y), text, font=fnt, fill=(*colour, 255))
    draw.text((1755, 280), f"{scene_index:02d} / 10", anchor="ra",
              font=_font(24, bold=True), fill=(*accent, 255))
    draw.line((165, 408, 1755, 408), fill=(57, 71, 88, 255), width=2)
    rows = [str(line) for line in slide.get("lines") or []]
    fnt, wrapped, heights, step = _fit_card_rows(draw, rows)
    y = 426
    for index, (lines, row_height) in enumerate(zip(wrapped, heights)):
        draw.rounded_rectangle((165, y, 1755, y + row_height), radius=12,
                               fill=(23, 33, 47, 255) if index % 2 == 0 else (18, 27, 40, 255))
        draw.rounded_rectangle((165, y + 7, 171, y + row_height - 7), radius=3, fill=(*accent, 255))
        for offset, line in enumerate(lines):
            draw.text((193, y + 8 + offset * step), line, font=fnt, fill=(238, 244, 250, 255))
        y += row_height + 7
    draw.rounded_rectangle(PROGRESS_BOX, radius=4, fill=(48, 60, 73, 255))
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


def _motion_filters(duration: float, scene_index: int) -> str:
    """A stepped, time-driven scene rail, with no global zoom or logo crop."""
    x1, y1, x2, y2 = PROGRESS_BOX
    accent = SCENE_ACCENTS[(scene_index - 1) % len(SCENE_ACCENTS)]
    colour = "0x%02x%02x%02x" % accent
    segments = 24
    filters = []
    for index in range(segments):
        left = x1 + (x2 - x1) * index // segments
        right = x1 + (x2 - x1) * (index + 1) // segments
        threshold = duration * index / segments
        filters.append(f"drawbox=x={left}:y={y1}:w={right-left}:h={y2-y1}:"
                       f"color={colour}:t=fill:enable='gte(t,{threshold:.6f})'")
    return ",".join(filters)


def _render_still_clip(source: Path, destination: Path, duration: float, *, scene_index: int = 1) -> None:
    _run_ffmpeg([
        "-loop", "1", "-framerate", str(FPS), "-i", str(source),
        "-f", "lavfi", "-i", "anullsrc=channel_layout=stereo:sample_rate=48000",
        "-t", f"{duration:.3f}",
        "-vf", f"scale={WIDTH}:{HEIGHT}:force_original_aspect_ratio=decrease,"
               f"pad={WIDTH}:{HEIGHT}:(ow-iw)/2:(oh-ih)/2:color=black,"
               f"fps={FPS},setsar=1,{_motion_filters(duration, scene_index)},format=yuv420p",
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
        render_graphic(source_png, slide_path, slide, gameweek=gameweek, scene_index=index)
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
        "provider": "edge-tts",
        "paid_voice_generation": False,
    }

    with tempfile.TemporaryDirectory(prefix="day3-ffmpeg-", dir=output_mp4.parent) as temp_name:
        temp = Path(temp_name)
        clips: list[Path] = []
        padded_voice_segments: list[Path] = []
        speech_durations: list[float] = []
        word_timings: list[list[dict]] = []
        slide_durations: list[float] = []
        opening = temp / "000-opening.mp4"
        closing = temp / "999-outro.mp4"
        _normalise_video_clip(asset_dir / "opening.mp4", opening, duration=intro_seconds)
        clips.append(opening)

        for index, (slide_path, spoken_text) in enumerate(zip(generated_slides, narration), 1):
            raw_voice = temp / f"{index:03d}-voice.mp3"
            _synthesise_narration(spoken_text, raw_voice)
            speech_duration = _probe_duration(raw_voice)
            timing_path = raw_voice.with_suffix(".timing.json")
            word_timings.append(json.loads(timing_path.read_text(encoding="utf-8")) if timing_path.is_file() else [])
            visual_duration = math.ceil(max(slide_seconds, speech_duration + 0.35) * FPS) / FPS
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
            _render_still_clip(slide_path, clip, visual_duration, scene_index=index)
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
        narration_manifest["caption_timing_by_scene"] = _write_captions(
            narration, speech_durations, slide_durations,
            start_offset=intro_duration, destination=captions_path, word_timings=word_timings,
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
            f"[1:a]aresample=48000,volume=0.085,atrim=duration={duration:.3f},"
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
        "motion": {"style": "fixed-brand scene progress", "scene_count": len(generated_slides),
                   "scene_duration_seconds": [round(value, 3) for value in slide_durations]},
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
