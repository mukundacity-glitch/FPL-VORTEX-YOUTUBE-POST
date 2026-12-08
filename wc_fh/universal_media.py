"""Production WC/FH media audit. Opt-in until native-render QA is complete."""
from __future__ import annotations
import json
from pathlib import Path
from design_system.media_qa import measure, sha256, write_receipt
from design_system.voice import wc_fh_scene_profile, voice_config


def inside(root: Path, value: str) -> Path:
    path = Path(value).resolve()
    if not path.is_relative_to(root) or not path.is_file():
        raise ValueError("Missing or non-isolated production artifact")
    return path


def audit_delivery(root: Path, manifest: dict) -> None:
    root = root.resolve()
    source = json.loads((root / "source.json").read_text(encoding="utf-8"))
    cfg = voice_config()
    if source["notebook_sha256"] != cfg["notebook_sha256"]:
        raise ValueError("Unreviewed production notebook revision")
    for key, delivery in manifest.items():
        scenes_path = root / "analysis" / f"{key}_scene_manifest.json"
        scenes = json.loads(scenes_path.read_text(encoding="utf-8"))
        clips = delivery["individual_mp4s"]
        if len(scenes) != 4 or len(clips) != len(scenes):
            raise ValueError("Four matching scenes and clips required")
        receipts = []
        for scene, clip in zip(scenes, clips):
            _, expected = wc_fh_scene_profile(scene["visual_type"])
            timing = scene["timing"]
            if timing.get("voice_profile") != expected:
                raise ValueError("Scene voice profile differs from pinned WC-FH settings")
            path = inside(root, clip)
            if inside(root, scene["media_file"]) != path:
                raise ValueError("Scene clip identity mismatch")
            receipts.append(dict(scene_id=scene["scene_id"], visual_type=scene["visual_type"],
                                 voice_profile=expected, media=measure(path)))
        final = measure(inside(root, delivery["final_mp4"]))
        audit = json.loads((root / "analysis" / f"{key}_media_audit.json").read_text(encoding="utf-8"))
        if audit.get("background_music_volume") != 0.08:
            raise ValueError("Required 8 percent delivery music gain not recorded")
        write_receipt(root / "analysis" / f"{key}_universal_media_qa.json",
                      dict(notebook_sha256=source["notebook_sha256"], scene_manifest_sha256=sha256(scenes_path),
                           final=final, scenes=receipts, background_music_volume=0.08,
                           scope="Media integrity and configured voice parity; not perceptual speech or combined cue alignment"))


def verify_receipt(root: Path, key: str, video: Path) -> None:
    receipt = json.loads((root / "analysis" / f"{key}_universal_media_qa.json").read_text(encoding="utf-8"))
    if not receipt["final"]["decode_ok"] or not receipt["final"]["final_profile"]:
        raise ValueError("Final media QA did not pass")
    if receipt["final"]["sha256"] != sha256(video):
        raise ValueError("Final media changed after QA")
    if receipt["scene_manifest_sha256"] != sha256(root / "analysis" / f"{key}_scene_manifest.json"):
        raise ValueError("Scene manifest changed after QA")
