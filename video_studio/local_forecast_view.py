"""Validate local VORTEX forecasts without claiming an upstream publication."""
from pathlib import Path
from video_studio.independent_runtime import ENGINE_REVISION, LOCAL_SCOPE, verify_engine
from vortex.day1_master_xpts import canonical_view


def local_forecast_view(raw, receipt, bootstrap, fixtures, gw, *, now=None):
    if (receipt.get('scope')!=LOCAL_SCOPE or receipt.get('engine_commit')!=ENGINE_REVISION
            or receipt.get('forecast_recomputed') is not True):
        raise ValueError('Expected a locally recalculated VORTEX forecast')
    verify_engine(Path(__file__).with_name('vendor'))
    # The existing production validator checks the numerical schema and coverage.
    # Its publication receipt format is only an internal validation adapter here;
    # the original local receipt and returned provenance never claim publication.
    compatible=dict(receipt,scope='verified_live_draft_no_consumer_activation')
    view=canonical_view(raw,compatible,bootstrap,fixtures,gw,now=now)
    view.update(schema='studio-local-forecast-v1',consumer_scope='studio_local_research_estimates',
                forecast_recomputed=True,source_mode='local_calculation',
                source_engine_commit=ENGINE_REVISION,raw_provider_commit=receipt['provider_commit'])
    return view
