"""Cross-row identity, arithmetic and temporal gates, in addition to JSON Schema.

These checks establish internal consistency, not measured model accuracy.
Nullable research fields are never filled in or silently counted as zero.
"""
import math
from collections import defaultdict
from ..ingestion.point_in_time import instant


def close(a, b, label):
    if not math.isclose(a, b, rel_tol=1e-9, abs_tol=1e-8):
        raise ValueError(label)


def _unique(seen, key, message):
    if key in seen:
        raise ValueError(message)
    seen.add(key)


def _fixture(index, row):
    f = index.get(row["fixture_id"])
    if f is None or ("gameweek" in row and row["gameweek"] != f["gameweek"]):
        raise ValueError("Unknown fixture or fixture gameweek mismatch")
    return f


def _distribution(points):
    if points is not None:
        if not all(math.isfinite(points[k]) for k in ("mean", "p10", "p50", "p90")):
            raise ValueError("Nonfinite points distribution")
        if not points["p10"] <= points["p50"] <= points["p90"]:
            raise ValueError("Points quantile ordering")


def _aggregate(aggregate, components, label):
    """Missing aggregate may stay null; a known aggregate needs all components."""
    if aggregate is not None:
        if any(x is None for x in components):
            raise ValueError("Cannot aggregate missing fixture " + label)
        close(aggregate, math.fsum(components), "Gameweek " + label + " mismatch")


def validate(snapshot, schema):
    from jsonschema import Draft202012Validator, FormatChecker
    Draft202012Validator(schema, format_checker=FormatChecker()).validate(snapshot)
    cutoff = instant(snapshot["data_cutoff_timestamp"])
    if cutoff > instant(snapshot["generated_at"]):
        raise ValueError("Future data cutoff")
    for source in snapshot["sources"]:
        if max(instant(source["observed_at"]), instant(source["effective_at"])) > cutoff:
            raise ValueError("Future source")

    index = {}
    for row in snapshot.get("fixtures", ()):
        fid = row["fixture_id"]
        if fid in index or row["home_team_id"] == row["away_team_id"]:
            raise ValueError("Duplicate fixture or identical home/away team")
        index[fid] = row

    seen = set()
    for row in snapshot["team_fixture_forecasts"]:
        f = _fixture(index, row)
        home, away = f["home_team_id"], f["away_team_id"]
        expected = (home, away) if row["venue"] == "H" else (away, home)
        if (row["team_id"], row["opponent_id"]) != expected:
            raise ValueError("Team/opponent/venue mismatch")
        _unique(seen, ("team", row["fixture_id"], row["team_id"]), "Duplicate forecast identity")
        wdl = [row[k] for k in ("win_probability", "draw_probability", "loss_probability")]
        known = [p for p in wdl if p is not None]
        # A supplied W/D/L vector is one distribution; withhold it as three
        # nulls when a complete distribution is unavailable. Never infer a missing cell.
        if len(known) == 3:
            close(math.fsum(known), 1, "WDL mass")
            if row["expected_league_points"] is not None:
                close(row["expected_league_points"], 3*wdl[0] + wdl[1], "Expected league points mismatch")
        elif known:
            raise ValueError("Partial WDL distribution")
        if row["overall_fdr"] is not None:
            if row["attack_fdr"] is None or row["defence_fdr"] is None:
                raise ValueError("FDR missing component")
            close(row["overall_fdr"], (row["attack_fdr"] + row["defence_fdr"]) / 2, "FDR mismatch")

    groups = defaultdict(dict)
    for row in snapshot["player_fixture_forecasts"]:
        f = _fixture(index, row)
        if row["team_id"] not in (f["home_team_id"], f["away_team_id"]):
            raise ValueError("Player team not in fixture")
        _unique(seen, ("player", row["fixture_id"], row["player_id"]), "Duplicate forecast identity")
        if row["p_appearance"] is not None:
            if any(p is None or p > row["p_appearance"] + 1e-8
                   for p in (row["p_60_plus"], row["p_start"])):
                raise ValueError("Minutes probability ordering")
        _distribution(row["points"])
        groups[row["player_id"], row["gameweek"]][row["fixture_id"]] = row

    for row in snapshot["player_gameweek_forecasts"]:
        group = (row["player_id"], row["gameweek"])
        _unique(seen, ("player_gw", *group), "Duplicate player gameweek")
        parts = groups.get(group, {})
        if set(row["fixture_ids"]) != set(parts):
            raise ValueError("Gameweek fixture identity mismatch")
        if row["status"] == "blank" and parts:
            raise ValueError("Blank gameweek contains fixtures")
        if not parts and row["status"] != "blank" and (
                row["expected_minutes"] is not None or row["points"] is not None):
            raise ValueError("Cannot derive aggregate without fixture evidence")
        _distribution(row["points"])
        _aggregate(row["points"]["mean"] if row["points"] is not None else None,
                   [p["points"]["mean"] if p["points"] is not None else None for p in parts.values()],
                   "expected points")
        _aggregate(row["expected_minutes"], [p["expected_minutes"] for p in parts.values()],
                   "expected minutes")
    for row in snapshot.get("player_horizon_forecasts", ()):
        _distribution(row["points"])
    return snapshot
