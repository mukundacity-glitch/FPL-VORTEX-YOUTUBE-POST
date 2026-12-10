"""Prepare the Day 1 presentation inputs from a single shared edition."""
from pathlib import Path
from tempfile import TemporaryDirectory

from vortex.day1_master_forecast import load_edition, preview_inputs, value_board_inputs
from vortex.master_forecast_transport import acquire_edition, reconcile_official


def prepare(archive, *, engine_commit, run_id, bootstrap, fixtures, season, gameweek, now=None):
    """Validate an acquired edition and map its values without local forecasting."""
    doc, receipt = load_edition(archive, engine_commit=engine_commit, run_id=run_id,
                                expected_gameweek=gameweek, expected_season=season, now=now)
    reconcile_official(doc, bootstrap, fixtures, season=season, target_gameweek=gameweek)
    return {"brief": preview_inputs(doc), "value_board": value_board_inputs(doc),
            "provenance": receipt}


def fetch_and_prepare(*, engine_commit, run_id, token, bootstrap, fixtures, season, gameweek):
    """Read only; perform no publishing or credential persistence."""
    raw, evidence = acquire_edition(run_id, engine_commit, token)
    with TemporaryDirectory(prefix="vortex-day1-edition-") as temp:
        archive = Path(temp) / "edition.zip"
        archive.write_bytes(raw)
        result = prepare(archive, engine_commit=engine_commit, run_id=run_id,
                         bootstrap=bootstrap, fixtures=fixtures, season=season, gameweek=gameweek)
    result["artifact_id"] = evidence["artifact_id"]
    return result
