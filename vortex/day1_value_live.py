"""Live, auditable FPL Value Board optimisation for Day 1.

Primary source is the official public FPL API, never fixture/ownership numbers
copied from screenshots. Projected xPts are a clearly labelled VORTEX research
estimate derived from published FPL performance indicators plus opponents and
availability; they are NOT official forward projections or guarantees.
"""
from __future__ import annotations

from datetime import datetime, timezone
from math import isfinite
from pathlib import Path
import json
from hashlib import sha256
import os
import unicodedata
from typing import Any

from scipy.optimize import Bounds, LinearConstraint, milp
import numpy as np
import requests

from .day1_fdr import load_fixture_ratings
from .day1_master_xpts import load_edition, fixture_index
from .day1_value_board import SQUAD_BUDGET, build_value_board, gameweek_horizon
from .day1_preflight import (
    FPL_REQUEST_HEADERS, fetch_json as fetch_official_json, verify_run_gameweeks,
)
from .football_identity import full_club_name

API = "https://fantasy.premierleague.com/api"
def fetch_json(url: str, session=None) -> Any:
    if session is None:
        return fetch_official_json(url.removeprefix(API))
    response = session.get(url, timeout=30, headers=FPL_REQUEST_HEADERS)
    response.raise_for_status()
    return response.json()


def fnum(raw, fallback=0.0):
    try:
        n = float(raw)
        return n if isfinite(n) else fallback
    except (ValueError, TypeError):
        return fallback


def select_next_gw(events):
    upcoming = [event for event in events if event.get("is_next")]
    if len(upcoming) != 1:
        raise ValueError("Could not resolve exactly one official upcoming FPL GW")
    gw = int(upcoming[0]["id"])
    gameweek_horizon(gw)  # Reject invalid season transitions, not the final four GWs.
    return gw


def _status_factor(player):
    status = player.get("status")
    if status in {"i", "s", "u", "n"}:
        return 0.0
    chance = player.get("chance_of_playing_next_round")
    if status == "d":
        if chance is None:
            return 0.30
        return max(0.0, min(1.0, fnum(chance) / 100.0))
    return 1.0 if status == "a" else 0.55


def _recent_minutes(player, recent):
    # Exact most recent official player-summary minutes are strongly preferred.
    if recent:
        matches = [m for m in recent[-5:] if m.get("minutes") is not None]
        if matches:
            return sum(fnum(m["minutes"]) for m in matches) / len(matches)
    starts = max(0.0, fnum(player.get("starts")))
    appearances = max(starts, fnum(player.get("appearances"), starts))
    if appearances:
        return min(90.0, fnum(player.get("minutes")) / appearances)
    # No appearances: treat as an unproven pick, not a regular starter.
    return 0.0


def _recent_window(history, gameweek):
    """Return the latest five official player-history rounds before the target GW."""
    lower = max(1, int(gameweek) - 5)
    rows = []
    for match in history or []:
        round_id = int(fnum(match.get("round"), -1))
        if lower <= round_id < int(gameweek):
            rows.append(match)
    return sorted(rows, key=lambda row: int(fnum(row.get("round"), -1)))[-5:]


def _model_signal(history, gameweek, minutes_average):
    """Describe evidence coverage; this is not a calibrated probability."""
    rows = _recent_window(history, gameweek)
    starts = sum(int(fnum(row.get("starts"))) == 1 for row in rows)
    if len(rows) >= 4 and starts >= 3 and minutes_average >= 70:
        return "STRONG"
    if len(rows) >= 3 and starts >= 2 and minutes_average >= 60:
        return "MODERATE"
    return "LIMITED"


def _selection_scores(horizon_points, next_scores, *, horizon_weeks):
    """Blend next-GW return with the per-week average over the available horizon."""
    if type(horizon_weeks) is not int or horizon_weeks < 1:
        raise ValueError("Forecast horizon must contain at least one official Gameweek")
    horizon = np.asarray(horizon_points, dtype=float)
    next_gw = np.asarray(next_scores, dtype=float)
    if horizon.shape != next_gw.shape or not np.all(np.isfinite(horizon)) or not np.all(np.isfinite(next_gw)):
        raise ValueError("Squad selection requires finite, aligned Gameweek forecasts")
    # This avoids favouring a five-week total over a one-week forecast just
    # because the total contains more observations. Current GW remains primary.
    return 0.60 * next_gw + 0.40 * (horizon / horizon_weeks)


