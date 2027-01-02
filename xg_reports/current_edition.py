"""Use the canonical consumer with compatibility for documented unused sidecars."""
import argparse
import base64
import gzip
import tempfile
from datetime import datetime, timezone
import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import time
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
    from xg_reports.analysis import load_edition

    receipt_raw = (directory / "receipt.json").read_bytes()
    receipt = json.loads(receipt_raw)
    publication = verify_master_checkout(directory, receipt)
    with gzip.open(directory / "current-predictions.json.gz", "rb") as source:
        raw = source.read(MAX_FORECAST_BYTES + 1)
    if len(raw) > MAX_FORECAST_BYTES:
        raise ValueError("Canonical master forecast exceeds size limit")
    output.mkdir()
    try:
        (output / "current-predictions.json").write_bytes(raw)
        (output / "receipt.json").write_bytes(receipt_raw)
        # Classify publication delays using the exact downstream deadline gate.
        # Both validators must pass before the staging directory can be promoted.
        _, verified = load_edition(output, boot, fixtures, now)
        canonical_view(raw, receipt, boot, fixtures, verified["start_gameweek"], now=now)
    except Exception:
        shutil.rmtree(output)
        raise
    print("Verified current metrics-only export: GW", verified["start_gameweek"],
          "publication", publication, flush=True)
    return verified


def refresh_consumer(consumer, token):
    """Refresh the dedicated trusted checkout with the existing read token."""
    from vortex.day1_master_xpts import MASTER_ORIGIN
    root = Path(consumer).resolve().parent

    def git(*args, env=None):
        try:
            return subprocess.check_output(["git", "-C", str(root), *args], env=env,
                                           text=True, stderr=subprocess.DEVNULL, timeout=90).strip()
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
            raise ValueError("Cannot refresh the FPL Data checkout: " + args[0]) from None

    if (Path(git("rev-parse", "--show-toplevel")).resolve() != root
            or git("remote", "get-url", "origin").removesuffix(".git") != MASTER_ORIGIN):
        raise ValueError("Expected a dedicated trusted FPL Data checkout")
    if git("status", "--porcelain"):
        raise ValueError("Refusing to refresh a modified FPL Data checkout")
    # The credential is scoped to the trusted repository, passed through the
    # process environment only, and never persisted in Git configuration.
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0", GIT_CONFIG_COUNT="1",
               GIT_CONFIG_KEY_0=f"http.{MASTER_ORIGIN}.extraheader",
               GIT_CONFIG_VALUE_0="AUTHORIZATION: basic " +
               base64.b64encode(("x-access-token:" + token).encode()).decode())
    git("fetch", "--no-tags", "--depth=50", "origin",
        "+refs/heads/main:refs/remotes/origin/main", env=env)
    git("checkout", "--detach", "refs/remotes/origin/main", env=env)


def wait_for_current(consumer, output, token, *, wait_seconds=1800, poll_seconds=60):
    """Wait only for a late/stale publication; never accept a retained edition."""
    from xg_reports.analysis import EditionPending
    if wait_seconds < 0 or poll_seconds <= 0:
        raise ValueError("Wait must be nonnegative and poll interval positive")
    until = time.monotonic() + wait_seconds
    while True:
        try:
            # Each attempt fetches official context anew, including any deadline
            # crossed while waiting. fetch() promotes only a fully verified pack.
            return fetch(consumer, output, token)
        except EditionPending as exc:
            if wait_seconds == 0:
                raise
            remaining = until - time.monotonic()
            if remaining <= 0:
                raise TimeoutError("Timed out waiting for a current FPL Data forecast: " + str(exc)) from exc
            print(f"Waiting for FPL Data publication ({remaining:.0f}s remaining): {exc}", flush=True)
            time.sleep(min(poll_seconds, remaining))
            refresh_consumer(consumer, token)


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
    parser.add_argument('--wait-seconds', type=int, default=1800,
                        help='Maximum publication wait (default: 1800; 0 fails immediately)')
    parser.add_argument('--poll-seconds', type=int, default=60,
                        help='Interval between source refreshes (default: 60)')
    args = parser.parse_args()
    if args.wait_seconds < 0 or args.poll_seconds <= 0:
        parser.error('Wait must be nonnegative and poll interval positive')
    token = os.getenv('FPL_DATA_READ_TOKEN')
    if not token:
        parser.error('FPL_DATA_READ_TOKEN is required for the canonical consumer')
    receipt = wait_for_current(args.consumer, args.output, token,
                               wait_seconds=args.wait_seconds, poll_seconds=args.poll_seconds)
    print(json.dumps({k: receipt[k] for k in ('season', 'start_gameweek', 'calculated_at', 'forecast_sha256')}))


if __name__ == '__main__':
    main()
