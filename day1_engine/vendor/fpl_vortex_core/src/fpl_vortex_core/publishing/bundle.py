"""Versioned JSON/Parquet bundles for offline shadow evaluation only."""

import json
import os
import tempfile
from pathlib import Path

from ..contracts.validation import validate
from .snapshot import _DIGEST, _canonical, _sha, _write

TABLES = (
    "sources", "fixtures", "actual_fixtures", "actual_player_fixtures",
    "team_fixture_forecasts", "player_fixture_forecasts",
    "player_gameweek_forecasts", "player_horizon_forecasts",
    "team_horizon_forecasts", "table_artifacts",
)
SNAPSHOT = "master_forecast.json"
MANIFEST = "manifest.json"
FILES = (SNAPSHOT, *(f"{name}.parquet" for name in TABLES))


def _arrow_type(spec, schema, pa):
    if "$ref" in spec:
        prefix = "#/$defs/"
        ref = spec["$ref"]
        if not ref.startswith(prefix) or ref[len(prefix):] not in schema["$defs"]:
            raise ValueError("Unsupported Parquet schema reference")
        return _arrow_type(schema["$defs"][ref[len(prefix):]], schema, pa)
    if "anyOf" in spec:
        alternatives = [option for option in spec["anyOf"] if option.get("type") != "null"]
        if len(alternatives) != 1 or len(spec["anyOf"]) != 2:
            raise ValueError("Unsupported Parquet schema union")
        return _arrow_type(alternatives[0], schema, pa)
    kind = spec.get("type")
    if kind is None and spec.get("enum") and all(isinstance(x, str) for x in spec["enum"]):
        kind = "string"
    scalars = {"integer": pa.int64, "number": pa.float64, "string": pa.string, "boolean": pa.bool_}
    if kind in scalars:
        return scalars[kind]()
    if kind == "array":
        return pa.list_(_arrow_type(spec["items"], schema, pa))
    if kind == "object" and spec.get("additionalProperties") is False:
        return pa.struct([pa.field(key, _arrow_type(value, schema, pa))
                          for key, value in sorted(spec["properties"].items())])
    raise ValueError(f"Unsupported Parquet schema type: {kind}")


def _table(snapshot, schema, name, pa, digest):
    fields = _arrow_type(schema["properties"][name]["items"], schema, pa)
    table_schema = pa.schema(list(fields), metadata={
        b"vortex_table": name.encode(),
        b"snapshot_id": snapshot["snapshot_id"].encode(),
        b"snapshot_sha256": digest.encode(),
    })
    table = pa.Table.from_pylist(snapshot[name], schema=table_schema)
    if table.to_pylist() != snapshot[name]:
        raise ValueError(f"Parquet representation loses values: {name}")
    return table


def _manifest(snapshot, schema, digest, files):
    return {
        "bundle_version": 1,
        "mode": "shadow_only",
        "production_release_enabled": False,
        "snapshot_id": snapshot["snapshot_id"],
        "snapshot_sha256": digest,
        "schema_sha256": _sha(_canonical(schema)),
        "files": files,
    }


def _content(directory, name):
    path = directory / name
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"Unsafe bundle file: {name}")
    return path.read_bytes()


def verify_bundle(directory, schema):
    """Validate every checksum and compare decoded Parquet data with canonical JSON."""
    import pyarrow as pa
    import pyarrow.parquet as pq

    directory = Path(directory)
    digest = directory.name
    if not _DIGEST.fullmatch(digest) or directory.is_symlink() or not directory.is_dir():
        raise ValueError("Unsafe bundle directory")
    if {p.name for p in directory.iterdir()} != {*FILES, MANIFEST}:
        raise ValueError("Incomplete or unexpected bundle contents")
    json_bytes = _content(directory, SNAPSHOT)
    if _sha(json_bytes) != digest:
        raise ValueError("Snapshot checksum mismatch")
    snapshot = json.loads(json_bytes)
    if _canonical(snapshot) != json_bytes:
        raise ValueError("Snapshot is not canonical JSON")
    validate(snapshot, schema)

    manifest_bytes = _content(directory, MANIFEST)
    manifest = json.loads(manifest_bytes)
    recorded = manifest.get("files", {}) if isinstance(manifest, dict) else {}
    if (not isinstance(recorded, dict) or set(recorded) != set(FILES)
            or recorded[SNAPSHOT] != {"sha256": digest, "format": "json"}
            or manifest_bytes != _canonical(_manifest(snapshot, schema, digest, recorded))):
        raise ValueError("Bundle manifest mismatch")
    for name in TABLES:
        filename = f"{name}.parquet"
        raw = _content(directory, filename)
        expected_entry = {"sha256": _sha(raw), "format": "parquet", "rows": len(snapshot[name])}
        if _canonical(recorded[filename]) != _canonical(expected_entry):
            raise ValueError(f"Parquet checksum or row-count mismatch: {name}")
        # These are small, bounded shadow tables. A single-threaded decode
        # avoids native worker teardown racing short-lived verification CLIs.
        reader = pq.ParquetFile(pa.BufferReader(raw))
        try:
            actual = reader.read(use_threads=False)
        finally:
            reader.close()
        expected = _table(snapshot, schema, name, pa, digest)
        if not actual.equals(expected, check_metadata=True):
            raise ValueError(f"Parquet values or schema differ from canonical JSON: {name}")
    return snapshot


def export_bundle(snapshot, schema, root):
    """Stage a fully verified bundle, then atomically rename it. No latest pointer."""
    import pyarrow as pa
    import pyarrow.parquet as pq

    validate(snapshot, schema)
    raw = _canonical(snapshot)
    digest = _sha(raw)
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    if root.is_symlink() or not root.is_dir():
        raise ValueError("Unsafe bundle root")
    directory = root / digest
    if directory.exists() or directory.is_symlink():
        verify_bundle(directory, schema)
        return directory
    with tempfile.TemporaryDirectory(dir=root, prefix=".bundle-") as stage:
        staged = Path(stage) / digest
        staged.mkdir()
        _write(staged / SNAPSHOT, raw)
        files = {SNAPSHOT: {"sha256": digest, "format": "json"}}
        for name in TABLES:
            filename = f"{name}.parquet"
            table = _table(snapshot, schema, name, pa, digest)
            with (staged / filename).open("xb") as handle:
                pq.write_table(table, handle, compression="zstd", use_compliant_nested_type=False)
                handle.flush()
                os.fsync(handle.fileno())
            files[filename] = {"sha256": _sha((staged / filename).read_bytes()),
                               "format": "parquet", "rows": len(table)}
        _write(staged / MANIFEST, _canonical(_manifest(snapshot, schema, digest, files)))
        verify_bundle(staged, schema)
        try:
            staged.rename(directory)
        except OSError:
            if not directory.exists():
                raise
        verify_bundle(directory, schema)
    return directory