def _model_points(player, opponent_rating, minutes_avg, next_gw=False):
    # No model should present unverified minutes or availability as certainty.
    readiness = _status_factor(player)
    if readiness <= 0:
        return 0.0
    historic = fnum(player.get("points_per_game"))
    form = fnum(player.get("form"))
    official_next = fnum(player.get("ep_next"), -1.0)
    attack_xgi = fnum(player.get("expected_goal_involvements_per_90"))
    # We apply published forecast ep_next ONLY to the immediate upcoming GW.
    # Future weeks use observed PPG/form and a conservative per-90 xGI signal.
    base = .55 * historic + .35 * form + .10 * min(8.0, attack_xgi * 4.0)
    if next_gw and official_next >= 0:
        base = .60 * base + .40 * official_next
    # Fixtures rating 1=easiest, 5=hardest. Limit adjustment to +/- 18%.
    fixture_factor = 1.0 + max(-.18, min(.18, (3.0-opponent_rating)*.09))
    # Conservative minutes model: full-match regulars earn larger share.
    minutes_factor = .25 + .75 * min(1.0, max(0.0, minutes_avg / 78.0))
    return round(max(0.0, base * fixture_factor * minutes_factor * readiness), 3)


def _fetch_recent(players, session, priority=()):
    # Limit API calls to the strongest preliminary candidates, not the full pool.
    candidates = sorted(players, key=lambda p: (
        p["id"] not in priority,
        -(_status_factor(p) * (fnum(p.get("form")) + fnum(p.get("points_per_game")))),
        -fnum(p.get("selected_by_percent")), p["id"],
    ))[:110]
    result = {}
    consecutive_failures = 0
    for player in candidates:
        try:
            payload = fetch_json(f"{API}/element-summary/{player['id']}/", session)
            result[player["id"]] = payload.get("history") or []
            consecutive_failures = 0
        except (requests.RequestException, RuntimeError, ValueError, KeyError) as exc:
            consecutive_failures += 1
            print(f"[VALUE BOARD] Player history unavailable for {player['id']}: {exc}. Using season minutes.")
            if consecutive_failures >= 3:
                print("[VALUE BOARD] Three consecutive history requests failed. Using season minutes for the remaining players.")
                break
    return result


def _week_ratings(fixtures, team_id, gw, fpl_fdr=None):
    matches = [f for f in fixtures if f.get("event") == gw and
               team_id in (f.get("team_h"), f.get("team_a"))]
    if not matches:
        return [(None, 3.0)]
    out = []
    for fixture in matches:
        if fpl_fdr is not None:
            out.append((fixture["id"], fpl_fdr[fixture["id"], team_id]["overall_fdr"]))
            continue
        home = fixture["team_h"] == team_id
        # Official FDR is the starting point. FPL rates the opponent from 1-5.
        raw_rating = fixture.get("team_h_difficulty" if home else "team_a_difficulty")
        rating = fnum(raw_rating, None)
        if rating is not None and not 1 <= rating <= 5:
            rating = None
        out.append((fixture["id"], rating))
    return out


def _name_key(name):
    normalized = unicodedata.normalize("NFKD", name.casefold()).replace("ß", "ss")
    return "".join(c for c in normalized if c.isascii() and c.isalnum())


