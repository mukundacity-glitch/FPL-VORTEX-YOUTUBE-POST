"""Private Day 2 render entrypoint; no voice-provider or publishing calls."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile

from day2 import data, expert_shortlist, private_narration, private_preview


def _read(file):
    return json.loads(file.read_text(encoding="utf-8"))


def _hash(file):
    with file.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _require_fresh_directory(path):
    if path.exists() or path.is_symlink():
        raise ValueError("Use a new output directory to prevent mixing private runs")
    path.parent.mkdir(parents=True, exist_ok=True)


def prepare(revision, roster, calls, out):
    _require_fresh_directory(out)
    with tempfile.TemporaryDirectory(dir=out.parent, prefix=".day2-prepare-") as name:
        work = Path(name) / "prepared"
        hub, review = work / "hub", work / "review"
        data.run(hub, revision)
        subprocess.run(
            [sys.executable, "-m", "day2.expert_shortlist", "--input", str(hub),
             "--roster", str(roster), "--calls", str(calls), "--out", str(review)],
            check=True,
        )
        manifest, _ = private_preview.load_verified(hub)
        brief = _read(review / "editorial-brief.json")
        plan = private_narration.cue_plan(brief, manifest)
        expert_shortlist.write_json(review / "ryan-cue-plan.json", plan)
        (review / "day2-narration.private.md").write_text(
            private_narration.combined_script(plan), encoding="utf-8",
        )
        work.rename(out)
    return plan["gameweek"], len(plan["cues"])


def verified_voices(plan, audio):
    receipt = _read(audio / "ryan-audio-receipt.json")
    if receipt["profile"] != plan["speech_profile"] or len(receipt["files"]) != len(plan["cues"]):
        raise ValueError("Ryan receipt does not belong to this run")
    voices = []
    for cue, take in zip(plan["cues"], receipt["files"], strict=True):
        name = cue["audio_file"]
        if Path(name).name != name or take["file"] != name or take["text_sha256"] != cue["text_sha256"]:
            raise ValueError("Ryan receipt does not match the exact dialogue and scene order")
        lufs, peak = float(take["integrated_lufs"]), float(take["true_peak_dbtp"])
        if (type(take["words"]) is not int or take["words"] < 1
                or not math.isfinite(lufs) or not math.isfinite(peak)
                or abs(lufs - private_narration.TARGET_LUFS) > 1
                or peak > private_narration.PEAK_DBTP + .1):
            raise ValueError("Ryan receipt does not pass audio quality checks")
        voice = audio / name
        if voice.is_symlink() or _hash(voice) != take["sha256"]:
            raise ValueError("Ryan audio checksum mismatch")
        voices.append(voice)
    return voices


def _verify_video(video):
    streams = json.loads(subprocess.check_output([
        "ffprobe", "-v", "error", "-show_streams", "-of", "json", str(video),
    ]))["streams"]
    if len(streams) != 2:
        raise ValueError("Expected one video and one narration stream")
    v, a = streams
    if (v["codec_name"], v["width"], v["height"], v["r_frame_rate"]) != ("h264", 3840, 2160, "30/1"):
        raise ValueError("Expected native 4K at 30 fps")
    if (a["codec_name"], a["sample_rate"], a["channels"]) != ("aac", "48000", 2):
        raise ValueError("Expected stereo AAC narration")
    duration = float(v["duration"])
    if not math.isfinite(duration) or duration <= 0 or not math.isfinite(float(a["duration"])) or abs(float(a["duration"]) - duration) > .1:
        raise ValueError("Audio and video duration mismatch")
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-xerror", "-threads", "4", "-i",
                    str(video), "-map", "0:v", "-map", "0:a", "-f", "null", "-"], check=True)
    return {"width": v["width"], "height": v["height"], "fps": 30,
            "frames": int(v["nb_frames"]), "duration_seconds": duration, "sha256": _hash(video)}


def render(prepared, audio, assets, out):
    _require_fresh_directory(out)
    root, review = prepared / "hub", prepared / "review"
    manifest, edition = private_preview.load_verified(root)
    brief = _read(review / "editorial-brief.json")
    plan = private_narration.cue_plan(brief, manifest)
    if plan != _read(review / "ryan-cue-plan.json"):
        raise ValueError("Prepared narration changed; generate a new review")
    voices = verified_voices(plan, audio)
    selected = private_preview.selected_players(brief, manifest)
    profiles = private_preview.build_player_evidence(root, manifest, [pid for pid, _ in selected])
    cards = private_preview.card_models(manifest, edition, profiles, selected)
    with tempfile.TemporaryDirectory(dir=out.parent, prefix=".day2-render-") as name:
        work = Path(name) / "review"
        work.mkdir()
        video = work / f"FPL-Vortex-Day-2-GW{plan['gameweek']}-Private-4K.mp4"
        private_preview.render(private_preview.BroadcastCard(assets), cards, voices, video)
        verified = _verify_video(video)
        expert_shortlist.write_json(work / "private-render-receipt.json", {
            **verified, "kind": "day2_private_render", "draft_only": True,
            "can_publish": False, "gameweek": plan["gameweek"], "hub_revision": manifest["hub_revision"],
            "audio_profile": plan["speech_profile"], "scenes": len(cards),
            "production_blockers": ["approved_v6", "verified_private_upload"],
        })
        work.rename(out)
    return len(cards)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    sub = cli.add_subparsers(dest="mode", required=True)
    a = sub.add_parser("prepare")
    a.add_argument("--hub-revision", required=True)
    for key in ("roster", "calls", "out"):
        a.add_argument("--" + key, type=Path, required=True)
    b = sub.add_parser("render")
    for key in ("prepared", "audio", "assets", "out"):
        b.add_argument("--" + key, type=Path, required=True)
    args = cli.parse_args()
    try:
        if args.mode == "prepare":
            gw, count = prepare(args.hub_revision, args.roster, args.calls, args.out)
            print(f"Prepared GW{gw}: {count} private narration cues")
        else:
            count = render(args.prepared, args.audio, args.assets, args.out)
            print(f"Verified {count} narrated scenes; private render only, nothing uploaded")
    except (OSError, ValueError, KeyError, TypeError, RuntimeError, subprocess.CalledProcessError) as cause:
        cli.exit(1, f"Day 2 private run stopped: {cause}\n")


if __name__ == "__main__":
    main()
