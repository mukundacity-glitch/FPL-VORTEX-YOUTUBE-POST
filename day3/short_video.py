"""Build a native vertical Day 3 brief from the official planning snapshot."""
from __future__ import annotations

import asyncio
import json
import math
import subprocess
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image, ImageDraw, ImageFont

from day3.prepare_assets import approved_font


SIZE = (2160, 3840)
FPS = 60


def build_beats(bootstrap, fixtures, gw, plan, chip):
    teams = {int(row["id"]): row["name"] for row in bootstrap["teams"]}
    slate = [row for row in fixtures if row.get("event") == gw and row.get("kickoff_time")]
    counts = Counter(team for row in slate for team in (row["team_h"], row["team_a"]))
    players = []
    for row in bootstrap["elements"]:
        if row.get("status") != "a" or not counts[row["team"]]:
            continue
        try:
            xp = float(row["ep_next"])
            owned = float(row["selected_by_percent"])
        except (KeyError, ValueError, TypeError):
            continue
        if math.isfinite(xp) and math.isfinite(owned) and xp > 0 and 0 <= owned <= 100:
            players.append((row, xp, owned))
    players.sort(key=lambda item: (-item[1], item[0]["id"]))
    if not players or not slate:
        raise ValueError("Short requires official player projections and a scheduled fixture slate")
    captain, xp, _ = players[0]
    differential = next((item for item in players if item[2] < 10), None)
    if differential is None:
        raise ValueError("Short requires an eligible differential below 10% ownership")
    diff, diff_xp, ownership = differential
    rated = sorted(
        (row["team_" + side + "_difficulty"], row["id"], row["team_" + side], row["team_" + other])
        for row in slate for side, other in (("h", "a"), ("a", "h"))
        if type(row.get("team_" + side + "_difficulty")) is int
        and 1 <= row["team_" + side + "_difficulty"] <= 5
    )
    movers = [row for row, _, _ in players if type(row.get("cost_change_event")) is int
              and type(row.get("now_cost")) is int and row["now_cost"] > 0]
    if not rated or not movers:
        raise ValueError("Short requires valid official fixture ratings and market prices")
    fdr, _, target, opponent = rated[0]
    mover = min(movers, key=lambda row: (-abs(row["cost_change_event"]), row["id"]))
    movement, price = mover["cost_change_event"], mover["now_cost"] / 10
    if plan == "ROLL":
        verdict = ("Roll the transfer", "0 transfers planned", "I'm rolling. Zero transfers planned this week.")
    elif plan == "TRANSFER":
        verdict = ("Make a transfer", "Check the 4-point hit", "My plan is to transfer. Check the four-point cost for each move beyond your free allowance.")
    elif plan == "NEITHER" and chip:
        verdict = (f"Plan the {chip}", f"Gameweek {gw} · planned", f"I'm planning the {chip} for Gameweek {gw}.")
    else:
        raise ValueError("Short requires a validated plan")
    change = f"{movement / 10:+.1f}m" if movement else "0.0m"
    return [
        ("Captain watch", f"{captain['web_name']} · {xp:.1f} projected points", f"{captain['web_name']} is the captain watch. FPL projects {xp:.1f} points for {teams[captain['team']]}."),
        ("Differential", f"{diff['web_name']} · {ownership:.1f}% owned", f"{diff['web_name']} of {teams[diff['team']]} has {ownership:.1f} percent ownership and {diff_xp:.1f} projected points."),
        ("Fixture to target", f"FDR {fdr}/5 · {teams[target]}", f"{teams[target]} face {teams[opponent]}. Official difficulty is {fdr} out of five."),
        ("Price watch", f"{mover['web_name']} · £{price:.1f}m", f"{mover['web_name']} of {teams[mover['team']]} is {price:.1f} million, a {movement / 10:+.1f} million change this event."),
        verdict,
        ("Your call", f"Gameweek {gw}", f"Who's your Gameweek {gw} captain? Tell me below. Projections are estimates."),
    ], change


def _wrap(draw, text, font, max_width):
    lines = []
    current = ""
    for word in text.split():
        candidate = f"{current} {word}".strip()
        if current and draw.textlength(candidate, font=font) > max_width:
            lines.append(current)
            current = word
        else:
            current = candidate
        if draw.textlength(current, font=font) > max_width:
            raise ValueError("A Day 3 Short word exceeds the safe layout")
    return "\n".join([*lines, current])


