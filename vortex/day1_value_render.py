"""Build, narrate and append genuine Scene 05 to the freshly rendered Day 1 master.

The first four scenes are NOT regenerated or removed by the data layer: their
actual completed program clip is carried through the splice. Never silently
reuse previous-episode video assets. Output may be published only after QA.
"""
from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import math
import os
import re
from pathlib import Path
import shutil
import subprocess
import tempfile

import edge_tts
import requests
from PIL import Image

from day3.wcfh_delivery import PROFILE, VOICE

from .day1_value_live import make_live_value_board
from .day1_render_profile import profile, probe as verify_profile
from .day1_final_scenes import SCENE_KEYS
from .youtube_studio_package import DAY1_MAX_EXPORT_SECONDS


def run(*args, cwd=None):
    process = subprocess.run([str(x) for x in args], capture_output=True, text=True, cwd=cwd)
    if process.returncode:
        raise RuntimeError(f"{args[0]} failed: {process.stderr[-3500:]}")
    return process.stdout


def probe(path):
    return json.loads(run("ffprobe", "-v", "error", "-show_format",
                          "-show_streams", "-of", "json", path))


def duration(path):
    value = float(probe(path).get("format", {}).get("duration") or 0)
    if not math.isfinite(value) or value <= 0:
        raise ValueError(f"Invalid media duration: {path}")
    return value


def video_size(path):
    tracks = [s for s in probe(path)["streams"] if s.get("codec_type") == "video"]
    if len(tracks) != 1:
        raise ValueError(f"Expected one video track: {path}")
    return int(tracks[0]["width"]), int(tracks[0]["height"])


def write_json(path, payload):
    tmp = path.with_name("." + path.name + ".tmp")
    tmp.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)


def _speaking_name(player):
    return re.sub(r"^[A-Za-z]\.\s*", "", player["name"].strip())


SCENE_LIMIT_SECONDS = 180


def narration_parts(board, *, compact=False):
    def price(value):
        return f"{float(value):.1f} million pounds"

    starters = board["starters"]
    players = [*starters, *board["bench"]]
    captain = next(p for p in starters if p["captain"])
    gameweek = board["nextGameweek"]
    horizon = max(1, int(board.get("forecastHorizonWeeks") or len(board.get("projections") or [])))
    horizon_total = float(board.get("fiveGwXpts") or 0.0)
    average_week = horizon_total / horizon
    parts = [(
        None,
        f"Here’s the Vortex model squad for Gameweek {gameweek}, at {price(board['totalCost'])}. "
        f"That leaves {price(board['bank'])} in the bank. Across the next {horizon} Gameweeks, "
        f"the starting eleven and captain are forecast at {horizon_total:.1f} points, "
        f"or {average_week:.1f} a week. Treat that as a research estimate, not a promise."
    )]
    if compact:
        parts = [(None, f"Gameweek {gameweek}. This squad costs {price(board['totalCost'])}. "
                  f"Our {horizon}-week estimate is {horizon_total:.1f} points including captaincy, "
                  f"or {average_week:.1f} per week.")]
    changes = board.get("selectionChanges", {})
    removed, added = changes.get("omitted", []), changes.get("added", [])
    if removed and added and board.get("preferredCost", 0) and board["preferredCost"] > board["budget"]:
        parts.append((
            None,
            "To stay inside the budget, the model selects "
            f"{' and '.join(added)} and leaves out {' and '.join(removed)}."
        ))
    for position in ("GK", "DEF", "MID", "FWD"):
        picks = [p for p in players if p["position"] == position]
        for index, player in enumerate(picks):
            name = _speaking_name(player)
            stats = player.get("heroStats", {})
            points = float(player.get("nextGwXpts") or 0.0)
            expected_minutes = player.get("expectedMinutesNextGW")
            signal = str(player.get("modelSignal") or "LIMITED").upper()

            if compact:
                if player["id"] == captain["id"]:
                    vice = next(p for p in starters if p.get("viceCaptain"))
                    gap = float(f"{points:.1f}") - float(f"{vice['nextGwXpts']:.1f}")
                    line = f"Captain {name}, {points:.1f} projected points."
                    if round(gap, 1) > 0:
                        line += f" That’s {gap:.1f} ahead of {_speaking_name(vice)}."
                elif position == "GK" and index == 0:
                    line = f"{name} starts in goal, at {points:.1f} projected points."
                else:
                    line = f"{name} projects at {points:.1f} points."
            elif player["id"] == captain["id"]:
                line = (
                    f"{name} takes the armband, with the strongest starting-XI forecast "
                    f"at {points:.1f} points."
                )
                if position == "GK":
                    line = f"{name} starts in goal and takes the armband, at {points:.1f} projected points."
            elif position == "GK":
                if index == 0:
                    line = f"{name} starts in goal, projected at {points:.1f} points."
                else:
                    line = f"{name} is the reserve goalkeeper, priced at {price(player['price'])}."
            elif position == "DEF":
                hits, games = stats.get("defconHits"), stats.get("defconAppearances")
                if hits is not None and games:
                    line = f"{name} reached ten defensive actions in {hits} of {games} tracked appearances."
                elif stats.get("defensiveActions90") is not None:
                    line = f"{name} averages {stats['defensiveActions90']:.1f} defensive actions per ninety."
                else:
                    line = f"{name} projects at {points:.1f} points."
                if index == 0:
                    line = "For defenders, ten defensive actions in a match earn two FPL points. " + line
            else:
                xg, xa = stats.get("xg90"), stats.get("xa90")
                if xg is not None and xa is not None:
                    line = f"{name} records {xg:.2f} expected goals and {xa:.2f} expected assists per ninety."
                elif xg is not None:
                    line = f"{name} records {xg:.2f} expected goals per ninety."
                elif xa is not None:
                    line = f"{name} records {xa:.2f} expected assists per ninety."
                else:
                    line = f"{name} projects at {points:.1f} points."
            if not compact and expected_minutes is not None and signal != "STRONG":
                line += (
                    f" Recent data signal is {signal.lower()}, with around "
                    f"{round(float(expected_minutes))} minutes modelled."
                )
            parts.append((player["id"], line))
    if compact:
        parts.append((None, "Check late team news before the deadline."))
        return parts
    parts.append((
        None,
        f"The available {horizon}-Gameweek outlook is built from official prices, availability, "
        f"minutes, fixtures and the Vortex research model. Check late team news before the "
        f"deadline. I’ll see you for the next Gameweek."
    ))
    return parts

