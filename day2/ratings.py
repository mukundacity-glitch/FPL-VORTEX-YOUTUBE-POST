"""Read the FPL-FDR edition used for Day 1 fixture ratings."""
from __future__ import annotations

import hashlib
import json
import math
import os
from pathlib import Path


def load_fixture_ratings(season, fixtures, gameweeks):
    """Match the published ratings to the current official fixture schedule."""
    directory = os.environ.get("VORTEX_DAY2_FDR_DIR")
    if not directory:
        return None
    root = Path(directory)
    manifest = json.loads((root / "manifest.json").read_bytes())
    raw = (root / "forecasts.json").read_bytes()
    if hashlib.sha256(raw).hexdigest() != manifest["sha256"]["forecasts.json"]:
        raise ValueError("FPL-FDR forecast checksum does not match its manifest")

    forecast = json.loads(raw)
    if (forecast["season"] != season or manifest["season"] != season
            or forecast["model_version"] != manifest["model_version"]
            or forecast["execution_mode"] != "live"):
        raise ValueError("FPL-FDR forecast does not match the live Day 1 season")

    canonical=forecast.get("selected_model")=="canonical_master"
    if canonical and (not forecast.get("master_run_id") or not forecast.get("forecast_sha256")):
        raise ValueError("Missing canonical FDR provenance")
    rows = {}
    for row in forecast["rows"]:
        if row["gameweek"] not in gameweeks:
            continue
        key = (row["fixture_id"], row["team_id"])
        if key in rows:
            raise ValueError(f"Duplicate FPL-FDR rating for {key}")
        rows[key] = row

    ratings = {}
    for fixture in fixtures:
        if fixture["event"] not in gameweeks:
            continue
        home, away = fixture["team_h"], fixture["team_a"]
        for team, opponent, venue in ((home, away, "H"), (away, home, "A")):
            key = (fixture["id"], team)
            row = rows.get(key)
            if (row is None or row["gameweek"] != fixture["event"]
                    or row["opponent_id"] != opponent or row["venue"] != venue
                    or row["kickoff"] != fixture["kickoff_time"]):
                raise ValueError(f"FPL-FDR rating missing or schedule changed for {key}")
            if canonical:
                if row.get("source_name")!="MY-FPL-DATA" or not all(type(row[k]) in (int,float) and math.isfinite(row[k]) and 1<=row[k]<=5 for k in ("attack_fdr","defence_fdr","overall_fdr")):
                    raise ValueError(f"Invalid canonical rating for {key}")
            elif any(row[name] not in (1, 2, 3, 4, 5) for name in ("attack_fdr", "defence_fdr")):
                raise ValueError(f"Invalid FPL-FDR rating for {key}")
            if not math.isclose(row["overall_fdr"],(row["attack_fdr"] + row["defence_fdr"]) / 2,abs_tol=1e-10,rel_tol=0):
                raise ValueError(f"Inconsistent overall FPL-FDR rating for {key}")
            ratings[key] = row
    return ratings


def canonical_team_projection(fixture_row, ratings):
    """Project exact FPL-FDR fixture means and CS into Day 1 display fields.

    A market-blended joint distribution cannot be recovered from its means.
    Do not use this display adapter to replace the validated player model.
    """
    result = dict(fixture_row)
    if ratings is None:
        return result
    fid = int(result["fixture_id"])
    home = ratings[fid, int(result["home_team_id"])]
    away = ratings[fid, int(result["away_team_id"])]
    for side, row, opponent in (("home", home, away), ("away", away, home)):
        goals, conceded, cs = (row[k] for k in
                               ("projected_goals", "projected_goals_against", "cs_probability"))
        if (not all(type(v) in (int, float) and math.isfinite(v) for v in (goals, conceded, cs))
                or goals < 0 or conceded < 0 or not 0 <= cs <= 1
                or not math.isclose(conceded, opponent["projected_goals"], abs_tol=1e-10, rel_tol=0)):
            raise ValueError(f"Incoherent FPL-FDR team projection for fixture {fid}")
        result[f"model_lambda_{side}"] = goals
        result[f"{side}_clean_sheet_probability"] = cs
        result[f"attack_fdr_{side}"] = row["attack_fdr"]
        result[f"defence_fdr_{side}"] = row["defence_fdr"]
    # Copy the FDR outcome distribution rather than mixing in Phase 4 values.
    for row in (home, away):
        probabilities = tuple(row[k] for k in ("win_probability", "draw_probability", "loss_probability"))
        if (not all(type(v) in (int, float) and math.isfinite(v) and 0 <= v <= 1
                    for v in probabilities)
                or not math.isclose(sum(probabilities), 1.0, abs_tol=1e-8, rel_tol=0)):
            raise ValueError(f"Incoherent FPL-FDR outcome probabilities for fixture {fid}")
    for left, right in (("win_probability", "loss_probability"),
                        ("draw_probability", "draw_probability"),
                        ("loss_probability", "win_probability")):
        if not math.isclose(home[left], away[right], abs_tol=1e-10, rel_tol=0):
            raise ValueError(f"Incoherent FPL-FDR opposing outcome probabilities for fixture {fid}")
    result.update(home_win_probability=home["win_probability"],
                  draw_probability=home["draw_probability"],
                  away_win_probability=away["win_probability"])
    if home["model_version"] != away["model_version"] or home["generated_at_utc"] != away["generated_at_utc"]:
        raise ValueError(f"Mixed FPL-FDR editions for fixture {fid}")
    result.update(model_version=home["model_version"], source_name="MY-FPL-DATA" if home.get("source_name")==away.get("source_name")=="MY-FPL-DATA" else "FPL-FDR",
                  source_timestamp=home["generated_at_utc"])
    return result
