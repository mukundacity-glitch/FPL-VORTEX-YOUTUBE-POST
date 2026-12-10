"""Strict time admission. No reconstruction from current bootstrap."""
from datetime import datetime
import hashlib
import json
from pathlib import Path

def instant(value):
    t = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if t.tzinfo is None or t.utcoffset() is None:
        raise ValueError("Timestamp must include timezone")
    return t

def load_as_of(directory: Path, deadline: str, *, match_target=False):
    cutoff = instant(deadline)
    eligible = []
    wrong_target = False
    for path in sorted(directory.glob("*.json")):
        item = json.loads(path.read_text())
        observed = instant(item["observed_at"])
        effective = instant(item["effective_at"])
        if observed >= cutoff or effective >= cutoff:
            continue
        if item["evidence_class"] not in ("original", "point_in_time"):
            continue
        if effective > observed:
            raise ValueError("Evidence becomes effective after observation")
        payload = json.dumps(item["payload"], sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
        if hashlib.sha256(payload).hexdigest() != item["sha256"]:
            raise ValueError("Point-in-time payload checksum mismatch")
        target = item["payload"].get("target_deadline")
        if match_target and target is not None and instant(target) != cutoff:
            wrong_target = True
            continue
        eligible.append((observed, payload, item))
    if not eligible:
        if wrong_target:
            raise ValueError("Evidence targets a different benchmark deadline")
        raise ValueError("No eligible pre-deadline evidence")
    latest = max(row[0] for row in eligible)
    finalists = [row for row in eligible if row[0] == latest]
    if len({(row[1], instant(row[2]["effective_at"]), row[2]["evidence_class"]) for row in finalists}) != 1:
        raise ValueError("Conflicting point-in-time evidence at the same observation time")
    return finalists[0][2]