def _card(path, gw, beat, price_change):
    label, figure, caption = beat
    if label == "Price watch":
        figure += f"\n{price_change} this event"
    image = Image.new("RGB", SIZE, "#091522")
    draw = ImageDraw.Draw(image)
    face = approved_font("BarlowCondensed-Bold.ttf")
    label_font, figure_font, caption_font = [ImageFont.truetype(face, size) for size in (108, 205, 105)]
    draw.rounded_rectangle((150, 340, 1960, 2620), radius=94, fill="#112739", outline="#225369", width=8)
    draw.text((245, 500), f"FPL VORTEX   /   GW{gw}", font=label_font, fill="#9deaf4")
    draw.text((245, 1050), label.upper(), font=label_font, fill="#83f1ce")
    wrapped = "\n".join(_wrap(draw, line, figure_font, 1540) for line in figure.splitlines())
    box = draw.multiline_textbbox((245, 1280), wrapped, font=figure_font, spacing=24)
    if box[3] > 2450:
        raise ValueError("Day 3 Short figure overlaps the card margin")
    draw.multiline_text((245, 1280), wrapped, font=figure_font, fill="#ffffff", spacing=24)
    wrapped = _wrap(draw, caption, caption_font, 1490)
    box = draw.multiline_textbbox((245, 2790), wrapped, font=caption_font, spacing=20)
    if box[3] > 3430:
        raise ValueError("Day 3 Short captions exceed the safe area")
    draw.multiline_text((245, 2790), wrapped, font=caption_font, fill="#ffffff", spacing=20)
    image.save(path)


def _duration(path):
    value = subprocess.check_output([
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "default=nw=1:nk=1", str(path),
    ], text=True, timeout=30)
    return float(value)


async def _speak(path, text):
    import edge_tts

    for attempt in range(3):
        try:
            await asyncio.wait_for(
                edge_tts.Communicate(text, "en-GB-RyanNeural", rate="+6%").save(str(path)), timeout=45,
            )
            return
        except Exception:
            if attempt == 2:
                raise RuntimeError("Ryan narration unavailable for Day 3 Short") from None
            await asyncio.sleep(2 ** attempt)


def render_short(namespace, plan, chip):
    snapshot = namespace["DAY3_EVIDENCE"]
    gw = snapshot["next_gw"]
    beats, change = build_beats(snapshot["_bootstrap"], snapshot["_short_fixtures"], gw, plan, chip)
    if episode := snapshot.get("final_thoughts"):
        headline, speech = episode["short_opening"]
        beats[0] = ("My final thoughts", headline, speech)
        # The opening already contains the same action as the landscape episode.
        del beats[4]
    output = Path(namespace["OUTPUT_ROOT"])
    final = output / "MP4" / f"Day3_GW{gw}_SHORT.mp4"
    thumbnail = output / "DATA" / "day3_short_thumbnail.jpg"
    timestamps = []
    with TemporaryDirectory(prefix=".day3-short-", dir=final.parent) as temp:
        work = Path(temp)
        elapsed = 0.0
        files = []
        for index, beat in enumerate(beats):
            print(f"[day3] short beat {index + 1}/{len(beats)}", flush=True)
            card, audio, video = (work / f"beat-{index}.{ext}" for ext in ("png", "mp3", "mp4"))
            _card(card, gw, beat, change)
            if index == 0:
                with Image.open(card) as image:
                    image.resize((1080, 1920), Image.Resampling.LANCZOS).save(thumbnail, quality=88)
            asyncio.run(_speak(audio, beat[2]))
            duration = math.ceil((_duration(audio) + .35) * FPS) / FPS
            timestamps.append(f"0:{int(elapsed):02d} {beat[0]}")
            elapsed += duration
            if elapsed > 60:
                raise ValueError("Spoken Day 3 Short exceeds 60 seconds")
            subprocess.run([
                "ffmpeg", "-nostdin", "-v", "error", "-loop", "1", "-framerate", str(FPS), "-i", str(card),
                "-i", str(audio), "-map", "0:v", "-map", "1:a", "-t", str(duration),
                "-vf", "scale=out_color_matrix=bt709,format=yuv420p,fade=t=in:d=0.15",
                "-c:v", "libx264", "-threads", "4", "-preset", "slow", "-crf", "17",
                "-colorspace", "bt709", "-color_trc", "bt709", "-color_primaries", "bt709",
                "-c:a", "aac", "-b:a", "320k", "-aac_ms", "0", "-aac_is", "0", "-aac_pns", "0",
                "-ar", "48000", "-ac", "2", "-af", "apad",
                str(video),
            ], check=True, timeout=600)
            files.extend([f"file {video.name}", f"duration {duration:.9f}"])
        concat = work / "beats.ffconcat"
        concat.write_text("\n".join(files) + "\n", encoding="utf-8")
        assembled = work / "short.mp4"
        subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-f", "concat", "-i", str(concat),
                        "-c", "copy",
                        "-bsf:v", "h264_metadata=colour_primaries=1:transfer_characteristics=1:matrix_coefficients=1",
                        "-movflags", "+faststart", str(assembled)], check=True, timeout=60)
        assembled.replace(final)
    metadata = {
        "title": f"FPL GW{gw} Captain, Differential and Transfer Call",
        "description": "\n".join([*timestamps, "", "Official FPL data https://fantasy.premierleague.com/",
                                   "Projections are estimates. #FPL #Shorts"]),
        "tags": ["FPL", "Fantasy Premier League", f"FPL GW{gw}", "Shorts"],
        "category_id": "17", "language": "en-GB",
    }
    (output / "DATA" / "day3_short_metadata.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    snapshot["short_claims"] = {"plan": plan, "chip": chip, "beats": [list(beat) for beat in beats], "change": change}
    return final, thumbnail
