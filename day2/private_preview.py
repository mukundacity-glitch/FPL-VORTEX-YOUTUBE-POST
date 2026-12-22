"""Native 4K visual proof from settled MY-FPL-DATA observations. No publisher."""
from __future__ import annotations

import argparse
from contextlib import nullcontext
import shutil
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import subprocess
import tempfile

from PIL import Image

from day2.data import MAX_AGE, get

from day2.broadcast_card import BroadcastCard, FPS, HEIGHT, WIDTH
from day2.buy_evidence import build_player_evidence, complete_sum, metric


def load_verified(root):
    manifest = json.loads((root / "data_manifest.json").read_text())
    now = datetime.now(timezone.utc)
    for field in ("generated_at", "source_snapshot_at"):
        made = datetime.fromisoformat(manifest[field].replace("Z", "+00:00"))
        if made.utcoffset() is None or not 0 <= (now-made).total_seconds() <= MAX_AGE:
            raise ValueError(f"Staged {field} is stale, future-dated or missing a timezone")
    if datetime.fromisoformat(manifest["target_deadline"]) <= now:
        raise ValueError("Staged data no longer targets an upcoming deadline")
    if manifest["embedded_forecast_admitted"] is not False:
        raise ValueError("This preview cannot present unapproved forecast values")
    result = {}
    for name in ("bootstrap", "fixtures", "history"):
        raw = (root / f"{name}.json").read_bytes()
        if hashlib.sha256(raw).hexdigest() != manifest["files"][name]:
            raise ValueError(f"Staged {name} does not match the verified manifest")
        result[name] = json.loads(raw)
    return manifest, result


def series(history, player_id, field):
    """Preserve absent players/metrics, real zeroes, and official GW totals."""
    values = []
    for key in sorted(history, key=int):
        row = next((p for p in history[key] if p["id"] == player_id), {})
        value = row.get("stats", {}).get(field)
        if value is None:
            values.append((int(key), None))
        else:
            number = float(value)
            if not math.isfinite(number):
                raise ValueError(f"Non-finite {field} for player {player_id}, GW{key}")
            values.append((int(key), number))
    return values


def recent_appearances(history, fixtures, player_id, field):
    """Select the last five settled appearances without trimming hub history."""
    fixture_by_id = {fixture["id"]: fixture for fixture in fixtures}
    matches = {}
    for key, players in history.items():
        gw = int(key)
        player = next((p for p in players if p["id"] == player_id), None)
        if player is None:
            continue
        appearances = []
        for entry in player.get("explain", []):
            stats = {stat["identifier"]: stat["value"] for stat in entry["stats"]}
            minutes = stats.get("minutes", 0)
            if not minutes:
                continue
            fid = entry["fixture"]
            fixture = fixture_by_id.get(fid)
            if (fixture is None or fixture["event"] != gw or fid in matches
                    or any(prior[0] == fid for prior in appearances)
                    or not (fixture["finished"] or fixture["finished_provisional"])
                    or minutes < 0):
                raise ValueError(f"Invalid historical appearance: player {player_id}, fixture {fid}")
            kickoff = datetime.fromisoformat(fixture["kickoff_time"].replace("Z", "+00:00"))
            if kickoff.utcoffset() is None:
                raise ValueError(f"Missing kickoff timezone for fixture {fid}")
            appearances.append((fid, kickoff, minutes, stats))
        weekly = player["stats"]
        if sum(item[2] for item in appearances) != weekly["minutes"]:
            raise ValueError(f"Historical fixture minutes do not reconcile for player {player_id}, GW{gw}")
        for fid, kickoff, _, stats in appearances:
            value = stats.get(field)
            # The observed GW total belongs to this match only if the player
            # appeared in exactly one fixture. Never split a double by guessing.
            if value is None and len(appearances) == 1:
                value = weekly.get(field)
            if value is not None:
                value = float(value)
                if not math.isfinite(value) or value < 0:
                    raise ValueError(f"Invalid {field} for player {player_id}, fixture {fid}")
            matches[fid] = (kickoff, gw, fid, value)
    return [(gw, fid, value) for _, gw, fid, value in sorted(matches.values())[-5:]]


