"""Canonical input projection for the existing Day 1 Gameweek Brief."""
from .day1_master_planning import _fixtures


def brief_inputs(edition):
    m = edition["manifest"]
    data = edition["forecasts"]
    tables = data["tables"]
    rows = []
    target = m["target_gameweek"]
    stamp = m["forecast_calculated_at"]
    # The existing renderer labels these Model Estimates and shows this timestamp.
    for r in tables["player_fixture"]:
        if r["gameweek"] == target:
            rows.append(dict(player_id=r["player_id"],team_id=r["team_id"],fixture_id=r["fixture_id"],
                              gameweek=target,expected_minutes=r["expected_minutes"],
                              fixture_expected_points=r["analytical_xpts"],model_version=m["forecast_model"],
                              calculation_status="READY",forecast_timestamp=stamp,source_name="MY-FPL-DATA"))
    fixture_rows = []
    for fid,sides in _fixtures(tables["team_fixture"],season=m["season"],target=target).items():
        home,away=sides["H"],sides["A"]
        if home["gameweek"] != target:
            continue
        fields = dict(fixture_id=fid,gameweek=target,model_version=data["metadata"]["selected_math"]["team_fdr"],
                      source_timestamp=stamp,source_name="MY-FPL-DATA")
        for side,r in (("home",home),("away",away)):
            for metric in ("attack_fdr","defence_fdr","overall_fdr","projected_goals","clean_sheet_probability"):
                fields[f"{metric}_{side}"]=r[metric]
        fixture_rows.append(fields)
    return dict(player_model_rows=rows,fixture_model_rows=fixture_rows)