def rewritten_value_narration(board):
    """The user’s five-part Value Board read, using its actual squad and forecast."""
    from .day1_brief import deadline_copy

    try:
        horizon = int(board["forecastHorizonWeeks"])
        total = float(board["fiveGwXpts"])
        cost, bank = (float(board[k]) for k in ("totalCost", "bank"))
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError("Missing Value Board cost, bank or projection evidence") from exc
    if horizon < 1 or not all(math.isfinite(v) and v >= 0 for v in (total, cost, bank)):
        raise ValueError("Invalid Value Board budget or projection evidence")
    starters = board["starters"]
    captain = next(p for p in starters if p.get("captain"))
    vice = next(p for p in starters if p.get("viceCaptain"))
    cap_points, vice_points = (float(f"{float(p['nextGwXpts']):.1f}") for p in (captain, vice))
    margin = cap_points - vice_points
    parts = [(None,
        f"This is the Value Board squad for Gameweek {board['nextGameweek']}. "
        f"Cost: {cost:.1f} million pounds. Budget remaining: {bank:.1f} million pounds. "
        f"Our {horizon}-week projection: {total:.1f} points, captaincy included. "
        f"That is {total/horizon:.1f} points per week.")]
    cap = f"The armband goes to {_speaking_name(captain)}. {cap_points:.1f} projected points"
    if margin > .001:
        cap += f", just {margin:.1f} ahead of {_speaking_name(vice)}. That's the strongest projection in the starting eleven."
    elif abs(margin) <= .001:
        cap += f", level with {_speaking_name(vice)} on the rounded forecast."
    else:
        cap += ". That's the board's captaincy recommendation, not a guarantee."
    parts.append((captain["id"], cap))

    players = [*starters,*board["bench"]]
    for position, heading in (("GK","In goal"),("DEF","Defence"),("MID","Midfield"),("FWD","Forwards")):
        pool = [p for p in players if p["position"] == position]
        for order,p in enumerate(pool):
            prefix = ("Reserve goalkeeper: " if position == "GK" and order == 1 else
                      f"{heading}: " if order == 0 else "")
            parts.append((p["id"], f"{prefix}{_speaking_name(p)}, {float(p['nextGwXpts']):.1f} projected points."))
        if position == "DEF":
            values = [p for p in pool if float(p["price"]) > 0]
            if values:
                best = max(values,key=lambda p:float(p["nextGwXpts"])/float(p["price"]))
                ppm = float(best["nextGwXpts"])/float(best["price"])
                parts.append((None,f"The best-value defender on this board is {_speaking_name(best)}, at {ppm:.2f} projected points per million next gameweek."))
        if position in {"MID","FWD"} and pool:
            best = max(pool,key=lambda p:float(p["nextGwXpts"]))
            parts.append((None,f"{_speaking_name(best)} leads this group on next-gameweek projected points."
                          if sum(round(float(p["nextGwXpts"]),1)==round(float(best["nextGwXpts"]),1) for p in pool) == 1
                          else "There is no clear leader in this group on the rounded projections."))
    _, deadline = deadline_copy(board.get("deadlineUTC"))
    close = ("The biggest edge in this squad is balancing the next deadline with the longer fixture run. "
             "Projections are forecasts, not guaranteed returns. Check late team news before the deadline"
             + (f": {deadline}." if deadline else "."))
    close += (f" That is the Value Board squad for Gameweek {board['nextGameweek']}. "
              "The one move I would put above all others: wait for the final team news before committing a transfer. "
              "If this helped, hit like and leave your take in the comments.")
    close += " Follow Fantasy Premier League Vortex and turn on notifications"
    following = board["nextGameweek"] + 1
    if following <= 38:
        close += f", so you don't miss Gameweek {following}."
        close += " Next week, we break down who to buy, who to sell and who to hold, with the numbers behind every call."
    else:
        close += ", so you don't miss the next episode."
    close += " Good luck at the deadline, and see you next gameweek."
    parts.append((None, close))
    return parts


