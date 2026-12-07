"""Read-only contract for the canonical MY-FPL-DATA Phase 12 model export.

No forecast calculation, model replacement, release override, or publication.
Legacy notebook FDR is kept explicitly distinct from authoritative fpl_fdr.
"""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .snapshot import canonical, digest, instant, rows

SOURCE_REPO = "mukundacity-glitch/FPL-VORTEX-YOUTUBE-POST"
FILES = {"manifest.json", "player_gameweek_forecast.json", "team_fdr.json"}
TABLES = {"player_gameweek": "player_gameweek_forecast.json",
          "legacy_notebook_team_fdr": "team_fdr.json"}


@dataclass(frozen=True)
class ModelExport:
    _data: bytes

    @property
    def metadata(self):
        return json.loads(self._data)["manifest"]

    @property
    def receipt(self):
        return json.loads(self._data)["receipt"]

    def table(self, name):
        if name not in TABLES:
            raise ValueError("Unknown canonical model table")
        return json.loads(self._data)["tables"][name]

    @property
    def actionable(self):
        flags = self.metadata["production_flags"]
        return (flags["phase7_validation_evidence_ready"] is True
                and flags["phase10_decision_release_ready"] is True
                and flags["phase11_actionable"] is True)

    def require_current(self, *, season, gameweek, now=None, max_age=timedelta(hours=24)):
        now = now or datetime.now(timezone.utc)
        meta = self.metadata
        forecast = instant(meta["forecast_timestamp"])
        deadline = instant(meta["deadline_time"])
        if now.tzinfo is None or max_age <= timedelta(0):
            raise ValueError("Invalid model freshness policy")
        if (meta["season"] != season or meta["gameweek"] != gameweek
                or not timedelta(0) <= now - forecast <= max_age or now >= deadline):
            raise ValueError("Historical, stale or mismatched model forecast")
        return self


def load_model_export(directory):
    """Load the exact three-file producer export and its independent byte receipt.

    The original package SHA covers the manifest, not all output bytes; verify
    each exported file against the producer receipt as well. Preserve nulls,
    model versions, source and research-only release flags without re-scoring.
    """
    root = Path(directory)
    receipt = json.loads((root / "producer_receipt.json").read_bytes())
    if receipt.get("source_repo") != SOURCE_REPO:
        raise ValueError("Unexpected canonical model producer")
    for field in ("commit", "source_blob"):
        if not isinstance(receipt.get(field), str) or not re.fullmatch(r"[0-9a-f]{40}", receipt[field]):
            raise ValueError("Invalid model source identity")
    hashes = receipt.get("sha256")
    if not isinstance(hashes, dict) or set(hashes) != FILES:
        raise ValueError("Incomplete model export receipt")
    values = {}
    for name in sorted(FILES):
        raw = (root / name).read_bytes()
        if hashlib.sha256(raw).hexdigest() != hashes[name]:
            raise ValueError("Model export checksum mismatch")
        values[name] = json.loads(raw)
    meta = values["manifest.json"]
    if (meta.get("schema_version") != 12 or meta.get("immutable_forecast_package") is not True
            or meta.get("is_pre_deadline") is not True):
        raise ValueError("Unsupported model manifest")
    unsigned = dict(meta)
    package = unsigned.pop("package_sha256", None)
    if digest(unsigned) != package:
        raise ValueError("Model manifest checksum mismatch")
    if (meta["snapshot_id"] != receipt["snapshot_id"]
            or meta["forecast_timestamp"] != receipt["forecast_timestamp"]
            or meta["production_flags"] != receipt["production_flags"]):
        raise ValueError("Model receipt identity mismatch")
    if (type(meta.get("gameweek")) is not int or not 1 <= meta["gameweek"] <= 38
            or not isinstance(meta.get("season"), str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}", meta["season"])
            or instant(meta["forecast_timestamp"]) >= instant(meta["deadline_time"])):
        raise ValueError("Invalid season, gameweek or forecast deadline")
    for field in ("phase10", "phase11"):
        if not isinstance(meta.get("phase_versions", {}).get(field), str) or not meta["phase_versions"][field]:
            raise ValueError("Missing original mathematical model version")
    flags = meta["production_flags"]
    for flag in ("phase7_validation_evidence_ready", "phase10_decision_release_ready", "phase11_actionable"):
        if type(flags.get(flag)) is not bool:
            raise ValueError("Missing or invalid original release flag")
    contents = meta.get("contents")
    if not isinstance(contents, list) or not set(TABLES.values()).issubset(contents):
        raise ValueError("Missing model table declaration")
    tables = {}
    for key, name in TABLES.items():
        table = rows(values[name], key)
        seen = set()
        for row in table:
            if type(row.get("gameweek")) is not int or not 1 <= row["gameweek"] <= 38:
                raise ValueError("Invalid model row gameweek")
            if key == "player_gameweek":
                identity = (row.get("player_id"), row["gameweek"])
                required_ids = (row.get("player_id"), row.get("team_id"))
                if (row["gameweek"] != meta["gameweek"]
                        or not {"gameweek_expected_points", "expected_minutes"}.issubset(row)):
                    raise ValueError("Player forecast gameweek or fields mismatch")
            else:
                identity = (row.get("fixture_id"),)
                required_ids = (row.get("fixture_id"), row.get("home_team_id"), row.get("away_team_id"))
                if (row.get("home_team_id") == row.get("away_team_id")
                        or not {"attack_fdr_home", "attack_fdr_away", "defence_fdr_home", "defence_fdr_away"}.issubset(row)):
                    raise ValueError("Legacy FDR row mismatch")
            if any(type(v) is not int or v <= 0 for v in required_ids) or identity in seen:
                raise ValueError("Invalid or duplicate model row identity")
            seen.add(identity)
        tables[key] = table
    return ModelExport(canonical({"manifest": meta, "receipt": receipt, "tables": tables}))
