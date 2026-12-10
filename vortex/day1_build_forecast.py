"""Build Day 1 xPts, xMins, FDR and the £101m Value Board locally."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path

from fpl_vortex_core.benchmark.fdr_cycle import canonical
from fpl_vortex_core.publishing.day1_standalone import run_live_pipeline


def build(root, provider_root, destination, engine_commit, run_id):
    doc = run_live_pipeline(root, provider_root)
    raw = canonical(doc)
    meta = doc["metadata"]
    fields = ("season", "start_gameweek", "through_gameweek", "calculated_at",
              "target_deadline", "provider_commit", "selected_math")
    receipt = {key: meta[key] for key in fields}
    receipt.update(schema_version=1, scope="day1_local_validated",
                   engine_commit=engine_commit, run_id=str(run_id),
                   source_sha256=meta["official_source_sha256"], forecast_sha256=sha256(raw).hexdigest(),
                   rows={key: len(rows) for key, rows in doc["tables"].items()})
    destination.mkdir(mode=0o700, parents=True, exist_ok=False)
    (destination / "current-predictions.json").write_bytes(raw)
    (destination / "receipt.json").write_text(json.dumps(receipt, indent=2, sort_keys=True)+"\n")
    print(f"Day 1 local forecast GW{meta['start_gameweek']}–38: {receipt['rows']}. SHA-256: {receipt['forecast_sha256']}")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path, default=Path("."))
    p.add_argument("--provider-root", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    a = p.parse_args()
    build(a.root, a.provider_root, a.output, os.environ["GITHUB_SHA"], os.environ["GITHUB_RUN_ID"])
