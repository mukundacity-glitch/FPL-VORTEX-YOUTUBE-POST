"""Export the actual frozen FDR plan as canonical, immutable team tables."""
import json
from hashlib import sha256
from pathlib import Path

from ..benchmark.fdr_cycle import _groups, canonical
from .bundle import export_bundle, verify_bundle


def export_fdr_horizons(root, frozen, output):
    root = Path(root)
    if frozen["mode"] != "fresh_shadow" or frozen["production_release_enabled"] is not False:
        raise ValueError("This publisher requires a prospective FDR shadow report")
    groups = _groups(frozen)
    forecast_cols = ("fixture_id","gameweek","team_id","opponent_id","venue","status","projected_goals",
                     "projected_goals_against","cs_probability","win_probability","draw_probability",
                     "loss_probability","expected_league_points","attack_fdr","defence_fdr","overall_fdr")
    fixtures, forecasts = [], []
    for (gw,fid), sides in sorted(groups.items()):
        a,b = sides["H"],sides["A"]
        fixtures.append(dict(fixture_id=fid,gameweek=gw,kickoff_utc=a["kickoff_utc"],
                             home_team_id=a["team_id"],away_team_id=b["team_id"],status="scheduled"))
        for side in (a,b):
            forecasts.append({**{k:side[k] for k in forecast_cols}, "official_fdr":None,"market_weight":None,
                              "fdr_scale_version":"archived_fdr_thresholds_v1","unavailable_reason":None})
    horizons = {}
    for x in frozen["horizons"]:
        identity = (x["team_id"],x["start_gameweek"],x["end_gameweek"])
        total_cs = x["known_fixtures_expected_clean_sheets"]
        missing = x["partial_schedule"] or not x["known_fixtures"]
        # An incomplete schedule must not masquerade as a full-horizon total.
        totals_known = bool(x["known_fixtures"]) and not missing
        horizons[identity] = dict(
            team_id=identity[0],start_gameweek=identity[1],end_gameweek=identity[2],
            fixture_ids=x["fixture_ids"],
            status="research_only" if totals_known else "unavailable",
            expected_goals_total=x["known_fixtures_expected_goals"] if totals_known else None,
            expected_clean_sheets_total=total_cs if totals_known else None,
            mean_cs_probability_per_fixture=total_cs/x["known_fixtures"] if totals_known else None,
            mean_attack_fdr_per_fixture=x["mean_attack_fdr"] if totals_known else None,
            mean_defence_fdr_per_fixture=x["mean_defence_fdr"] if totals_known else None,
            mean_overall_fdr_per_fixture=x["mean_overall_fdr"] if totals_known else None,
            unavailable_reason=("incomplete_schedule" if x["partial_schedule"] else "no_scheduled_fixtures")
            if missing else None)
    config_hash = sha256((root/"legacy_benchmarks/v1/youtube/fpl_fdr/config.json").read_bytes()).hexdigest()
    blocked = dict(model_id="not-run",version="not-run",code_revision="not-run",
                   config_sha256=sha256(b"not-run").hexdigest(),validation_report_sha256=None)
    version = dict(model_id=frozen["model_id"],version="shadow-v1",code_revision=frozen["shared_contract_sha256"],
                   config_sha256=config_hash,validation_report_sha256=None)
    cutoff = frozen["source_observed_at"]
    deadline = frozen["target_deadline"]
    snapshot = dict(schema_version="1.0.0-draft",season=frozen["season"],gameweek=frozen["start_gameweek"],
                    forecast_mode="pre_deadline",data_cutoff_timestamp=cutoff,generated_at=frozen["generated_at"],
                    target_deadline=deadline,valid_until=deadline,model_version=frozen["model_id"],
                    rules_version="team-shadow-only-v1",scenario_id="fdr_shared_shadow_horizons",rng_seed=0,
                    versions={"team":version,"player":blocked,"decision":blocked},
                    sources=[dict(source_id="team_archive",provider="MY-FPL-DATA shadow capture",
                                  uri="https://fantasy.premierleague.com/api/fixtures/",observed_at=cutoff,
                                  effective_at=frozen["source_fetched_at"],sha256=frozen["archive_sha256"],
                                  evidence_class="point_in_time")],
                    quality=dict(release_status="research_only",observations_status="unavailable",
                                 team_forecast_status="research_only",player_forecast_status="blocked",
                                 decision_status="blocked",missing_sources=["validated_player_model","validated_decision_model"],
                                 warnings=["FDR team shadow forecasts only. No production release."]),
                    fixtures=fixtures,team_fixture_forecasts=forecasts,team_horizon_forecasts=list(horizons.values()),
                    **{key:[] for key in ("actual_fixtures","actual_player_fixtures","player_fixture_forecasts",
                                          "player_gameweek_forecasts","player_horizon_forecasts","table_artifacts")})
    snapshot["snapshot_id"] = sha256(canonical(snapshot)).hexdigest()
    schema = json.loads((root/"schemas/master_forecast.schema.json").read_bytes())
    path = export_bundle(snapshot,schema,output)
    if verify_bundle(path,schema) != snapshot:
        raise RuntimeError("Canonical FDR horizon export did not round-trip")
    return path