def appearance_subtitle(name, matches):
    count = len(matches)
    return f"{name}  /  LAST FIVE APPEARANCES" if count == 5 else (
        f"{name}  /  {count} COMPLETED {'APPEARANCE' if count == 1 else 'APPEARANCES'}"
    )


def fixture_rows(fixtures, teams, team_id, target):
    entries = []
    for gw in range(target, min(target + 5, 39)):
        candidates = sorted((f for f in fixtures if f["event"] == gw and
                             team_id in (f["team_h"], f["team_a"])),
                            key=lambda f: (f["kickoff_time"] or "", f["id"]))
        labels = []
        for fixture in candidates:
            home = fixture["team_h"] == team_id
            other = fixture["team_a"] if home else fixture["team_h"]
            labels.append(f"{teams[other]['short_name']} {'H' if home else 'A'}")
        entries.append((gw, labels))
    return entries


def fetch_identities(scenes, assets):
    """Use the Day 2 resolver's official 500px endpoint and canonical player/team codes."""
    assets.mkdir(parents=True, exist_ok=True)
    sources = {}
    for scene in scenes:
        p, t = scene["player"]["code"], scene["club"]["code"]
        sources[scene["portrait"]] = (
            f"https://resources.premierleague.com/premierleague25/photos/players/500x500/{p}.png", 500)
        sources[scene["crest"]] = (
            f"https://resources.premierleague.com/premierleague25/badges/{t}.png", 256)
    receipt = {}
    for filename, (url, minimum) in sources.items():
        import io
        payload = get(url, tries=2)
        with Image.open(io.BytesIO(payload)) as img:
            if img.format != "PNG" or min(img.size) < minimum:
                raise ValueError(f"Invalid identity asset: {filename}")
            img.verify()
        (assets / filename).write_bytes(payload)
        receipt[filename] = {"url": url, "sha256": hashlib.sha256(payload).hexdigest()}
    (assets / "identity_sources.json").write_text(json.dumps(receipt, indent=2))


def cmd(*args):
    return subprocess.check_output(list(map(str,args)),text=True)


def selected_players(brief, manifest):
    if (brief.get("kind") != "day2_editorial_brief" or brief.get("draft_only") is not True
            or brief.get("can_publish") is not False or brief.get("forecast_ready") is not False
            or brief.get("season") != manifest["season"]
            or brief.get("gameweek") != manifest["next_gameweek"]
            or brief.get("hub_revision") != manifest["hub_revision"]):
        raise ValueError("Editorial brief does not match this private MY-FPL-DATA edition")
    return [(row["player_id"], section.upper()) for section in ("buy", "hold", "sell", "avoid")
            for row in brief["sections"].get(section, [])]


def archived_fixture_difficulty(fixture, club_id):
    """A published, archived FPL difficulty is not an xPts or V6 forecast."""
    if club_id == fixture["team_h"]:
        side = "team_h_difficulty"
    elif club_id == fixture["team_a"]:
        side = "team_a_difficulty"
    else:
        raise ValueError("Fixture difficulty bound to the wrong club")
    value = fixture.get(side)
    return value if type(value) is int and 1 <= value <= 5 else None


