"""Stage only the scheduled broadcast pair and the existing social caption contract."""
import argparse
import json
import math
import shutil
from pathlib import Path


def number(value):
    if type(value) not in (int, float) or not math.isfinite(value) or value < 0:
        raise ValueError("Invalid broadcast timing")
    return value


def text(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("Missing broadcast caption field")
    return value


def stage(root: Path, stage_dir: Path, gw: int) -> None:
    root = root.resolve()
    if not 1 <= gw <= 38:
        raise ValueError("Invalid source round")
    deliveries = json.loads((root / "delivery_manifest.json").read_text())
    chips = {"free_hit_auto": "Free Hit", "wildcard_auto": "Wildcard"}
    if set(deliveries) != set(chips):
        raise ValueError("Expected one automatic Final per chip")
    stage_dir.mkdir(exist_ok=False)
    reports = stage_dir / "reports" / "analysis"
    reports.mkdir(parents=True)
    for key, label in chips.items():
        row = deliveries[key]
        if row["mode"] != "Final" or row["gameweek"] != gw:
            raise ValueError("Expected a Final for the scheduled round")
        src = Path(row["final_mp4"]).resolve(strict=True)
        parent = root / "mp4" / key / "final"
        expected = f"{label} Combined Final GW{gw}.mp4"
        if src.parent != parent or src.name not in {expected, f"{label} Combined Final GW{gw:02}.mp4"} or not src.is_file() or not src.stat().st_size:
            raise ValueError("Invalid broadcast master")
        dest = stage_dir / "mp4" / key / "final"
        dest.mkdir(parents=True)
        shutil.copyfile(src, dest / expected)
        audit = json.loads((root / "analysis" / f"{key}_media_audit.json").read_text())
        public_audit = {k: number(audit[k]) for k in ("opening_duration", "total_duration")}
        scenes = json.loads((root / "analysis" / f"{key}_scene_manifest.json").read_text())
        if len(scenes) != 4 or any(s["gameweek"] != gw for s in scenes):
            raise ValueError("Expected four scenes for the scheduled round")
        public_scenes = []
        for scene in scenes:
            cues = [{"segment_id": text(c["segment_id"]), "start": number(c["start"]), "end": number(c["end"]),
                     "narration_text": text(c["narration_text"])} for c in scene["narration_timeline"]]
            if not cues:
                raise ValueError("Missing measured broadcast captions")
            public_scenes.append(dict(gameweek=gw, visual_type=text(scene["visual_type"]),
                                      start_seconds=number(scene["start_seconds"]), narration_timeline=cues))
        for suffix, value in (("media_audit", public_audit), ("scene_manifest", public_scenes)):
            (reports / f"{key}_{suffix}.json").write_text(json.dumps(value), encoding="utf-8")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("root", type=Path)
    p.add_argument("stage", type=Path)
    p.add_argument("gameweek", type=int)
    args = p.parse_args()
    stage(args.root, args.stage, args.gameweek)
