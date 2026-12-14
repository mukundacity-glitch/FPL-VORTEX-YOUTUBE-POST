"""Content-addressed contract for the shared FPL data and publishing foundation."""

from hashlib import sha256
import json
from pathlib import Path

FILES = {
    "engine_settings": "configs/master_settings.yaml",
    "season_rules": "configs/season_rules.yaml",
    "model_registry": "configs/model_registry.yaml",
    "forecast_schema": "schemas/master_forecast.schema.json",
    "promotion_gates": "configs/promotion_gates.yaml",
    "design_tokens": "design_system/design_tokens.json",
    "screen_theme": "design_system/theme.css",
    "site_theme": "design_system/tailwind.tokens.ts",
    "renderer_theme": "design_system/theme.py",
    "model_archive_index": "legacy_benchmarks/v1/archive_index.json",
    "voice_profile": "configs/voice_narration.yaml",
    "fdr_source": "fpl_vortex_core/src/fpl_vortex_core/adapters/fdr.py",
    "fdr_planner": "fpl_vortex_core/src/fpl_vortex_core/adapters/fdr_planner.py",
    "fdr_research_blend": "fpl_vortex_core/src/fpl_vortex_core/adapters/fdr_blend.py",
    "fdr_archive_ingestion": "fpl_vortex_core/src/fpl_vortex_core/adapters/fdr_archive.py",
    "legacy_fdr_weights": "legacy_benchmarks/v1/youtube/fpl_fdr/config.json",
    "legacy_fdr_strength": "legacy_benchmarks/v1/youtube/fpl_fdr/strength.py",
    "legacy_fdr_timing": "legacy_benchmarks/v1/youtube/fpl_fdr/temporal.py",
    "legacy_fdr_grid": "legacy_benchmarks/v1/youtube/fpl_fdr/probabilities.py",
    "verified_fpl_points": "fpl_vortex_core/src/fpl_vortex_core/contracts/fpl_scoring.py",
    "official_team_capture": "fpl_vortex_core/src/fpl_vortex_core/ingestion/official_team_feed.py",
    "selected_master_math_path": "fpl_vortex_core/src/fpl_vortex_core/master.py",
    "public_team_history_archive": "historical_evidence/phase1_validation/openfootball_team_outcomes.json.gz",
    "public_team_history_ingest": "fpl_vortex_core/src/fpl_vortex_core/ingestion/openfootball_history.py",
    "forecast_evaluation_cycle": "fpl_vortex_core/src/fpl_vortex_core/benchmark/fdr_cycle.py",
    "fdr_canonical_export": "fpl_vortex_core/src/fpl_vortex_core/publishing/fdr_horizon_bundle.py",
    "day2_model_bridge": "fpl_vortex_core/src/fpl_vortex_core/adapters/original_day2.py",
    "website_model_bridge": "fpl_vortex_core/src/fpl_vortex_core/adapters/original_website.py",
    "player_means_export": "fpl_vortex_core/src/fpl_vortex_core/publishing/player_estimates_shadow.py",
    "player_evaluation_cycle": "fpl_vortex_core/src/fpl_vortex_core/benchmark/player_cycle.py",
    "day1_player_bridge": "fpl_vortex_core/src/fpl_vortex_core/adapters/original_day1.py",
    "day1_decision_bridge": "fpl_vortex_core/src/fpl_vortex_core/adapters/day1_squad.py",
    "day2_exposure_bridge": "fpl_vortex_core/src/fpl_vortex_core/adapters/day2_risk.py",
    "day3_model_bridge": "fpl_vortex_core/src/fpl_vortex_core/adapters/original_day3.py",
    "wildcard_acquisition_bridge": "fpl_vortex_core/src/fpl_vortex_core/adapters/original_wildcard_acquisition.py",
    "wcfh_lineup_bridge": "fpl_vortex_core/src/fpl_vortex_core/adapters/original_wcfh_plan.py",
    "observed_xg_defcon_bridge": "fpl_vortex_core/src/fpl_vortex_core/adapters/xg_defcon_observed.py",
    "day2_fixture_quality_bridge": "fpl_vortex_core/src/fpl_vortex_core/adapters/day2_fixture_quality.py",
    "wcfh_shadow_decision_export": "fpl_vortex_core/src/fpl_vortex_core/publishing/decision_shadow.py",
    "archived_v3_forecast_export": "fpl_vortex_core/src/fpl_vortex_core/publishing/day1_v3_archive.py",
    "website_chip_benchmark": "fpl_vortex_core/src/fpl_vortex_core/adapters/website_chip_opportunities.py",
    "shared_return_replay": "fpl_vortex_core/src/fpl_vortex_core/adapters/original_shared_return_replay.py",
    "freehit_acquisition_bridge": "fpl_vortex_core/src/fpl_vortex_core/adapters/original_freehit_acquisition.py",
    "fixture_episode_renderer": "fpl_vortex_core/src/fpl_vortex_core/media/fixture_episode.py",
    "historical_settlement_export": "fpl_vortex_core/src/fpl_vortex_core/publishing/settlement_bundle.py",
    "forecast_validation": "fpl_vortex_core/src/fpl_vortex_core/contracts/validation.py",
}


def _canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def shared_manifest(root):
    """Build a common version from exact files, without enabling or migrating consumers."""
    root = Path(root).resolve()
    rows, raw = {}, {}
    for key, path in FILES.items():
        file = root / path
        if file.resolve() != file or not file.is_file():
            raise ValueError(f"Missing or redirected shared contract file: {key}")
        raw[key] = file.read_bytes()
        if not raw[key]:
            raise ValueError(f"Empty shared contract source: {key}")
        rows[key] = {"path": path, "sha256": sha256(raw[key]).hexdigest()}
    config = json.loads(raw["engine_settings"])
    gates = json.loads(raw["promotion_gates"])
    if (config["mode"] != "shadow_only" or config["production_release_enabled"] is not False
            or gates["release_enabled"] is not False):
        raise ValueError("Unapproved release activation")
    tokens = json.loads(raw["design_tokens"])
    result = {"schema_version": 1, "mode": "shadow_only",
              "owner": "mukundacity-glitch/MY-FPL-DATA", "components": rows,
              "design_version": tokens["version"], "production_release_enabled": False,
              "limits": ["Historical validation and production model promotion are incomplete.",
                         "No downstream consumer is migrated by building this manifest."]}
    result["contract_sha256"] = sha256(_canonical(result)).hexdigest()
    return result


def verify_shared_manifest(root, receipt):
    expected = shared_manifest(root)
    if _canonical(receipt) != _canonical(expected):
        raise ValueError("Different math, rules or design contract bytes")
    return expected["contract_sha256"]
