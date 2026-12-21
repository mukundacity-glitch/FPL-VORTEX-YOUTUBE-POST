"""Order audited editorial cues for the private 4K renderer. Never publishes."""
from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import math
from pathlib import Path
import re
import subprocess
import tempfile

from day2.expert_shortlist import SECTIONS, write_json
from day2.private_preview import load_verified, selected_players
from day2.voice import PROFILE, VOICE, speak_delivery

EDGE_VERSION = "7.3.1"
TARGET_LUFS, PEAK_DBTP, LRA = -18.0, -1.5, 7.0


def cue_plan(brief, manifest):
    expected = selected_players(brief, manifest)
    if not expected:
        raise ValueError("No reviewed cards or narration to stage")
    cues = []
    for section in SECTIONS:
        for row in brief["sections"].get(section, []):
            beats = row.get("draft_narration", [])
            if not beats or any(not b.get("subheading") or not b.get("spoken", "").strip() for b in beats):
                raise ValueError(f"Missing {section} narration for canonical ID {row['player_id']}")
            speech = "\n".join(speak_delivery(b["spoken"]) for b in beats)
            n = len(cues)+1
            cues.append({"scene":n, "section":section, "player_id":row["player_id"], "player":row["name"],
                         "data_status":"observations_only", "beats":beats, "speech":speech,
                         "audio_file":f"{n:02d}-{section}-{row['player_id']}-ryan.wav",
                         "text_sha256":hashlib.sha256(speech.encode()).hexdigest()})
    if [(c["player_id"],c["section"].upper()) for c in cues] != expected:
        raise ValueError("Player-card sequence does not match narration sequence")
    return {"kind":"day2_private_ryan_plan","draft_only":True, "can_publish":False,
            "season":brief["season"], "gameweek":brief["gameweek"], "hub_revision":brief["hub_revision"],
            "speech_profile":{"voice":VOICE, **PROFILE,"lufs":TARGET_LUFS,"dbtp":PEAK_DBTP},"cues":cues}


def combined_script(plan):
    chunks=[f"# FPL Vortex · GW{plan['gameweek']} · Private narration draft","",
            "Observed evidence. Approved V6 verdicts and upload are not enabled.",""]
    for cue in plan["cues"]:
        chunks += [f"## {cue['scene']}. {cue['section'].upper()} · {cue['player']}",""]
        for beat in cue["beats"]:
            chunks += [f"### {beat['subheading']}","",beat["spoken"],""]
    return "\n".join(chunks)+"\n"


async def render_speech(edge, text, target):
    if edge.__version__ != EDGE_VERSION:
        raise ValueError("Use the production-pinned Edge speech library")
    words, previous, byte_count = 0, -1, 0
    with target.open("wb") as stream:
        async for part in edge.Communicate(text,voice=VOICE,**PROFILE,boundary="WordBoundary",
                                           connect_timeout=10,receive_timeout=20).stream():
            if part["type"]=="audio":
                stream.write(part["data"])
                byte_count += len(part["data"])
            elif part["type"]=="WordBoundary":
                offset = int(part["offset"])
                if offset < 0 or offset < previous or int(part["duration"]) <= 0:
                    raise ValueError("Invalid Ryan word-boundary timing")
                previous, words = offset, words+1
    if not words or not byte_count:
        raise ValueError("Ryan did not return valid audio and word timings")
    return words


def measure_audio(path):
    pre="aformat=sample_rates=48000:channel_layouts=stereo"
    result=subprocess.run(["ffmpeg","-hide_banner","-v","info","-i",str(path),"-vn","-af",
        f"{pre},loudnorm=I={TARGET_LUFS}:TP={PEAK_DBTP}:LRA={LRA}:print_format=json","-f","null","-"],
        check=True,capture_output=True,text=True)
    blocks=re.findall(r'\{\s*"input_i"[^}]+\}',result.stderr)
    if not blocks:
        raise ValueError("Missing loudness evidence")
    result=json.loads(blocks[-1])
    if not all(math.isfinite(float(result[k])) for k in ("input_i","input_tp","input_lra","input_thresh","target_offset")):
        raise ValueError("Non-finite measured speech loudness")
    return result


def normalize_audio(src, output):
    first=measure_audio(src)
    eq=f"aformat=sample_rates=48000:channel_layouts=stereo,loudnorm=I={TARGET_LUFS}:TP={PEAK_DBTP}:LRA={LRA}"
    for target, source in (("I","input_i"),("TP","input_tp"),("LRA","input_lra"),("thresh","input_thresh")):
        eq+=f":measured_{target}={float(first[source])}"
    eq+=f":offset={float(first['target_offset'])}:linear=true"
    subprocess.run(["ffmpeg","-hide_banner","-v","error","-y","-i",str(src),"-af",eq,
                    "-ar","48000","-ac","2","-c:a","pcm_s16le",str(output)],check=True)
    final=measure_audio(output)
    lufs, peak=float(final["input_i"]),float(final["input_tp"])
    if abs(lufs-TARGET_LUFS)>1.0 or peak>PEAK_DBTP+.1:
        raise ValueError("Ryan narration failed the production loudness/peak target")
    return {"integrated_lufs":lufs,"true_peak_dbtp":peak}


async def synthesize(plan, directory):
    import edge_tts
    with tempfile.TemporaryDirectory(prefix="ryan-",dir=directory) as name:
        folder=Path(name)
        receipts=[]
        for cue in plan["cues"]:
            raw=folder/f"{cue['scene']:02d}.mp3"
            audio=folder/cue["audio_file"]
            words=await render_speech(edge_tts,cue["speech"],raw)
            mix=normalize_audio(raw,audio)
            receipts.append({"file":cue["audio_file"],"words":words,**mix,
                             "sha256":hashlib.sha256(audio.read_bytes()).hexdigest(),
                             "text_sha256":cue["text_sha256"]})
        for cue in plan["cues"]:
            (folder/cue["audio_file"]).replace(directory/cue["audio_file"])
    write_json(directory/"ryan-audio-receipt.json",{"profile":plan["speech_profile"],"files":receipts})


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--brief",type=Path,required=True)
    cli.add_argument("--input",type=Path,required=True)
    cli.add_argument("--out",type=Path,required=True)
    cli.add_argument("--synthesize",action="store_true")
    a=cli.parse_args()
    try:
        manifest,_=load_verified(a.input)
        plan=cue_plan(json.loads(a.brief.read_text(encoding="utf-8")),manifest)
        a.out.mkdir(parents=True,exist_ok=True)
        write_json(a.out/"ryan-cue-plan.json",plan)
        (a.out/"day2-narration.private.md").write_text(combined_script(plan),encoding="utf-8")
        if a.synthesize:
            (a.out/"ryan-audio-receipt.json").unlink(missing_ok=True)
            try:
                asyncio.run(synthesize(plan,a.out))
            except Exception as exc:
                status=getattr(exc,"status",None)
                cli.exit(1,f"Ryan audio blocked ({type(exc).__name__}{f' HTTP {status}' if status else ''}); "
                           "no audio receipt or substitute voice. The private scripts remain available.\n")
    except (OSError,ValueError,KeyError,TypeError) as exc:
        cli.exit(1,f"Private narration refused: {exc}\n")
    print(f"Prepared {len(plan['cues'])} ordered private Ryan narration cues.")


if __name__=="__main__":
    main()
