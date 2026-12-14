"""Build a data-bound Early Thoughts storyboard; no publishing or forecast math."""
from __future__ import annotations

import argparse
from collections import defaultdict
from datetime import datetime, timezone
from math import fsum, isfinite
import json
from pathlib import Path

from video_studio.snapshot import stage, verify_local
from vortex.day1_master_xpts import canonical_view
from vortex.day1_voice import VOICE, PROFILE, INTRO_PROFILE


def num(value):
    if type(value) not in (int, float) or not isfinite(value):
        raise ValueError("Nonfinite or unavailable required value")
    return value


def index(rows, key):
    output = {}
    for row in rows:
        ident = key(row)
        if ident in output:
            raise ValueError("Duplicate data identity")
        output[ident] = row
    return output


def build_story(bootstrap, view, actual_by_week, *, count=3):
    """Only verified caller inputs; return a renderer-neutral scene manifest.

    Selection policy: officially available players with positive next-GW
    expected minutes and complete five-GW canonical coverage, descending
    forecast total. It is a model watchlist, not the user's personal opinion.
    """
    if type(count) is not int or not 1 <= count <= 5:
        raise ValueError("Player count must be between one and five")
    gw = view["start_gameweek"]
    if type(gw) is not int or not 1 <= gw <= 38:
        raise ValueError("Invalid target Gameweek")
    weeks = list(range(gw, min(gw + 5, 39)))
    players = index(bootstrap["elements"], lambda p: p["id"])
    clubs = index(bootstrap["teams"], lambda t: t["id"])
    positions = index(bootstrap["element_types"], lambda p: p["id"])
    weekly = index(view["tables"]["player_gameweek"], lambda p: (p["player_id"], p["gameweek"]))
    teams = index(view["tables"]["team_fixture"], lambda f: f["fixture_id"])
    fixtures = defaultdict(list)
    for row in view["tables"]["player_fixture"]:
        if row["gameweek"] in weeks:
            fixtures[row["player_id"], row["gameweek"]].append(row)
    if any(type(w) is not int or not 1 <= w < gw for w in actual_by_week):
        raise ValueError("Historical Gameweeks must precede target")
    latest = max(actual_by_week, default=0)
    history_weeks = list(range(max(1, latest - 5), latest + 1)) if latest else []
    historical = {w: index(actual_by_week[w]["elements"], lambda p: p["id"])
                  for w in history_weeks if w in actual_by_week}
    eligible = []
    for pid, p in players.items():
        if p.get("status") != "a":
            continue
        rows = [weekly.get((pid, w)) for w in weeks]
        if any(r is None or r["coverage"] not in {"complete", "blank"} for r in rows):
            continue
        if num(rows[0]["expected_minutes"]) <= 0:
            continue
        total = fsum(num(r["analytical_xpts"]) for r in rows)
        eligible.append((total, pid))
    eligible.sort(key=lambda pair: (-pair[0], pair[1]))
    if len(eligible) < count:
        raise ValueError("Insufficient verified eligible players for automatic watchlist")

    cards = []
    for horizon, pid in eligible[:count]:
        p = players[pid]
        club = clubs[p["team"]]
        position = positions[p["element_type"]]["singular_name_short"]
        # Use the canonical position-specific attack/defence field directly.
        scope = "defence" if position in {"GKP", "GK", "DEF"} else "attack"
        card_weeks = []
        for week in weeks:
            wr = weekly[pid, week]
            entries = []
            for row in sorted(fixtures[pid, week],
                              key=lambda r: (teams[r["fixture_id"]]["kickoff_time"], r["fixture_id"])):
                team = teams[row["fixture_id"]]
                if team["home_team_id"] == p["team"]:
                    side, venue, opponent = "home", "H", team["away_team_id"]
                elif team["away_team_id"] == p["team"]:
                    side, venue, opponent = "away", "A", team["home_team_id"]
                else:
                    raise ValueError("Fixture/club mismatch")
                rating = num(team[scope + "_fdr_" + side])
                if not 1 <= rating <= 5:
                    raise ValueError("Invalid canonical FDR")
                entries.append({
                    "fixture_id": row["fixture_id"], "opponent": clubs[opponent]["short_name"],
                    "venue": venue, "fdr": rating,
                    "xpts": num(row["fixture_expected_points"]),
                    "xmins": num(row["expected_minutes"]),
                    "projected_goals": num(team["model_lambda_" + side]),
                    "cs_probability": num(team[side + "_clean_sheet_probability"]),
                })
            card_weeks.append({"gameweek": week, "coverage": wr["coverage"],
                               "xpts": num(wr["analytical_xpts"]), "fixtures": entries})
        points = []
        for w in history_weeks:
            record = historical.get(w, {}).get(pid)
            value = None if record is None else record["stats"]["total_points"]
            if value is not None and type(value) is not int:
                raise ValueError("Noninteger official FPL points")
            points.append({"gameweek": w, "points": value})
        # Store official metrics with their actual scope, never label them forecasts.
        observed = {k: p.get(k) for k in ("expected_goals", "expected_assists",
                    "expected_goal_involvements", "expected_goals_conceded",
                    "defensive_contribution", "saves", "clean_sheets", "minutes")}
        card = {"player_id": pid, "player_code": p["code"], "club_id": p["team"],
                "club_code": club["code"], "club": club["short_name"],
                "name": " ".join(filter(None, [p.get("first_name"), p.get("second_name")])) or p["web_name"],
                "position": position, "price_tenths_million": p["now_cost"],
                "ownership_percent_official": p.get("selected_by_percent"),
                "effective_ownership_percent": None, "observed_season_totals": observed,
                "forecast_gameweek": gw, "forecast_xpts": weekly[pid, gw]["analytical_xpts"],
                "forecast_xmins": weekly[pid, gw]["expected_minutes"],
                "forecast_horizon_xpts": horizon, "fdr_scope": scope,
                "fixtures": card_weeks, "historical_points": points,
                "spatial_heatmap": None,
                "lower_right_visual": "labelled_position_specific_performance_chart",
                "assets": {"portrait": "resolve_by_official_player_code",
                           "crest": "resolve_by_official_club_code"}}
        cards.append(card)

    scenes = [{"type": "opening", "heading": "MY EARLY THOUGHTS",
               "narration": f"Here are my early thoughts for Gameweek {gw}. "
                            f"We will review {len(cards)} players from the Vortex forecast watchlist. "
                            "These are model estimates, not guaranteed returns."}]
    for card in cards:
        known = [r["points"] for r in card["historical_points"] if r["points"] is not None]
        past = (f"Over the {len(known)} available completed gameweeks shown, "
                f"the recorded total is {sum(known)} points." if known
                else "Verified recent gameweek returns are not available.")
        scenes.append({
            "type": "player_analysis", "heading": card["name"], "player_id": card["player_id"],
            "template": "plan_1d_reference_layout", "reveal_order": [
                "hero", "position_metrics", "five_week_fdr", "last_six_points", "lower_right_visual"],
            "hold": "until_actual_narration_end", "timing": "measure_ryan_audio",
            "narration": f"Next, {card['name']}. {past} "
                         f"For Gameweek {gw}, the model projects {card['forecast_xpts']:.1f} points "
                         f"and {card['forecast_xmins']:.0f} minutes. "
                         f"Across the next {len(weeks)} gameweeks, the projected total is "
                         f"{card['forecast_horizon_xpts']:.1f} points. "
                         "Consider the fixture difficulty, expected playing time and latest team news."})
    scenes.append({"type": "comparison", "heading": "FINAL PLAYER COMPARISON",
                   "row_player_ids": [c["player_id"] for c in cards],
                   "layout": "one_horizontal_row_per_player", "minimum_complete_hold_seconds": 6,
                   "timing": "hold_through_actual_narration_end",
                   "narration": "Here is the full comparison. These players rank highly in the current "
                                "Vortex model watchlist. Compare price, projected points and fixture difficulty, "
                                "then review your own squad before making a decision."})
    return {"schema": "vortex-studio-story-v1", "title": f"My Early Thoughts 🤔 | GW {gw}",
            "gameweek": gw, "season": view["season"], "forecast_cutoff": view["cutoff"],
            "forecast_sha256": view["forecast_sha256"], "weeks": weeks, "history_weeks": history_weeks,
            "selection": "available_players_ranked_by_verified_horizon_xpts",
            "voice": {"name": VOICE, "profile": PROFILE, "intro_profile": INTRO_PROFILE},
            "cards": cards, "scenes": scenes, "render_status": "storyboard_only_not_rendered"}


def build_from_snapshot(root, *, count=3):
    root = Path(root)
    manifest = verify_local(root)
    if not manifest["forecast"]:
        raise ValueError("Early Thoughts requires a current canonical forecast")
    gw = manifest["forecast"]["gameweek"]
    def read(name):
        return json.loads((root / name).read_bytes())
    bootstrap, official = read("bootstrap.json"), read("fixtures.json")
    view = canonical_view((root / "forecast.json").read_bytes(), read("receipt.json"),
                          bootstrap, official, gw, now=datetime.now(timezone.utc))
    actual = {w: read(f"gw{w}-actual.json") for w in manifest["history_gameweeks"]}
    return build_story(bootstrap, view, actual, count=count)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--players", type=int, default=3)
    args = parser.parse_args()
    args.work.mkdir(parents=True, exist_ok=False)
    stage(args.work / "snapshot", review_gameweeks=None)
    story = build_from_snapshot(args.work / "snapshot", count=args.players)
    (args.work / "storyboard.json").write_text(
        json.dumps(story, ensure_ascii=False, allow_nan=False, indent=2), encoding="utf-8")
    print("Verified storyboard saved locally; video render and upload not performed.")


if __name__ == "__main__":
    main()