def _resolve_picks(players, preferences):
    def resolve(name, position):
        matches = []
        for player in players:
            if player.get("element_type") != position:
                continue
            first, last = player.get("first_name", ""), player.get("second_name", "")
            aliases = (player.get("web_name", ""), f"{first} {last}",
                       *(f"{first} {part}" for part in last.split()))
            if _name_key(name) in {_name_key(alias) for alias in aliases}:
                matches.append(player)
        return matches[0]["id"] if len(matches) == 1 else None

    preferred, options, unresolved = {}, {}, []
    for position, group in enumerate(("goalkeepers", "defenders", "midfielders", "forwards"), 1):
        for name in preferences[group]:
            player_id = resolve(name, position)
            if player_id is None:
                unresolved.append(name)
            else:
                preferred[player_id] = position
            for option in preferences["alternatives"].get(name, []):
                if (option_id := resolve(option, position)) is not None:
                    options[option_id] = player_id
    return preferred, options, unresolved


DEFCON_THRESHOLD = 10


def _hero_stats(player, history, gameweek):
    def optional(key):
        return fnum(player.get(key), None)

    def rate(key):
        minutes, total = optional("minutes"), optional(key)
        return round(total * 90 / minutes, 2) if minutes and total is not None else None

    # History is match-level. Season minutes also include substitute minutes.
    starts = [fnum(match.get("minutes"), None) for match in history
              if match.get("starts") == 1 and fnum(match.get("round")) < gameweek]
    dc = [fnum(match.get("defensive_contribution"), None) for match in history
          if fnum(match.get("minutes")) > 0 and fnum(match.get("round")) < gameweek]
    dc = [value for value in dc if value is not None]
    return {
        "xg90": optional("expected_goals_per_90"), "xa90": optional("expected_assists_per_90"),
        "goals90": rate("goals_scored"), "assists90": rate("assists"), "saves90": rate("saves"),
        "minutesPerStart": round(sum(starts) / len(starts)) if starts and None not in starts else None,
        "defensiveActions90": optional("defensive_contribution_per_90"),
        "defconHits": sum(value >= DEFCON_THRESHOLD for value in dc) if dc else None,
        "defconAppearances": len(dc) if dc else None,
    }


def _optimise(players, cost, points, next_scores, minutes, *, budget, preferred, options, horizon_weeks=5):
    n = len(players)
    if n < 15:
        raise ValueError("Fewer than 15 eligible players")
    owned = np.array([max(0, min(100, fnum(p.get("selected_by_percent")))) for p in players])
    # Ownership and net transfer activity are minor tie-breakers, never a
    # replacement for availability, minutes or modelled expected points.
    net = np.array([fnum(p.get("transfers_in_event")) - fnum(p.get("transfers_out_event")) for p in players])
    market = np.clip(net / 100000.0, -1.0, 1.0)
    forecast_score = _selection_scores(points, next_scores, horizon_weeks=horizon_weeks)
    objective = forecast_score + owned*.001 + market*.03
    # The next Gameweek is primary, with the average of the available horizon
    # preventing short-term punts from dominating the five-week plan.
    objective = 80 * objective / max(1.0, float(objective.max())) + np.minimum(minutes, 90) / 9
    cost_by_id = {p["id"]: cost[i] for i, p in enumerate(players)}
    for i, player in enumerate(players):
        player_id = player["id"]
        if player_id in preferred:
            objective[i] += 100000 if player["element_type"] in (1, 2, 4) else 2000
        elif player_id in options and (options[player_id] is None or
                cost[i] < cost_by_id.get(options[player_id], float("inf"))):
            objective[i] += 140
    rows, lower, upper = [], [], []

    def constraint(values, lo, hi):
        rows.append(np.asarray(values, dtype=float))
        lower.append(lo)
        upper.append(hi)

    for position, amount in ((1, 2), (2, 5), (3, 5), (4, 3)):
        constraint([int(p["element_type"] == position) for p in players], amount, amount)
    for club_id in {p["team"] for p in players}:
        constraint([int(p["team"] == club_id) for p in players], 0, 3)
    constraint([round(c * 10) for c in cost], 0, round(budget * 10))
    # A named alternative fills the same roster slot as the original pick.
    for option, original in options.items():
        if original is not None:
            constraint([int(p["id"] in (option, original)) for p in players], 0, 1)

    result = milp(c=-objective, integrality=np.ones(n),
                  bounds=Bounds(np.zeros(n), np.ones(n)),
                  constraints=LinearConstraint(np.vstack(rows), lower, upper),
                  options={"time_limit": 60, "mip_rel_gap": 0.0})
    if result.x is None or result.status not in (0, 1):
        raise ValueError(f"No valid £{budget:g}m squad with two playing goalkeepers: status={result.status}")
    selected = [p for p, flag in zip(players, result.x) if flag > .5]
    if len(selected) != 15:
        raise ValueError("MIP solver returned an incomplete squad")
    return selected


