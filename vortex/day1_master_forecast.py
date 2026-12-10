"""Read-only bridge from a trusted MY-FPL-DATA edition to Day 1 presentation.

No calculation of predictions, network, publication or legacy fallback.
The caller must acquire an artifact from the approved producer workflow.
Draft forecasts are not permission to activate the production renderer.
"""
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
from math import fsum, isclose, isfinite
from pathlib import Path
import re
from zipfile import ZipFile


POSITION = {"GK": 1, "DEF": 2, "MID": 3, "FWD": 4}
TABLES = {"team_fixture", "player_fixture", "player_gameweek", "player_horizon"}


def _time(value):
    result = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if result.tzinfo is None:
        raise ValueError("Forecast timestamp must be timezone aware")
    return result


def _index(rows, *keys):
    out = {}
    for row in rows:
        key = tuple(row[k] for k in keys)
        if any(type(k) is not int or k <= 0 for k in key) or key in out:
            raise ValueError("Invalid or duplicate forecast identity")
        out[key] = row
    if not out:
        raise ValueError("Empty forecast table")
    return out


def _number(value, low=None, high=None):
    if type(value) not in (int, float) or not isfinite(value) or (low is not None and value < low) or (high is not None and value > high):
        raise ValueError("Invalid forecast number")
    return value


def _same(a, b):
    if not isclose(_number(a), _number(b), rel_tol=1e-10, abs_tol=1e-10):
        raise ValueError("Forecast table values disagree")