def compact_value_narration(board):
    """Keep all 15 spoken picks and their cues, with less connective copy."""
    from .day1_brief import deadline_copy

    starters = board["starters"]
    bench = board["bench"]
    captain = next(p for p in starters if p.get("captain"))
    vice = next(p for p in starters if p.get("viceCaptain"))
    horizon = int(board["forecastHorizonWeeks"])
    total = float(board["fiveGwXpts"])
    parts = [(None,
        f"Here’s how I’d line up the model squad for Gameweek {board['nextGameweek']}. "
        f"It costs {float(board['totalCost']):.1f} million and leaves {float(board['bank']):.1f} in the bank. "
        f"Across {horizon} weeks, it projects {total:.1f} points with captaincy, "
        f"{total/horizon:.1f} per week.")]
    for squad, status in ((starters, ""), (bench, "Bench: ")):
        for i, p in enumerate(squad):
            role = "Captain " if p["id"] == captain["id"] else (
                "Vice captain " if p["id"] == vice["id"] else "")
            prefix = status if i == 0 else ""
            parts.append((p["id"], f"{prefix}{role}{_speaking_name(p)}, {float(p['nextGwXpts']):.1f}."))
    _, deadline = deadline_copy(board.get("deadlineUTC"))
    close = "Those are projected points, not guaranteed returns. Check late team news"
    close += f" before the deadline: {deadline}." if deadline else " before the deadline."
    parts.append((None, close))
    return parts


