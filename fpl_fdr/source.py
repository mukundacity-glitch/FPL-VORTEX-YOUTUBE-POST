"""Reuse the user's pinned WC/FH fixture equations and verified match archive."""
from __future__ import annotations

import hashlib
import importlib.util
import json
from datetime import datetime
from pathlib import Path
from types import ModuleType
from types import SimpleNamespace

import pandas as pd

from wc_fh.forecast_compat import install_forecast_source, install_team_aliases


def module(client, root: Path, config: dict) -> ModuleType:
    """Load only checksum-verified model code, without executing a notebook or video cell."""
    path = root / "vortex_fixture_model.py"
    expected = config["vortex_sha256"]
    data = path.read_bytes() if path.exists() else b""
    if hashlib.sha256(data).hexdigest() != expected:
        data = client.request(config["vortex_url"], binary=True)
        if hashlib.sha256(data).hexdigest() != expected:
            raise ValueError("VORTEX model checksum mismatch")
        path.write_bytes(data)
    spec = importlib.util.spec_from_file_location("fpl_fdr_vortex_baseline", path)
    model = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(model)
    install_team_aliases(model)
    install_forecast_source(model)
    # The original parallel CSV reader also goes through the shared courtesy limiter.
    def upstream_get(url, **options):
        data = client.request(url, binary=True)
        return SimpleNamespace(content=data, raise_for_status=lambda: None)
    model.requests = SimpleNamespace(get=upstream_get, RequestException=RuntimeError)
    return model


def collect(model: ModuleType, client, boot: dict, fixtures: list[dict], root: Path, now: datetime, offline_core: Path | None = None):
    """Return baseline projections plus raw evidence; all current completed matches must reconcile."""
    core = offline_core or model.refresh_fpl_core(boot, fixtures, root, now, client)
    baseline = model.rebuild(boot, fixtures, core, root, now)
    raw, source_name = model._vx_try_build_fpl_core_team_match_raw()
    if raw is None or raw.empty:
        raise ValueError("VORTEX raw match evidence unavailable")
    raw.to_csv(root / "matched_team_history.csv", index=False)
    (root / "vortex_forecasts.json").write_text(json.dumps(baseline, indent=2))
    return baseline, raw


def replay(model: ModuleType, raw: pd.DataFrame, boot: dict, fixtures: list[dict], cutoff: datetime, root: Path) -> list[dict]:
    """Reconstruct baseline using only matches before cutoff; historical news is excluded."""
    known = raw.loc[pd.to_datetime(raw.match_date, utc=True) < pd.Timestamp(cutoff)].copy()
    dated = []
    for fixture in fixtures:
        row = dict(fixture)
        row["finished"] = bool(row.get("finished") and row.get("kickoff_time") and pd.Timestamp(row["kickoff_time"]) < pd.Timestamp(cutoff))
        dated.append(row)
    replay_boot = dict(boot)
    replay_boot["elements"] = [{**p, "status": "a", "news": "", "chance_of_playing_next_round": None} for p in boot["elements"]]
    original = model._vx_try_build_fpl_core_team_match_raw
    model._vx_try_build_fpl_core_team_match_raw = lambda: (known.copy(), "time-filtered reconstructed archive")
    try:
        return model.rebuild(replay_boot, dated, model.PHASE1_FPL_CORE_ROOT, root, cutoff)
    finally:
        model._vx_try_build_fpl_core_team_match_raw = original