def approved_phase10(directory, target):
    """Use only released, fresh, pre-deadline fixture projections from this run."""
    if directory is None:
        return None
    summary = json.loads((directory / "phase10_summary.json").read_text())
    if summary["production_eligible"] is False:
        return None
    mode = "PRODUCTION_ELIGIBLE_MODEL_ONLY"
    if (summary["output_mode"] != mode or any(summary[k] is not True for k in
            ("production_eligible", "manual_team_model_approval", "team_validation_evidence_ready"))):
        raise ValueError("Inconsistent Phase 10 release evidence")
    now = datetime.now(timezone.utc)
    stamp = datetime.fromisoformat(summary["calculated_at"].replace("Z", "+00:00"))
    deadline = datetime.fromisoformat(target["deadline_time"].replace("Z", "+00:00"))
    if not (0 <= (now - stamp).total_seconds() <= 12 * 3600 and now < deadline):
        raise ValueError("Stale or post-deadline Phase 10 forecast")
    raw = (directory / "phase10_player_fixture_expected_points.json").read_bytes()
    if (summary["fixture_sha256"] != sha256(raw).hexdigest()
            or summary["next_5_gameweeks"][:1] != [target["id"]]):
        raise ValueError("Phase 10 fixture export does not match the current edition")
    rows = json.loads(raw)
    if not rows or len(rows) != summary["fixture_rows"]:
        raise ValueError("Incomplete Phase 10 export")
    forecasts = {}
    for row in rows:
        if row["calculation_status"] != "READY":
            continue
        key = (row["player_id"], row["player_code"], row["team_id"], row["gameweek"], row["fixture_id"])
        xp, minutes = row["fixture_expected_points"], row["expected_minutes"]
        row_time = datetime.fromisoformat(row["forecast_timestamp"].replace("Z", "+00:00"))
        if (not 0 <= (now - row_time).total_seconds() <= 12 * 3600
                or key in forecasts or row["output_mode"] != mode or row["is_pre_deadline_data"] is not True
                or row["model_version"] != summary["phase10_version"]
                or not all(type(v) in (int, float) and isfinite(v) for v in (xp, minutes))
                or not 0 <= minutes <= 90):
            raise ValueError(f"Invalid or duplicate Phase 10 forecast {key}")
        forecasts[key] = (xp, minutes)
    return forecasts


