"""Validate actual render receipts before emitting a manifest. No synthetic timings."""
from __future__ import annotations
import json
import math
from pathlib import Path
from .theme import ROOT, _blob_hash, load_tokens

def validate_manifest(manifest: dict) -> None:
    from jsonschema import Draft202012Validator
    raw = (ROOT / "scene_manifest.schema.json").read_bytes()
    pin = json.loads((ROOT / "source_lock.json").read_text())
    if _blob_hash(raw) != pin["schema_git_blob_sha"]:
        raise ValueError("Scene schema checksum mismatch")
    Draft202012Validator(json.loads(raw)).validate(manifest)
    cfg = json.loads((ROOT / "voice_profiles.json").read_text())
    rate = manifest["audio_sample_rate_hz"]
    total = manifest["audio_total_samples"]
    profiles = manifest["voice_profiles"]
    for name, profile in profiles.items():
        expected = cfg["profiles"].get(name)
        if not expected or any(profile[k] != expected[k] for k in ("rate", "pitch", "volume")):
            raise ValueError("WC-FH voice profile mismatch")
        if (profile["voice_id"] != cfg["voice_id"] or profile["provider"] != cfg["provider"]
            or profile["source_commit"] != cfg["source_commit"] or profile["notebook_sha256"] != cfg["notebook_sha256"]):
            raise ValueError("WC-FH voice provenance mismatch")
    end = 0
    ids = set()
    for s in manifest["scenes"]:
        start, stop = s["start_sample"], s["end_sample"]
        if s["scene_id"] in ids or start < end or stop <= start or stop > total:
            raise ValueError("Duplicate, overlapping or invalid scene bounds")
        ids.add(s["scene_id"])
        if s["snapshot_id"] != manifest["snapshot_id"] or s["voice_profile_id"] not in profiles:
            raise ValueError("Scene snapshot or voice reference mismatch")
        for key, sample in (("start_sec", start), ("end_sec", stop)):
            if not math.isfinite(s[key]) or abs(s[key] - sample/rate) > .5/rate:
                raise ValueError("Scene time must match measured sample offsets")
        for metric in s["bound_metrics"]:
            value, low, high = (metric[k] for k in ("value", "minimum", "maximum"))
            if not all(map(math.isfinite, (value, low, high))) or not low <= value <= high:
                raise ValueError("Out-of-domain metric")
            if metric["unit"] == "probability" and not 0 <= low <= high <= 1:
                raise ValueError("Probability domain must be within [0, 1]")
            if metric["unit"] == "fdr" and not 1 <= low <= high <= 5:
                raise ValueError("FDR domain must be within [1, 5]")
        for h in s["highlight_targets"]:
            if not start <= h["start_sample"] < h["end_sample"] <= stop:
                raise ValueError("Highlight outside scene")
        end = stop

def write_manifest(path: Path, manifest: dict) -> None:
    validate_manifest(manifest)
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    pending = path.with_suffix(path.suffix + ".pending")
    pending.write_text(json.dumps(manifest, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    pending.replace(path)