def load_edition(path, *, engine_commit, run_id, expected_gameweek, expected_season, now=None, max_age=timedelta(hours=12)):
    path = Path(path)
    if path.is_dir():
        raw = (path / "current-predictions.json").read_bytes()
        receipt = json.loads((path / "receipt.json").read_bytes())
    else:
        with ZipFile(path) as archive:
            if sorted(archive.namelist()) != ["current-predictions.json", "receipt.json"]:
                raise ValueError("Unexpected forecast artifact members")
            raw = archive.read("current-predictions.json")
            receipt = json.loads(archive.read("receipt.json"))
    if (receipt.get("schema_version") != 1 or receipt.get("scope") != "verified_live_draft_no_consumer_activation"
            or not re.fullmatch(r"[0-9a-f]{40}", engine_commit) or receipt.get("engine_commit") != engine_commit
            or receipt.get("run_id") != str(run_id) or sha256(raw).hexdigest() != receipt.get("forecast_sha256")):
        raise ValueError("Untrusted or corrupt forecast edition")
    doc = json.loads(raw)
    m, t = doc["metadata"], doc["tables"]
    for key in ("season", "start_gameweek", "through_gameweek", "calculated_at", "target_deadline", "provider_commit", "selected_math"):
        if m[key] != receipt[key]:
            raise ValueError("Forecast receipt identity mismatch")
    if m["official_source_sha256"] != receipt["source_sha256"]:
        raise ValueError("Source fingerprint mismatch")
    now = now or datetime.now(timezone.utc)
    stamp, deadline = _time(m["calculated_at"]), _time(m["target_deadline"])
    start = m["start_gameweek"]
    if (type(start) is not int or not 1 <= start <= 38 or start != expected_gameweek or m["season"] != expected_season
            or m["through_gameweek"] != 38 or not timedelta(0) <= now-stamp <= max_age or now >= deadline):
        raise ValueError("Stale or wrong forecast edition")
    if set(t) != TABLES or receipt["rows"] != {k: len(v) for k, v in t.items()}:
        raise ValueError("Forecast table coverage differs from receipt")
    teams = _index(doc["teams"], "id")
    roster = _index(doc["roster"], "player_id")
    fixtures = _index(t["team_fixture"], "fixture_id")
    player_fixtures = _index(t["player_fixture"], "player_id", "fixture_id")
    weekly = _index(t["player_gameweek"], "player_id", "gameweek")
    horizons = _index(t["player_horizon"], "player_id")
    team_players = defaultdict(set)
    for (pid,), p in roster.items():
        if (p["team_id"],) not in teams or p["position"] not in POSITION:
            raise ValueError("Invalid roster identity")
        team_players[p["team_id"]].add(pid)
    expected = set()
    weekly_keys = defaultdict(list)
    for (fid,), f in fixtures.items():
        h, a = f["home_team_id"], f["away_team_id"]
        if h == a or (h,) not in teams or (a,) not in teams or not start <= f["gameweek"] <= 38 or _time(f["forecast_timestamp"]) != stamp:
            raise ValueError("Invalid fixture forecast identity")
        for side in ("home", "away"):
            _number(f["model_lambda_"+side], 0)
            _number(f[side+"_clean_sheet_probability"], 0, 1)
            for kind in ("attack", "defence", "overall"):
                _number(f[kind+"_fdr_"+side], 1, 5)
        _same(sum(_number(f[s+"_probability"], 0, 1) for s in ("home_win", "draw", "away_win")), 1)
        expected.update((pid, fid) for pid in team_players[h] | team_players[a])
    if set(player_fixtures) != expected:
        raise ValueError("Missing or extra player-fixture forecasts")
    for (pid, fid), p in player_fixtures.items():
        r, f = roster[pid,], fixtures[fid,]
        if (p["team_id"] != r["team_id"] or p["position"] != r["position"] or p["gameweek"] != f["gameweek"]
                or {p["team_id"], p["opponent_team_id"]} != {f["home_team_id"], f["away_team_id"]}
                or _time(p["forecast_timestamp"]) != stamp or p["calculation_status"] != "READY"
                or p["model_version"] != m["selected_math"]["player_forecast"]):
            raise ValueError("Invalid player forecast identity")
        _same(p["analytical_xpts"], p["fixture_expected_points"])
        _number(p["expected_minutes"], 0, 90)
        for key in ("start_probability", "appearance_probability", "sixty_minute_probability", "defcon_probability"):
            _number(p[key], 0, 1)
        weekly_keys[pid, p["gameweek"]].append(p)
    if set(weekly) != {(pid, gw) for (pid,) in roster for gw in range(start, 39)} or set(horizons) != set(roster):
        raise ValueError("Incomplete player weekly or horizon coverage")
    for key, row in weekly.items():
        group = weekly_keys[key]
        if row["fixture_count"] != len(group) or row["team_id"] != roster[key[0],]["team_id"] or row["season"] != m["season"]:
            raise ValueError("Weekly forecast identity mismatch")
        if row["coverage"] == "pending":
            continue
        if row["coverage"] != ("complete" if group else "blank"):
            raise ValueError("Incorrect blank or complete coverage")
        for dest, src in (("gameweek_expected_points", "fixture_expected_points"), ("expected_minutes", "expected_minutes"), ("expected_goals", "expected_goals"), ("expected_assists", "expected_assists")):
            _same(row[dest], fsum(p[src] for p in group))
    return doc, receipt


def preview_inputs(doc):
    """Direct aliases for Day 1 Cell 14; no team or player model recomputation."""
    t = doc["tables"]
    return {"fixture_goal_expectations_model": t["team_fixture"], "fixture_fdr_model_only": t["team_fixture"],
            "phase10_player_fixture_expected_points": t["player_fixture"],
            "phase10_player_gameweek_expected_points": t["player_gameweek"],
            "phase10_player_horizon_expected_points": t["player_horizon"]}