def card_models(manifest, data, profiles, players_and_categories):
    players = {p["id"]: p for p in data["bootstrap"]["elements"]}
    teams = {t["id"]: t for t in data["bootstrap"]["teams"]}
    fixture_index = {f["id"]: f for f in data["fixtures"]}
    pos = {p["id"]: p.get("singular_name", p["singular_name_short"])
           for p in data["bootstrap"]["element_types"]}
    team_codes = {t["name"]: t["short_name"] for t in teams.values()}
    last_gw = manifest["finished_gameweeks"][-1]
    history = data["history"]
    cards = []
    for pid, category in players_and_categories:
        row, profile = players[pid], profiles[pid]
        club = teams[row["team"]]
        s = dict(profile["settled_totals"])
        weekly = [p for week in history.values() for p in week if p["id"] == pid]
        s["appearances"] = sum(1 for p in weekly for ex in p.get("explain", [])
                               if any(x["identifier"]=="minutes" and x.get("value",0)>0 for x in ex["stats"]))
        s["bonus"] = complete_sum(metric(p["stats"].get("bonus")) for p in weekly)
        s["expected_assists"] = complete_sum(metric(p["stats"].get("expected_assists")) for p in weekly)
        s["points_per_match"] = (s["total_points"]/s["appearances"]
                                 if s.get("total_points") is not None and s["appearances"] else None)
        week_row = next((p["stats"] for p in history[str(last_gw)] if p["id"]==pid), {})
        latest = {k:metric(week_row.get(k)) for k in ("total_points","minutes","goals_scored","assists",
                                                    "bonus","expected_goals","expected_assists")}
        transfers = None
        arrived, departed = row.get("transfers_in_event"), row.get("transfers_out_event")
        if type(arrived) is int and type(departed) is int and min(arrived,departed)>=0:
            transfers = {"in": arrived, "out": departed}
        upcoming = [{"gameweek":gw["gameweek"],"matches":[
            {**f,"opponent_short":team_codes[f["opponent"]],
             "fpl_fdr": archived_fixture_difficulty(fixture_index[f["fixture_id"]], row["team"])}
            for f in gw["matches"]
        ]} for gw in profile["upcoming_by_gameweek"]]
        cards.append({"player":row, "club":club, "category":category,
                      "display_name": row.get("web_name") or profile["name"], "club_name": club["name"],
                      "position_name":pos[row["element_type"]], "price_m":profile["price_m"],
                      "ownership_pct":profile["ownership_pct"],"season_stats":s,
                      "settled_week":latest, "settled_gameweek":last_gw,
                      "recent_matches":profile["last_appearances"], "upcoming":upcoming,
                      "transfers":transfers, "season":manifest["season"],
                      "next_gameweek":manifest["next_gameweek"],
                      "portrait":f"player-{row['code']}.png", "crest":f"crest-{club['code']}.png"})
    return cards


AUDIO_RATE = 48000

def _write_scene_pcm(voice, frame_count, sink):
    """Write exactly one video scene of PCM, without per-scene AAC priming."""
    samples = frame_count * AUDIO_RATE // FPS
    result = subprocess.run(
        ["ffmpeg", "-nostdin", "-v", "error", "-xerror", "-i", str(voice),
         "-map", "0:a:0", "-ar", str(AUDIO_RATE), "-ac", "2",
         "-af", f"aresample={AUDIO_RATE},apad,atrim=end_sample={samples},asetpts=N/SR/TB",
         "-c:a", "pcm_s16le", "-f", "s16le", "-"],
        capture_output=True, check=True,
    )
    if len(result.stdout) != samples * 4:
        raise RuntimeError("Decoded narration does not match the exact video scene duration")
    sink.write(result.stdout)


