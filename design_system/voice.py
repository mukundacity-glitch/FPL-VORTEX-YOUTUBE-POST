"""Pinned WC-FH profiles; return only provider-supported TTS controls."""
from __future__ import annotations
import json
from .theme import ROOT, _blob_hash

def voice_config() -> dict:
    raw = (ROOT / "voice_profiles.json").read_bytes()
    pin = json.loads((ROOT / "source_lock.json").read_text(encoding="utf-8"))
    if _blob_hash(raw) != pin["voice_profiles_git_blob_sha"]:
        raise ValueError("WC-FH profile checksum mismatch")
    return json.loads(raw)

def voice_profile(profile_id: str) -> tuple[str, dict[str, str]]:
    config = voice_config()
    profile = config["profiles"][profile_id]
    return config["voice_id"], {key: profile[key] for key in ("rate", "pitch", "volume")}

def wc_fh_scene_profile(visual_type: str) -> tuple[str, dict[str, str]]:
    config = voice_config()
    selection = config["selection"]
    profile = selection["selected_profile"] if visual_type in selection["production_scene_visual_types"] else selection["default_profile"]
    return voice_profile(profile)
