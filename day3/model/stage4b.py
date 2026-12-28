"""Stage 4B: fresh normalized observations for independent forecast math.

No forecasts, publication, external Git checkout or provider executable code.
"""
from argparse import ArgumentParser
from datetime import datetime, timezone, timedelta
from collections import Counter
from math import isfinite
import json
from pathlib import Path

from .live_observations import capture_observations, save_observations
from .ingestion.historical_source import acquire, source_revision
from .ingestion.local_rate_inputs import compute
from .ingestion.live_model_inputs import team_observations, player_observations
from .ingestion.point_in_time import instant
from .adapters.day3_team_prior import roster_context


def validate_rows(rows, keys, label):
    identities = [tuple(row[k] for k in keys) for row in rows]
    if not identities or len(set(identities)) != len(identities):
        raise ValueError("Empty or duplicate " + label)


def validate_measurements(rows, fields, cutoff):
    for row in rows:
        if instant(row["match_date"]) >= cutoff:
            raise ValueError("Future historical observation")
        for field in fields:
            v = row[field]
            if isinstance(v, bool) or not isfinite(float(v)) or float(v) < 0:
                raise ValueError("Invalid historical measurement: " + field)


def prepare(src, root, provenance):
    """Convert actual observations to the existing calculate_predictions arguments."""
    season = src["day3_bps"]["season"]
    cutoff = instant(src["cutoff"])
    gw = src["target_gw"]
    boot = src["bootstrap"]
    _, obs = compute(root, players=src["rows"], fixtures=src["settled_fixtures"],
                     season=season, cutoff=src["cutoff"],
                     settled_gameweeks=src["history_gws"], include_observations=True)
    prefix = "data/" + str(int(season[:4])) + "-" + str(int(season[:4])+1) + "/"
    for path, digest in obs["source_sha256"].items():
        if provenance["sha256"].get(prefix+path) != digest:
            raise ValueError("Historical source changed during normalization")
    matches, prior, previous, excluded = team_observations(root, boot, obs["team_matches"], season)
    roster, gws, dc, review = player_observations(src)
    context = roster_context(boot["teams"], prior, src["cutoff"])
    role = obs["role_rows"]
    pm = obs["player_match_rows_raw"]
    validate_rows(roster, ("player_id",), "player roster")
    validate_rows(roster, ("player_code",), "stable player roster")
    validate_rows(matches, ("season","match_date","team_id"), "team matches")
    validate_rows(role, ("player_code","match_id"), "player roles")
    validate_rows(pm, ("season_label","match_id","player_code"), "player match rows")
    validate_rows(gws, ("season_label","gameweek","player_code"), "gameweek rows")
    validate_rows(dc, ("event","player_code"), "DEFCON rows")
    validate_measurements(matches, ("npxg_for","npxga","big_chances_for","big_chances_against",
        "set_piece_xg_for","set_piece_xg_against","penalty_xg_for","penalty_xg_against"), cutoff)
    validate_measurements(pm, ("minutes_played","xg","xa","saves","penalty_xg"), cutoff)
    validate_measurements(role, ("minutes_played",), cutoff)
    if any(r["minutes_played"] > 120 for r in pm+role):
        raise ValueError("Invalid historical minutes")
    if set(r["gameweek"] for r in gws) != set(src["history_gws"]):
        raise ValueError("Incomplete settled player gameweek coverage")
    if set(r["event"] for r in dc) != set(src["history_gws"]):
        raise ValueError("Incomplete settled DEFCON coverage")
    if set(r["season"] for r in matches) != {season, previous}:
        raise ValueError("Incomplete two-season team evidence")
    inputs = dict(team_match_rows=matches, team_context_rows=context, player_rows=roster,
        role_rows=role, player_match_rows=pm, gameweek_rows=gws, defcon_rows=dc,
        fixtures=src["remaining_fixtures"], team_codes={t["id"]:t["code"] for t in boot["teams"]},
        previous_season=previous, current_season=season, settled_gameweeks=src["history_gws"],
        target_gameweek=gw, as_of=src["cutoff"],
        injuries=[dict(team_id=p["team_id"],player_id=p["player_id"]) for p in roster if p["status"]=="i"],
        suspensions=[dict(team_id=p["team_id"],player_id=p["player_id"]) for p in roster if p["status"]=="s"])
    counts = {k:len(inputs[k]) for k in ("team_match_rows","team_context_rows","player_rows",
        "role_rows","player_match_rows","gameweek_rows","defcon_rows","fixtures")}
    counts["settled_current_fixtures"] = obs["fixtures"]
    counts["excluded_red_card_matches"] = len(excluded)
    return dict(schema="day1-model-observations-v1", season=season, target_gameweek=gw,
        cutoff=src["cutoff"], deadline=src["deadline"], official_source_sha256=src["source_sha256"],
        historical_source=provenance, counts=counts, model_inputs=inputs,
        excluded_red_card_matches=excluded, review_player_outcomes=review,
        historical_rates_normalized=True, forecast_recomputed=False, production_enabled=False)


def run(*, history_cache, revision=None, capture=capture_observations,
        acquire_history=acquire, now=lambda:datetime.now(timezone.utc)):
    # Resolve an immutable source revision before observing official data.
    revision = source_revision() if revision is None else revision
    src = capture()["official"]
    root, manifest = acquire_history(history_cache, season=src["day3_bps"]["season"],
                                    settled=src["history_gws"], revision=revision)
    from report_observations import observations
    with observations(root, manifest) as (verified, evidence):
        result = prepare(src, verified, evidence)
    cutoff = instant(src["cutoff"])
    end = now()
    if not cutoff <= end < instant(src["deadline"]) or end-cutoff > timedelta(minutes=30):
        raise ValueError("Historical normalization crossed freshness/deadline window; rerun")
    return result


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--history-cache", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--revision")
    args = parser.parse_args()
    result = run(history_cache=args.history_cache, revision=args.revision)
    path = save_observations(args.output, result)
    print(json.dumps(dict(snapshot=str(path), season=result["season"],
        target_gameweek=result["target_gameweek"], historical_revision=result["historical_source"]["revision"],
        historical_files=len(result["historical_source"]["sha256"]), counts=result["counts"],
        historical_rates_normalized=True, forecast_recomputed=False, production_enabled=False),indent=2))


if __name__=="__main__":
    main()
