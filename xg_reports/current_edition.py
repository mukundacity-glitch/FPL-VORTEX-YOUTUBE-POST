"""Use the canonical consumer with compatibility for documented unused sidecars."""
import argparse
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


def fetch(consumer, output, token):
    sys.path.insert(0, str(consumer.resolve()))
    spec = importlib.util.spec_from_file_location('vortex_canonical_consumer', consumer/'current.py')
    reader = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(reader)

    def download(ident, secret):
        return core_artifact(reader.artifact_zip(ident, secret),
                             max_file=reader.MAX_FILE, max_total=reader.MAX_TOTAL)

    return reader.fetch_current(output, token=token, download=download)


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