def player_report_parts(reports):
    gw = reports["gameweek"]
    history = f"through Gameweek {reports['throughGameweek']}"
    if reports["provisional"]:
        history += ", using completed matches only. The latest numbers are provisional"
    intros = {
        "defcon": f"Looking for a defender who can earn points even when their club concedes? "
                  f"Here’s who hit the defensive contribution threshold most often {history}. "
                  "The target is ten qualifying actions for defenders and twelve for midfielders and forwards.",
        "xg": "For transfers, look at who’s getting the chances. These expected goals rates "
              "use players with five or more appearances and at least seventy-five minutes per match on average.",
        "xpts": f"For the Gameweek {gw} armband, start with this projected points shortlist. "
                "If you’re buying someone, look at the games after this one as well.",
    }
    for slide in reports["slides"]:
        key = slide["key"]
        players = slide["players"]
        parts = [(None, intros[key])]
        for index, player in enumerate(players):
            name, value, stats = _speaking_name(player), player["value"], player["details"]
            if key == "defcon":
                hits, apps = stats["defcon_threshold_hits"], stats["matches_played"]
                if index == 0:
                    line = f"{name} leads this sample. That’s {hits} threshold hits in {apps} appearances."
                else:
                    line = f"For {name}, it’s {hits} in {apps}. That gives you the sample behind the hit rate."
                    if index == 2:
                        line = f"{name} made it {hits} times in {apps} appearances. Check the minutes before you buy."
            elif key == "xg":
                if index == 0:
                    line = f"{name} leads at {value:.2f} expected goals per ninety."
                elif index == 1:
                    line = (f"{name} has a rate of {value:.2f} and has averaged "
                            f"{stats['average_minutes']:.0f} minutes per appearance.")
                else:
                    line = f"{name} is at {value:.2f}. For your squad, check the upcoming fixtures and likely minutes."
            elif index == 0:
                line = f"{name} leads the model at {value:.2f} points."
                if len(players) > 1:
                    runner_up = players[1]
                    margin = float(f"{value:.2f}") - float(f"{runner_up['value']:.2f}")
                    if margin > .001:
                        line += f" That’s {margin:.2f} ahead of {_speaking_name(runner_up)}."
                    else:
                        line += f" The rounded forecast is level with {_speaking_name(runner_up)}."
            elif index == 1:
                line = (f"{name} is next, with around {stats['expected_minutes']:.0f} minutes in the model. "
                        "If the picks are close, late team news can tip it.")
            else:
                line = (f"{name} is still in the conversation at {value:.2f} points. "
                        "If you already own a close option, a sideways move may be worth rolling.")
            parts.append((player["id"], line))
        yield key, parts


def value_narration_plan(board, make_parts):
    parts = make_parts(board)
    reports = board.get("playerReports")
    if not reports:
        return parts, {}
    parts.pop()
    boundaries = {}
    for key, beats in player_report_parts(reports):
        boundaries[key] = len(parts)
        parts.extend(beats)
    from .day1_brief import deadline_copy

    _, deadline = deadline_copy(board.get("deadlineUTC"))
    check = f" The deadline is {deadline}." if deadline else ""
    parts.append((None, "Before you lock in, check the armband, your first sub and the team news."
                       f"{check} Good luck this week."))
    return parts, boundaries


# Allow room for half a second of picture tail, frame rounding and muxing.
VALUE_BOARD_EXPORT_MARGIN = 1.0


async def fit_value_narration(board, work, scene_limit):
    if not math.isfinite(scene_limit) or scene_limit <= VALUE_BOARD_EXPORT_MARGIN:
        raise RuntimeError(f"No usable Scene 05 export allowance: {scene_limit:.1f}s")
    attempts = []
    modes = (("full", rewritten_value_narration), ("compact", compact_value_narration))
    if board.get("playerReports"):
        # Preserve all the report beats while keeping the squad read concise.
        modes = (("compact", compact_value_narration),)
    for mode, make_parts in modes:
        parts, boundaries = value_narration_plan(board, make_parts)
        if any(not line.strip() or re.search(r"\(xxx\)|\[MISSING DATA:", line, re.I)
               for _, line in parts):
            raise RuntimeError("Unresolved or empty Scene 05 narration")
        target = work / mode
        target.mkdir()
        audio, cues, seconds = await render_voice(parts, target)
        attempts.append(f"{mode}={seconds:.1f}s")
        print(f"[SCENE 05] {mode} narration: {seconds:.1f}s; export allowance: {scene_limit:.1f}s")
        if math.isfinite(seconds) and seconds > 0 and seconds + VALUE_BOARD_EXPORT_MARGIN < scene_limit:
            if boundaries:
                for slide in board["playerReports"]["slides"]:
                    start = boundaries[slide["key"]]
                    slide["start"] = cues[start]["start"]
                    slide["cues"] = cues[start + 1:start + 1 + len(slide["players"])]
            return audio, cues, seconds, mode
    raise RuntimeError(
        f"Scene 05 exceeds its {scene_limit:.1f}s export allowance ({', '.join(attempts)})"
    )