def render(art, scenes, voices, output, seconds=7, receipts=None, outro_seconds=0, checkpoint=None):
    output.parent.mkdir(parents=True,exist_ok=True)
    if not scenes or (voices and len(voices) != len(scenes)):
        raise ValueError("Supply at least one card and one existing narration file per card, or omit audio")
    if AUDIO_RATE % FPS:
        raise ValueError("Video frame rate must align to the audio sample clock")
    animate_frames = round(2.4*FPS)
    # A checkpoint directory is private to one immutable episode.
    # Reuse only clips bound to exact data, source, assets, audio and frame count.
    if checkpoint:
        checkpoint=Path(checkpoint); checkpoint.mkdir(parents=True,exist_ok=True)
    context=nullcontext(str(checkpoint)) if checkpoint else tempfile.TemporaryDirectory(prefix="day2-",dir=output.parent)
    with context as tmp:
        folder=Path(tmp)
        entries=[]
        audio = folder / "continuous.s16le"
        with audio.open("wb") as pcm:
            for i,scene in enumerate(scenes):
                voice=voices[i] if voices else None
                if voice:
                    duration=float(cmd("ffprobe","-v","error","-show_entries","format=duration",
                                       "-of","default=nw=1:nk=1",voice))
                    if not 2<=duration<=90:
                        raise ValueError(f"Unexpected narration duration for card {i+1}: {duration}")
                    frames=math.ceil((duration+.5)*FPS) + (round(outro_seconds*FPS) if i==len(scenes)-1 else 0)
                    _write_scene_pcm(voice, frames, pcm)
                else:
                    frames=round(seconds*FPS)
                if frames < animate_frames:
                    raise ValueError("Scene is shorter than the required card animation")
                target=folder/f"{i}.mp4"
                receipt=folder/f"{i}.checkpoint.json"
                asset_receipt=art.assets/"identity_sources.json"
                identity = hashlib.sha256(json.dumps({
                    "scene":scene,"frames":frames,"voice":hashlib.sha256(Path(voice).read_bytes()).hexdigest() if voice else None,
                    "cues":receipts[i]["cues"] if receipts else [],
                    "renderer":hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                    "art":hashlib.sha256(Path(__file__).with_name("broadcast_card.py").read_bytes()).hexdigest(),
                    "assets":hashlib.sha256(asset_receipt.read_bytes()).hexdigest() if asset_receipt.exists() else None
                },sort_keys=True).encode()).hexdigest()
                if checkpoint and target.is_file() and receipt.is_file():
                    saved=json.loads(receipt.read_text())
                    if saved=={"key":identity,"sha256":hashlib.sha256(target.read_bytes()).hexdigest()}:
                        count=int(cmd("ffprobe","-v","error","-select_streams","v:0","-show_entries","stream=nb_frames","-of","csv=p=0",target))
                        if count==frames:
                            entries.append(f"file '{target.name}'\nduration {frames/FPS:.9f}")
                            print(f"Card {i+1}/{len(scenes)} verified checkpoint",flush=True)
                            continue
                target.unlink(missing_ok=True);receipt.unlink(missing_ok=True)
                partial=target.with_suffix(".pending.mp4")
                panel_bounds={"portrait":(67,318,1613,1230),"chart":(2730,318,1044,800),"season":(1740,318,950,1206),"fixtures":(1740,1567,2034,425)}
                filters=[f"tpad=stop_mode=clone:stop={frames-animate_frames}", "format=yuv420p"]
                for cue in (receipts[i]["cues"] if receipts else []):
                    x,y,w,h=panel_bounds[cue["panel"]]
                    a=max(cue["start"],2.4);b=cue["end"]
                    if b>a:
                        filters.append(f"drawbox=x={x}:y={y}:w={w}:h={h}:color=0xF5C542:t=9:enable='between(t,{a:.4f},{b:.4f})'")

                cue_chart=next((x["start"] for x in receipts[i]["cues"] if x["panel"]=="chart"), None) if receipts else None
                if cue_chart is None:
                    cue_chart=0
                start_chart=min(max(animate_frames, round(cue_chart*FPS)), frames-animate_frames) if cue_chart>2.4 else 0
                if start_chart:
                    # The latest form bars grow as Ryan reads the first recent-stat line,
                    # not at an arbitrary fixed time. Holds use actual frame counts.
                    frame_dir=folder/f"frames-{i}"; shutil.rmtree(frame_dir,ignore_errors=True); frame_dir.mkdir()
                    items=[]
                    for f in range(animate_frames):
                        path=frame_dir/f"{f:04d}.png"
                        art.draw(scene,f/FPS,chart_time=.38).save(path,compress_level=1)
                        items.append((path,1))
                    if start_chart>animate_frames:
                        items[-1]=(items[-1][0],1+start_chart-animate_frames)
                    for f in range(animate_frames):
                        path=frame_dir/f"{animate_frames+f:04d}.png"
                        art.draw(scene,3.,chart_time=.38+f/FPS).save(path,compress_level=1)
                        items.append((path,1))
                    if frames>start_chart+animate_frames:
                        items[-1]=(items[-1][0],1+frames-start_chart-animate_frames)
                    manifest=folder/f"{i}-images.ffconcat"
                    lines=["ffconcat version 1.0"]
                    for path,count in items:
                        lines += [f"file '{path.relative_to(folder)}'","option framerate 30",f"duration {count/FPS:.9f}"]
                    lines += [f"file '{items[-1][0].relative_to(folder)}'","option framerate 30"]
                    manifest.write_text("\n".join(lines)+"\n")
                    filters[0]="fps=30"
                    args=["ffmpeg","-hide_banner","-loglevel","error","-y","-f","concat","-safe","0","-i",str(manifest),
                          "-map","0:v:0","-an","-vf",",".join(filters),"-frames:v",str(frames),
                          "-c:v","libx264","-threads","4","-preset","veryfast","-crf","18","-video_track_timescale","90000",str(partial)]
                    subprocess.run(args,check=True)
                    shutil.rmtree(frame_dir)
                else:
                    args=["ffmpeg","-hide_banner","-loglevel","error","-y","-f","rawvideo","-pix_fmt","rgb24",
                          "-s",f"{WIDTH}x{HEIGHT}","-r",str(FPS),"-i","pipe:0","-map","0:v:0","-an",
                          "-vf",",".join(filters),"-frames:v",str(frames),"-c:v","libx264","-threads","4","-preset","veryfast",
                          "-crf","18","-video_track_timescale","90000",str(partial)]
                    with subprocess.Popen(args,stdin=subprocess.PIPE) as process:
                        assert process.stdin is not None
                        for frame in range(animate_frames):
                            process.stdin.write(art.draw(scene,frame/FPS).tobytes())
                        process.stdin.close()
                        if process.wait():
                            raise RuntimeError(f"FFmpeg failed for card {i+1}")
                count=int(cmd("ffprobe","-v","error","-select_streams","v:0","-show_entries","stream=nb_frames","-of","csv=p=0",partial))
                if count!=frames:
                    raise ValueError(f"Card {i+1} encoded {count} frames, expected {frames}")
                partial.replace(target)
                if checkpoint:
                    pending_receipt=receipt.with_suffix(".tmp")
                    pending_receipt.write_text(json.dumps({"key":identity,"sha256":hashlib.sha256(target.read_bytes()).hexdigest()}))
                    pending_receipt.replace(receipt)
                entries.append(f"file '{target.name}'\nduration {frames/FPS:.9f}")
                print(f"Card {i+1}/{len(scenes)} rendered and counted",flush=True)
        concat=folder/"clips.txt"
        concat.write_text("\n".join(entries)+"\n",encoding="utf-8")
        pending=folder/"verified.mp4"
        args=["ffmpeg","-hide_banner","-loglevel","error","-y","-f","concat","-safe","1","-i",str(concat)]
        if voices:
            args+=["-f","s16le","-ar",str(AUDIO_RATE),"-ac","2","-i",str(audio),
                   "-map","0:v:0","-map","1:a:0","-c:v","copy","-c:a","aac","-b:a","192k"]
        else:
            args+=["-map","0:v:0","-c:v","copy"]
        subprocess.run([*args,"-video_track_timescale","90000","-movflags","+faststart",str(pending)],check=True)
        pending.replace(output)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--input",type=Path,required=True)
    p.add_argument("--assets",type=Path,required=True)
    select = p.add_mutually_exclusive_group(required=True)
    select.add_argument("--brief",type=Path)
    select.add_argument("--player-id",type=int,action="append",help="Select one or more IDs for private visual QA")
    p.add_argument("--voices",type=Path,nargs="+",default=[])
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--still",type=Path,help="Optional full UHD still of first card")
    p.add_argument("--fetch-identities",action="store_true")
    a=p.parse_args()
    m,d=load_verified(a.input)
    selected=selected_players(json.loads(a.brief.read_text(encoding="utf-8")),m) if a.brief else [
        (pid,"PLAYER REVIEW") for pid in a.player_id]
    if not selected:
        p.error("No reviewed players are available for this edition.")
    evidence=build_player_evidence(a.input,m,[pid for pid,_ in selected])
    cards=card_models(m,d,evidence,selected)
    if a.fetch_identities:
        fetch_identities(cards,a.assets)
    art=BroadcastCard(a.assets)
    if a.still:
        a.still.parent.mkdir(parents=True,exist_ok=True)
        art.draw(cards[0],3).save(a.still)
    render(art,cards,a.voices,a.output.resolve())