def make_live_value_board(*, session=None, snapshot=None, phase10_dir=None, report_directory=None):
    bootstrap = snapshot["bootstrap"] if snapshot else fetch_json(f"{API}/bootstrap-static/", session)
    fixtures = snapshot["fixtures"] if snapshot else fetch_json(f"{API}/fixtures/", session)
    if os.environ.get("VORTEX_DAY1_REVIEW_GW") and snapshot is None:
        _, gw, _, _ = verify_run_gameweeks(bootstrap, fixtures)
    else:
        gw = select_next_gw(bootstrap["events"])
    target = next(event for event in bootstrap["events"] if event["id"] == gw)
    master = load_edition(bootstrap, fixtures, gw)
    reports = None
    if report_directory is not None:
        from .day1_value_reports import build_player_reports

        if master is None or master.get("schema") != "day1-canonical-master-v1":
            raise ValueError("Day 1 player reports require the verified MY-FPL-DATA forecast")
        reports = build_player_reports(bootstrap, fixtures, master, report_directory)
    master_pending = set()
    if master is not None:
        weeks = set(gameweek_horizon(gw))
        master_pending = {r["player_id"] for r in master["tables"]["player_gameweek"]
                          if r["gameweek"] in weeks and r["coverage"] == "pending"}
        phase10 = fixture_index(master, weeks)
    else:
        phase10 = approved_phase10(phase10_dir, target)
    next_minutes = {}
    all_players = bootstrap["elements"]
    raw_teams = bootstrap["teams"]
    team_map = {t["id"]: {
        "id": t["id"], "name": t["name"], "short": t["short_name"],
        "badge": f"https://resources.premierleague.com/premierleague/badges/100/t{t['code']}.png",
    } for t in raw_teams}
    preferences = json.loads(Path(__file__).with_name("day1_value_picks.json").read_text(encoding="utf-8"))
    budget = preferences.get("budget", SQUAD_BUDGET)
    preferred, options, unresolved = _resolve_picks(all_players, preferences)
    recent = (_fetch_recent(all_players, session, preferred.keys() | options.keys())
              if snapshot is None else snapshot.get("recent", {}))
    valid = []
    forecast = []
    price = []
    totals = []
    next_points = []
    recent_minutes = []
    recent_weeks = range(max(1, gw - 5), gw)
    recent_club_matches = {team: 0 for team in team_map}
    for match in fixtures:
        if match.get("finished") and match.get("event") in recent_weeks:
            recent_club_matches[match["team_h"]] += 1
            recent_club_matches[match["team_a"]] += 1

    forecast_weeks = tuple(gameweek_horizon(gw))
    fpl_fdr = None
    if os.environ.get("VORTEX_DAY1_FDR_DIR"):
        year = min(int(event["deadline_time"][:4]) for event in bootstrap["events"])
        fpl_fdr = load_fixture_ratings(f"{year}-{(year + 1) % 100:02d}", fixtures, forecast_weeks)
    rating_source = "FPL-FDR" if fpl_fdr is not None else "official FPL fixture difficulty"
    for player in all_players:
        if player["id"] in master_pending:
            continue
        if player.get("element_type") not in (1, 2, 3, 4):
            continue
        if player.get("team") not in team_map or _status_factor(player) <= 0:
            continue
        cost = fnum(player.get("now_cost")) / 10
        if cost < 3 or cost > 16:
            continue
        history = recent.get(player["id"], [])
        avg = _recent_minutes(player, history)
        if player["element_type"] == 1:
            club_matches = recent_club_matches[player["team"]]
            starts = sum(fnum(m.get("starts")) for m in history
                         if fnum(m.get("round")) in recent_weeks)
            reliable_role = (not club_matches or starts >= min(3, club_matches)
                             or (not history and
                                 fnum(player.get("starts")) >= max(1, gw - 3)))
            if avg < 60 or _status_factor(player) < 1 or not reliable_role:
                continue
        elif player["id"] not in preferred:
            season_starts = fnum(player.get("starts"))
            recent_starts = sum(fnum(m.get("starts")) for m in history if fnum(m.get("round")) in recent_weeks)
            established = recent_starts >= 3 if history else season_starts >= max(3, gw * .55)
            if avg < 60 or _status_factor(player) < 1 or not established:
                continue
        series = []
        for index, week in enumerate(forecast_weeks):
            actual_fixtures = [(fid, rating) for fid, rating in
                               _week_ratings(fixtures, player["team"], week, fpl_fdr) if fid is not None]
            if phase10 is not None:
                keys = [(player["id"], player["code"], player["team"], week, fid)
                        for fid, _ in actual_fixtures]
                if any(key not in phase10 for key in keys):
                    break  # Exclude incomplete candidates instead of mixing estimators.
                if index == 0:
                    next_minutes[player["id"]] = sum(phase10[key][1] for key in keys)
                series.append(sum(phase10[key][0] for key in keys))
                continue
            match_scores = [_model_points(player, rating if rating is not None else 3.0,
                                          avg, next_gw=index==0 and len(actual_fixtures)==1)
                            for _, rating in actual_fixtures]
            score = sum(match_scores)
            if index == 0 and len(match_scores) > 1:
                # ep_next is a whole-GW estimate; never apply it once per
                # fixture or a double gameweek will double count the signal.
                ep = fnum(player.get("ep_next"), -1.0)
                if ep >= 0:
                    score = .75 * score + .25 * ep * _status_factor(player)
            series.append(round(score, 3))
        if len(series) != len(forecast_weeks):
            continue
        forecast.extend({"player_id": player["id"], "team_id": player["team"],
                         "gameweek": week, "gameweek_expected_points": score}
                        for week, score in zip(forecast_weeks, series))
        valid.append(player)
        price.append(cost)
        totals.append(sum(series))
        next_points.append(series[0])
        recent_minutes.append(avg)
    if phase10 is not None and len(valid) < 15:
        raise ValueError("Insufficient complete Phase 10 forecasts for a squad")
    selected = _optimise(
        valid, price, totals, next_points, np.asarray(recent_minutes),
        budget=budget, preferred=preferred, options=options,
        horizon_weeks=len(forecast_weeks),
    )
    selected_ids = {p["id"] for p in selected}
    selected_forecast = [row for row in forecast if row["player_id"] in selected_ids]
    enriched = []
    for match in fixtures:
        if match.get("event") not in forecast_weeks:
            continue
        item = dict(match)
        item["fdr_by_team"] = {
            match["team_h"]: _week_ratings([match], match["team_h"], match["event"], fpl_fdr)[0][1],
            match["team_a"]: _week_ratings([match], match["team_a"], match["event"], fpl_fdr)[0][1],
        }
        enriched.append(item)
    board = build_value_board(
        gameweek=gw, squad=selected, forecasts=selected_forecast,
        fixtures=enriched, teams=team_map,
        model_label=f"VORTEX research xPts · official FPL form / price / minutes · {rating_source}",
        budget=budget,
    )
    board["deadlineUTC"] = target.get("deadline_time")
    board["marketSnapshotUTC"] = datetime.now(timezone.utc).isoformat()
    board["dataOrigin"] = "official FPL bootstrap-static, fixtures, element-summary"
    board["method"] = ("Weighted historic PPG/form, next-week FPL ep_next when provided, "
                       "xGI/90, injury availability, observed minutes and fixture FDR. "
                       f"Constrained 15-player MILP, £{budget:g}m, 3 per club, two playing keepers.")
    preferred_rows = [p for p in all_players if p["id"] in preferred]
    board["preferredCost"] = (
        round(sum(p["now_cost"] for p in preferred_rows) / 10, 1)
        if preferred and not unresolved else None
    )
    board["selectionChanges"] = {
        "mode": "preferred_core" if preferred else "fully_optimised",
        "omitted": [p["web_name"] for p in preferred_rows if p["id"] not in selected_ids],
        "added": [p["web_name"] for p in selected if preferred and p["id"] not in preferred],
        "unresolved": unresolved,
    }
    market_by_id = {p["id"]: p for p in selected}
    for row in [*board["starters"], *board["bench"]]:
        raw = market_by_id[row["id"]]
        row["photoCode"] = raw.get("code")
        row["clubSpeechName"] = full_club_name({**team_map[raw["team"]], "code": next(t["code"] for t in raw_teams if t["id"] == raw["team"])}, speech=True)
        for tile in row["fixtures"]:
            opponent_id = tile["opponentId"]
            tile["opponentSpeechName"] = full_club_name({**team_map[opponent_id], "code": next(t["code"] for t in raw_teams if t["id"] == opponent_id)}, speech=True)
        row["ownership"] = fnum(raw.get("selected_by_percent"), None)
        player_history = recent.get(row["id"], [])
        recent_rows = _recent_window(player_history, gw)
        minutes_average = _recent_minutes(raw, player_history)
        row["heroStats"] = _hero_stats(raw, player_history, gw)
        row["netTransfers"] = int(fnum(raw.get("transfers_in_event")) - fnum(raw.get("transfers_out_event")))
        row["minutesPerAppearance"] = round(minutes_average, 1)
        fixtures_next = sum(t["gw"] == gw for t in row["fixtures"])
        row["expectedMinutesNextGW"] = round(minutes_average * _status_factor(raw) * fixtures_next, 1)
        if phase10 is not None:
            row["expectedMinutesNextGW"] = round(next_minutes[row["id"]], 1)
        row["recentForm"] = [
            {
                "gameweek": int(fnum(match.get("round"))),
                "points": int(fnum(match.get("total_points"))),
                "minutes": int(fnum(match.get("minutes"))),
            }
            for match in recent_rows
            if match.get("total_points") is not None and match.get("minutes") is not None
        ]
        row["historySampleSize"] = len(recent_rows)
        row["recentStarts"] = sum(int(fnum(match.get("starts"))) == 1 for match in recent_rows)
        row["modelSignal"] = _model_signal(player_history, gw, minutes_average)
        row["xPtsPerMillion"] = round(
            row["nextGwXpts"] / max(float(row["price"]), 0.1), 2
        )
        row["availability"] = raw.get("status") or "unknown"
    board["marketTrends"] = [
        {"playerId": p["id"], "ownership": fnum(p.get("selected_by_percent")),
         "transfersIn": p.get("transfers_in_event"), "transfersOut": p.get("transfers_out_event")}
        for p in selected
    ]
    selected_history_count = sum(bool(_recent_window(recent.get(p["id"], []), gw))
                                 for p in selected)
    board["modelDiagnostics"] = {
        "prediction_type": "VORTEX research estimate, not an official FPL forecast",
        "source_endpoints": [
            "bootstrap-static", "fixtures", "element-summary/{player_id}",
        ],
        "history_window_gameweeks": [max(1, gw - 5), gw - 1],
        "history_covered_selected_players": selected_history_count,
        "selected_players": len(selected),
        "selected_history_coverage": round(selected_history_count / max(1, len(selected)), 3),
        "selection_weights": {
            "next_gameweek": 0.60,
            "available_horizon_average": 0.40,
        },
        "available_horizon_gameweeks": len(forecast_weeks),
        "limitations": [
            "Future Gameweek projections are estimates from observed form, minutes, availability and fixture difficulty.",
            "Ownership and transfer activity are tie-breakers, not evidence of future points.",
            "A strong data signal describes recent sample coverage, not a probability of return.",
        ],
    }
    board["method"] = (
        "Weighted historic PPG/form, immediate-GW FPL ep_next blend, xGI/90, "
        f"official availability, recent minutes and {rating_source}. "
        "Squad selection balances 60% next-GW xPts with 40% average xPts across "
        f"the {len(forecast_weeks)}-GW available horizon; £{budget:g}m, 3 per club."
    )
    board["modelDiagnostics"]["forecast_source"] = "local_baseline" if phase10 is None else "phase10"
    if phase10 is not None:
        board["modelLabel"] = "VORTEX Phase 10 · fixture xPts"
        board["method"] = ("Phase 10 fixture estimates summed per Gameweek, including doubles. "
                           "Selection weights the next Gameweek at 60% and the horizon average at 40%.")
        board["modelDiagnostics"]["limitations"][0] = "Estimates depend on future minutes and player roles."
    if master is not None:
        board["modelLabel"] = "VORTEX Master V3 · research xPts"
        board["method"] = ("Fresh Master V3 analytical fixture estimates, summed per Gameweek; "
                           "existing Day 1 squad selection weights and constraints.")
        board["modelDiagnostics"]["forecast_source"] = "master_v3_recomputed"
        if master.get("schema") == "day1-canonical-master-v1":
            board["modelDiagnostics"]["forecast_source"] = "master_v3_canonical"
        board["modelDiagnostics"]["model_version"] = master["selected_player_model"]
        board["modelDiagnostics"]["forecast_cutoff"] = master["cutoff"]
        board["modelDiagnostics"]["master_source_commit"] = master["master_source_commit"]
        board["modelDiagnostics"]["limitations"][0] = (
            "Research estimates use the master V3 player/team inputs; the displayed FPL-FDR team "
            "board has a separate live market-blended model.")
    if reports is not None:
        board["playerReports"] = reports
    return board


if __name__ == "__main__":
    print(json.dumps(make_live_value_board(), ensure_ascii=False, indent=2))