async def render_voice(parts, work):
    pieces, times, elapsed = [], [], 0.0
    for index, (player_id, text) in enumerate(parts):
        target = work / f"voice-{index:02d}.mp3"
        from .day1_hero_card import readout_cues
        voice = edge_tts.Communicate(text, voice=VOICE, boundary="WordBoundary", **PROFILE)
        words = []
        with target.open("wb") as stream:
            async for packet in voice.stream():
                if packet["type"] == "audio":
                    stream.write(packet["data"])
                elif packet["type"] == "WordBoundary":
                    words.append({"start":elapsed + packet["offset"] / 10_000_000, "text":packet["text"]})
        seconds = duration(target)
        pieces.append(target)
        times.append({"playerId": player_id, "start": round(elapsed, 3),
                      "end": round(elapsed + seconds, 3), "text": text,
                      "readouts":readout_cues(words, elapsed, elapsed+seconds)})
        elapsed += seconds
    playlist = work / "voices.txt"
    playlist.write_text("".join("file '" + p.as_posix().replace("'", "'\\''") + "'\n" for p in pieces))
    audio = work / "scene-5-narration.mp3"
    run("ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
        "-f", "concat", "-safe", "0", "-i", playlist, "-ar", "48000",
        "-c:a", "libmp3lame", "-q:a", "3", audio)
    total = duration(audio)
    if abs(total-elapsed) > max(0.4, 0.02 * elapsed):
        raise RuntimeError("Ryan narration concat timing drift exceeds safe tolerance")
    return audio, times, total


def _asset(session, source, destination):
    if not source:
        return None
    try:
        r = session.get(source, timeout=12)
        r.raise_for_status()
        if len(r.content) > 3_000_000 or not r.content:
            return None
        from io import BytesIO
        with Image.open(BytesIO(r.content)) as raw:
            pic = raw.convert("RGBA")
            if pic.width < 24 or pic.height < 24:
                return None
            pic = pic.crop(pic.getbbox())
            pic.thumbnail((512, 512), Image.Resampling.LANCZOS)
            pic.save(destination, format="PNG")
        return destination
    except (requests.RequestException, OSError, ValueError):
        return None


def local_assets(board, root):
    if root.name != "value-assets" or root.parent.name != "public":
        raise ValueError("Refusing to clean assets outside the Scene 05 public cache")
    if root.exists():
        shutil.rmtree(root)
    root.mkdir(parents=True, exist_ok=True)
    original = Path(os.environ.get("DAY1_LOGO_FILE", "/content/drive/MyDrive/elements/logo.png"))
    if not original.is_file():
        raise FileNotFoundError(f"Approved original FPL VORTEX logo missing: {original}")
    with Image.open(original) as img:
        img.convert("RGBA").save(root / "original-logo.png", format="PNG")
    league = original.with_name("pl.png")
    if not league.is_file():
        league = next(Path("/content/drive/MyDrive").rglob("pl.png"), league)
    if league.is_file():
        with Image.open(league) as img:
            rgba = img.convert("RGBA")
            if rgba.getchannel("A").getextrema()[0] < 255:
                alpha = rgba.getchannel("A")
                rgba = Image.new("RGBA", rgba.size, "white")
                rgba.putalpha(alpha)
            rgba.crop(rgba.getbbox()).save(root / "league-logo.png")
        board["leagueLogo"] = "value-assets/league-logo.png"

    with requests.Session() as session:
        report_players = [player for slide in board.get("playerReports", {}).get("slides", [])
                          for player in slide["players"]]
        for player in [*board["starters"], *board["bench"], *report_players]:
            portrait = root / f"player-{player['id']}.png"
            code = player.get("photoCode")
            base = "https://resources.premierleague.com"
            sources = [
                f"{base}/premierleague25/photos/players/500x500/{code}.png",
                f"{base}/premierleague25/photos/players/250x250/{code}.png",
                f"{base}/premierleague/photos/players/250x250/p{code}.png",
                f"{base}/premierleague/photos/players/110x140/p{code}.png",
            ] if code else []
            if player.get("portrait"):
                sources.append(player["portrait"])
            player["portrait"] = ("/value-assets/" + portrait.name if
                portrait.is_file() or any(_asset(session, source, portrait) for source in sources) else "")
            crest = root / f"club-{player['teamId']}.png"
            player["clubLogo"] = ("/value-assets/" + crest.name if
                crest.is_file() or _asset(session, player.get("clubLogo"), crest) else "")


