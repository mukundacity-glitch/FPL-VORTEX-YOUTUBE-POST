"""Use the canonical consumer with compatibility for documented unused sidecars."""
import argparse
import gzip
import tempfile
from datetime import datetime, timezone
import importlib.util
import io
import json
import os
import sys
import zipfile
from pathlib import Path

# Published by live-math-forecast.yml, not inputs to these report calculations.
SIDECARS = {'scenarios.json', 'validated_snapshot.json'}


def core_artifact(raw, *, max_file, max_total):
    """Drop only named sidecars after original archive-wide safety checks.

    The unchanged canonical extractor still checks every retained path, and its
    forecast/receipt/metric validators still verify all calculation inputs.
    """
    with zipfile.ZipFile(io.BytesIO(raw)) as source:
        infos = source.infolist()
        names = [i.filename for i in infos]
        if len(set(names)) != len(names) or sum(i.file_size for i in infos) > max_total:
            raise ValueError('Duplicate or oversized artifact members')
        for info in infos:
            if info.file_size > max_file or (info.external_attr >> 16) & 0o170000 == 0o120000:
                raise ValueError('Oversized or symbolic-link artifact member')
        if not SIDECARS.intersection(names):
            return raw
        filtered = io.BytesIO()
        with zipfile.ZipFile(filtered, 'w', zipfile.ZIP_DEFLATED) as destination:
            for info in infos:
                if info.filename not in SIDECARS:
                    destination.writestr(info, source.read(info))
        return filtered.getvalue()


def fetch_full(consumer, output, token):
    sys.path.insert(0, str(consumer.resolve()))
    spec = importlib.util.spec_from_file_location('vortex_canonical_consumer', consumer/'current.py')
    reader = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(reader)

    def download(ident, secret):
        return core_artifact(reader.artifact_zip(ident, secret),
                             max_file=reader.MAX_FILE, max_total=reader.MAX_TOTAL)

    return reader.fetch_current(output, token=token, download=download)


def official_context():
    from vortex.day1_preflight import fetch_json
    return fetch_json("/bootstrap-static/"), fetch_json("/fixtures/")


def stage_metrics(directory, output, boot, fixtures, now):
    """Read only a published, provenance-verified metrics edition.

    These editorial reports consume team/player forecasts, not wildcard,
    lineup, or transfer decision products. Preserve the original canonical
    JSON and receipt bytes; never invent missing data or promote a draft.
    """
    from vortex.day1_master_xpts import (MAX_FORECAST_BYTES, canonical_view,
                                        verify_master_checkout)
    from xg_reports.analysis import load_edition, stamp

    receipt_raw = (directory / "receipt.json").read_bytes()
    receipt = json.loads(receipt_raw)
    publication = verify_master_checkout(directory, receipt)
    with gzip.open(directory / "current-predictions.json.gz", "rb") as source:
        raw = source.read(MAX_FORECAST_BYTES + 1)
    event = min((e for e in boot["events"] if not e.get("finished")
                 and stamp(e["deadline_time"]) > now),
                key=lambda e: stamp(e["deadline_time"]), default=None)
    if event is None:
        raise ValueError("No official upcoming gameweek")
    canonical_view(raw, receipt, boot, fixtures, event["id"], now=now)
    output.mkdir()
    (output / "current-predictions.json").write_bytes(raw)
    (output / "receipt.json").write_bytes(receipt_raw)
    # Execute the exact downstream gate before expensive rendering.
    _, verified = load_edition(output, boot, fixtures, now)
    print("Verified current metrics-only export: GW", verified["start_gameweek"],
          "publication", publication, flush=True)
    return verified


def fetch(consumer, output, token):
    """Prefer verified current metrics; full package remains an independent fallback."""
    from xg_reports.analysis import load_edition
    consumer, output = Path(consumer), Path(output)
    if output.exists() or output.is_symlink():
        raise ValueError("Choose a new output directory")
    boot, fixtures = official_context()
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".xg-verified-", dir=output.parent) as temp:
        root = Path(temp)
        metrics = consumer.parent / "exports" / "metrics_current"
        stage = root / "metrics"
        receipt = None
        if (metrics / "receipt.json").is_file() and (metrics / "current-predictions.json.gz").is_file():
            try:
                receipt = stage_metrics(metrics, stage, boot, fixtures, datetime.now(timezone.utc))
            except (ValueError, KeyError, TypeError, OSError, EOFError) as exc:
                # The fallback is independent and must still be current; never
                # return a retained stale edition or combine two forecasts.
                print("Current metrics export rejected:", type(exc).__name__, flush=True)
        if receipt is None:
            stage = root / "full"
            receipt = fetch_full(consumer, stage, token)
            load_edition(stage, boot, fixtures, datetime.now(timezone.utc))
            print("Verified current full forecast package", flush=True)
        if output.exists() or output.is_symlink():
            raise ValueError("Output appeared during validation")
        stage.rename(output)
        return receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__,
        epilog='Example: python -m xg_reports.current_edition --consumer _forecast_consumer/consumer --output current-edition')
    parser.add_argument('--consumer', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    token = os.getenv('FPL_DATA_READ_TOKEN')
    if not token:
        parser.error('FPL_DATA_READ_TOKEN is required for the canonical consumer')
    receipt = fetch(args.consumer, args.output, token)
    print(json.dumps({k: receipt[k] for k in ('season', 'start_gameweek', 'calculated_at', 'forecast_sha256')}))


if __name__ == '__main__':
    main()
