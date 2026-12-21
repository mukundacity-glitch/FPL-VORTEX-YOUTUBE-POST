"""Immutable local shadow export. No production pointer or external publishing."""
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile
from ..contracts.validation import validate

_DIGEST = re.compile(r"[0-9a-f]{64}")


def _canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def _sha(raw):
    return hashlib.sha256(raw).hexdigest()


def _write(path, raw):
    with path.open("xb") as handle:
        handle.write(raw)
        handle.flush()
        os.fsync(handle.fileno())


def verify_shadow(directory):
    """Return checksum-verified snapshot; reject unexpected or incomplete exports."""
    directory = Path(directory)
    if not _DIGEST.fullmatch(directory.name):
        raise ValueError("Invalid shadow directory identity")
    names = {"master_forecast.json", "sha256.txt", "manifest.json"}
    if not directory.is_dir() or directory.is_symlink():
        raise ValueError("Missing or unsafe shadow directory")
    if {p.name for p in directory.iterdir()} != names:
        raise ValueError("Incomplete or unexpected shadow contents")
    if any(not (directory / n).is_file() or (directory / n).is_symlink() for n in names):
        raise ValueError("Unsafe shadow file")
    raw = (directory / "master_forecast.json").read_bytes()
    digest = _sha(raw)
    if digest != directory.name or (directory / "sha256.txt").read_bytes() != (digest + "\n").encode():
        raise ValueError("Shadow snapshot checksum mismatch")
    snapshot = json.loads(raw)
    if _canonical(snapshot) != raw:
        raise ValueError("Noncanonical shadow snapshot")
    expected = {"schema_version": 1, "mode": "shadow_only", "production_release_enabled": False,
                "snapshot_id": snapshot["snapshot_id"], "model_version": snapshot["model_version"],
                "season": snapshot["season"], "gameweek": snapshot["gameweek"],
                "files": {"master_forecast.json": digest}}
    if (directory / "manifest.json").read_bytes() != _canonical(expected):
        raise ValueError("Shadow manifest mismatch")
    return snapshot


def export_shadow(snapshot, schema, root: Path):
    """Validate, stage on the same filesystem, then commit one immutable directory.

    Repeated identical exports verify existing bytes rather than overwriting them.
    An interrupted or invalid run cannot expose a partially written digest path.
    """
    validate(snapshot, schema)
    raw = _canonical(snapshot)
    digest = _sha(raw)
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    directory = root / digest
    manifest = {"schema_version": 1, "mode": "shadow_only", "production_release_enabled": False,
                "snapshot_id": snapshot["snapshot_id"], "model_version": snapshot["model_version"],
                "season": snapshot["season"], "gameweek": snapshot["gameweek"],
                "files": {"master_forecast.json": digest}}
    if directory.exists() or directory.is_symlink():
        verify_shadow(directory)
        return directory
    with tempfile.TemporaryDirectory(prefix=".staging-", dir=root) as temporary:
        staged = Path(temporary) / digest
        staged.mkdir()
        _write(staged / "master_forecast.json", raw)
        _write(staged / "sha256.txt", (digest + "\n").encode())
        _write(staged / "manifest.json", _canonical(manifest))
        verify_shadow(staged)
        try:
            staged.rename(directory)
        except OSError:
            # Another writer may have committed the same digest first.
            if not directory.exists():
                raise
            verify_shadow(directory)
    verify_shadow(directory)
    return directory