def _check_previous_program(qa, review, board):
    expected = list(SCENE_KEYS[:-1])
    if qa.get("passed") is not True or qa.get("scene_keys") != expected:
        raise RuntimeError(f"Expected four verified original scenes before Scene 05, found {qa.get('scene_keys')}")
    actual_review_gw = int(review.get("gw") or 0)
    expected_review = int(os.environ.get("VORTEX_DAY1_REVIEW_GW", actual_review_gw))
    if actual_review_gw != expected_review or actual_review_gw != board["nextGameweek"] - 1:
        raise RuntimeError("Live FPL Scene 05 gameweek differs from original program review")
    if str(review.get("status") or "").upper() not in {"FINAL", "COMPLETE", "LIVE/PARTIAL"}:
        raise RuntimeError("Five-scene premium build requires a verified review status")
    if qa.get("external_media_integration", {}).get("applied"):
        raise RuntimeError("Scene 05 must be inserted before external background music integration")


def integrate(output_root, *, remotion_root, report_directory=None):
    root = Path(output_root)
    data = root / "DATA"
    mp4_dir = root / "MP4"
    mp3_dir = root / "MP3"
    qa_file = data / "final_video_qa.json"
    qa = json.loads(qa_file.read_text())
    review = json.loads((data / "gw_review_package.json").read_text())
    board = make_live_value_board(phase10_dir=data / "PHASE10_PLAYER_EXPECTED_POINTS",
                                  report_directory=report_directory)
    _check_previous_program(qa, review, board)
    originals = sorted(mp4_dir.glob("*COMBINED*.mp4"))
    audios = sorted(mp3_dir.glob("*COMBINED*.mp3"))
    if len(originals) != 1 or len(audios) != 1:
        raise RuntimeError("Missing or ambiguous current-run four-scene combined master")
    master = originals[0]
    selected = profile()
    width, height = selected.size
    fps = selected.fps
    verify_profile(master, selected)
    before_seconds = duration(master)
    with tempfile.TemporaryDirectory(prefix="vortex-scene5-") as staging:
        work = Path(staging)
        public = remotion_root / "public"
        assets = public / "value-assets"
        scene_limit = min(SCENE_LIMIT_SECONDS, DAY1_MAX_EXPORT_SECONDS - before_seconds)
        voice, cues, voice_duration, narration_mode = asyncio.run(
            fit_value_narration(board, work, scene_limit)
        )
        local_assets(board, assets)
        shutil.copy2(voice, assets / "scene-5-narration.mp3")
        reports = board.get("playerReports", {}).get("slides", [])
        value_end = reports[0]["start"] if reports else voice_duration
        board["narrationCues"] = [dict(playerId=c["playerId"], start=c["start"], end=c["end"],
                                      readouts=c.get("readouts", []))
                                 for c in cues if c["playerId"] is not None and c["start"] < value_end]
        props = {"board": board,
                 "durationInFrames": int(math.ceil((voice_duration + .5) * fps)), "fps": fps}
        props_path = work / "value-board-props.json"
        write_json(props_path, props)
        clip_1080 = work / "value-board-native.mp4"
        run("npx", "remotion", "render", "index.jsx", "ValueBoardStandalone",
            clip_1080, "--props", props_path, "--codec", "h264",
            "--scale", str(selected.remotion_scale), "--crf", str(selected.crf), cwd=remotion_root)
        clip = work / "value-board-profile.mp4"
        run("ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
            "-i", clip_1080, "-vf", f"scale={width}:{height}:flags=lanczos,setsar=1,fps={fps}",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", str(selected.crf),
            "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k",
            "-ar", "48000", "-movflags", "+faststart", clip)
        verify_profile(clip, selected)
        scene_duration = duration(clip)
        run("ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-ss", "1",
            "-i", clip, "-frames:v", "1", root / "SLIDE" / "scene05_value_board.png")
        for slide in reports:
            cue = slide["cues"][0]
            sample = (cue["start"] + cue["end"]) / 2
            still = root / "SLIDE" / f"scene05_{slide['key']}.png"
            run("ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
                "-ss", str(sample), "-i", clip, "-frames:v", "1", still)
        temporary = mp4_dir / (".five-scene-" + master.name)
        try:
            run("ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
                "-i", master, "-i", clip, "-filter_complex",
                f"[0:v]fps={fps},scale={width}:{height},setsar=1,format=yuv420p[v0];"
                f"[1:v]fps={fps},scale={width}:{height},setsar=1,format=yuv420p[v1];"
                "[0:a]aresample=48000,aformat=channel_layouts=stereo[a0];"
                "[1:a]aresample=48000,aformat=channel_layouts=stereo[a1];"
                "[v0][a0][v1][a1]concat=n=2:v=1:a=1[v][a]",
                "-map", "[v]", "-map", "[a]", "-r", str(fps), "-fps_mode", "cfr", "-c:v", "libx264",
                "-preset", "veryfast", "-crf", str(selected.crf), "-pix_fmt", "yuv420p",
                "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
                "-movflags", "+faststart", temporary)
            measured = duration(temporary)
            verify_profile(temporary, selected)
            if abs(measured - (before_seconds + scene_duration)) > .5:
                raise RuntimeError("Five-scene duration mismatch")
            # Perform video+audio decoding, not simply a file existence check.
            run("ffmpeg", "-hide_banner", "-loglevel", "error", "-sseof", "-1",
                "-i", temporary, "-t", "0.8", "-f", "null", "-")
            os.replace(temporary, master)
        finally:
            temporary.unlink(missing_ok=True)

        # Legacy generated MP3 is replaced by day1_media after it mixes the
        # complete five-scene program, never published separately before then.
        board["narrationCues"] = props["board"]["narrationCues"]
        write_json(data / "scene05_value_board.json", board)
        write_json(data / "scene05_narration.json", cues)
        append = {"key": "04_value_board", "scene": "THE VALUE BOARD",
                  "duration": scene_duration, "start_seconds": before_seconds}
        qa.setdefault("sections", []).append(append)
        qa["scene_keys"].append("04_value_board")
        qa.setdefault("scene_order", []).append("THE VALUE BOARD")
        qa["scene_count"] = len(qa["scene_keys"])
        qa["expected_duration"] = measured
        qa["final_duration"] = measured
        qa["duration_delta"] = 0.0
        qa["scene05_verified"] = {
            "source": board["dataOrigin"], "market_snapshot_utc": board["marketSnapshotUTC"],
            "gw": board["nextGameweek"], "squad": 15, "start_xi": 11,
            "bench": 4, "budget": board["totalCost"],
            "video_seconds": scene_duration, "narration_seconds": voice_duration,
            "narration_mode": narration_mode,
            "generation_method": board["method"],
            "frame_size": [width, height], "fps": fps, "render_profile": selected.name,
            "sha256": hashlib.sha256(master.read_bytes()).hexdigest(),
        }
        if reports:
            edition = board["playerReports"]
            qa["scene05_verified"]["player_reports"] = {
                "history": edition["history"], "provisional": edition["provisional"],
                "completed_fixtures": edition["fixtureCount"],
                "observation_sha256": edition["archiveSha256"],
                "forecast_sha256": edition["forecastSha256"],
                "slides": [{"key": slide["key"], "start_seconds": slide["start"],
                            "still": f"scene05_{slide['key']}.png"} for slide in reports],
            }
        write_json(qa_file, qa)
        print(f"[SCENE 05] PASS: GW{board['nextGameweek']}, £{board['totalCost']:.1f}m, 15 players, {measured:.2f}s combined")
        return qa["scene05_verified"]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-root", default="/content/drive/MyDrive/FPL_VORTEX/FIRST VIDEO")
    parser.add_argument("--remotion-root", default="tools/day1-broadcast")
    parser.add_argument("--player-reports", type=Path)
    args = parser.parse_args()
    integrate(args.output_root, remotion_root=Path(args.remotion_root).resolve(),
              report_directory=args.player_reports)


if __name__ == "__main__":
    main()