def value_board_inputs(doc):
    """Use the canonical 10-week squad and exact five-week presentation slice."""
    start = doc["metadata"]["start_gameweek"]
    weeks = list(range(start, min(start+5, 39)))
    draft = doc["decisions"]["generic_wildcard_draft"]
    if draft["status"] != "ready" or draft["personalized"] is not False or draft["analysis_gameweeks"][:len(weeks)] != weeks:
        raise ValueError("No verified generic master squad for this edition")
    roster = {p["player_id"]: p for p in doc["roster"]}
    solver_squad = draft["result"]["squad"]
    ids = {p["id"] for p in solver_squad}
    if len(ids) != 15 or len(solver_squad) != 15 or not ids <= roster.keys():
        raise ValueError("Invalid canonical squad")
    squad = []
    for p in solver_squad:
        r = roster[p["id"]]
        if p["team_id"] != r["team_id"] or p["position"] != r["position"]:
            raise ValueError("Squad identity differs from forecast roster")
        _same(p["price"], r["price"])
        squad.append(dict(id=p["id"], team=r["team_id"], element_type=POSITION[r["position"]],
                          now_cost=round(r["price"]*10), web_name=r["player_name"], code=r["player_code"],
                          first_name="", second_name=p["full_name"]))
    if Counter(p["element_type"] for p in squad) != {1:2,2:5,3:5,4:3} or max(Counter(p["team"] for p in squad).values()) > 3 or sum(p["now_cost"] for p in squad) > draft["budget_tenths"]:
        raise ValueError("Illegal canonical squad")
    forecasts = [r for r in doc["tables"]["player_gameweek"] if r["player_id"] in ids and r["gameweek"] in weeks]
    if len(forecasts) != len(ids)*len(weeks) or any(r["coverage"] == "pending" for r in forecasts):
        raise ValueError("Unresolved canonical squad forecast")
    by_key = {(r["player_id"], r["gameweek"]): r for r in forecasts}
    solver_plans = draft["result"]["gameweek_plans"][:len(weeks)]
    oracle_plans = draft["independent_weekly_xi_checks"][:len(weeks)]
    plans = [dict(gameweek=r["gameweek"], xi=[p["id"] for p in r["starting_xi"]],
                  bench=list(r["bench_order"]), captain=r["captain_id"],
                  vice=r["vice_captain_id"], xi_plus_captain_xpts=r["captain_adjusted_xpts"])
             for r in solver_plans]
    if [r["gameweek"] for r in plans] != weeks or [r["gameweek"] for r in oracle_plans] != weeks:
        raise ValueError("Incomplete canonical weekly lineup")
    for plan, oracle in zip(plans, oracle_plans):
        _same(plan["xi_plus_captain_xpts"], oracle["xi_plus_captain_xpts"])
        xi, bench, gw = plan["xi"], plan["bench"], plan["gameweek"]
        if len(xi) != 11 or len(bench) != 4 or set(xi+bench) != ids or plan["captain"] == plan["vice"] or not {plan["captain"], plan["vice"]} <= set(xi):
            raise ValueError("Invalid canonical lineup")
        roles = Counter(roster[pid]["position"] for pid in xi)
        if roles["GK"] != 1 or not 3 <= roles["DEF"] <= 5 or not 2 <= roles["MID"] <= 5 or not 1 <= roles["FWD"] <= 3:
            raise ValueError("Illegal canonical formation")
        _same(plan["xi_plus_captain_xpts"], fsum(by_key[pid, gw]["gameweek_expected_points"] for pid in xi+[plan["captain"]]))
    fixtures = [dict(id=f["fixture_id"], event=f["gameweek"], team_h=f["home_team_id"], team_a=f["away_team_id"], kickoff_time=f["kickoff_time"],
                     projected_home_goals=f["model_lambda_home"], projected_away_goals=f["model_lambda_away"],
                     fdr_by_team={f["home_team_id"]:f["attack_fdr_home"], f["away_team_id"]:f["attack_fdr_away"]})
                for f in doc["tables"]["team_fixture"] if start <= f["gameweek"] < start+6]
    teams = {t["id"]:dict(id=t["id"],name=t["name"],short=t["short_name"],badge=f"https://resources.premierleague.com/premierleague/badges/100/t{t['code']}.png") for t in doc["teams"]}
    return dict(gameweek=start, squad=squad, forecasts=forecasts, fixtures=fixtures, teams=teams,
                model_label="MY-FPL-DATA VORTEX live draft", budget=draft["budget_tenths"]/10,
                canonical_weekly_plans=plans)
