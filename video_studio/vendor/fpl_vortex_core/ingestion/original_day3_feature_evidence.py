"""Headless original Day3 player evidence math, not a forecast or live release.
Selected pure functions from day3/live_evidence.py, Git blob 0fad7bc2413256bbc986a6c02ef3723e086f9ead.
No notebook execution, credential access, publishing, or writeback.
"""
from __future__ import annotations
from typing import Any
from datetime import datetime,timezone
import re
from concurrent.futures import ThreadPoolExecutor
import hashlib
import math
import json
from .official_team_feed import fetch, checked_response, coherent_schedule, MAX_PAIR_SKEW,MAX_SOURCE_AGE
from .settled_player_lines import fixture_lines
API_ROOT="https://fantasy.premierleague.com/api"
OFFICIAL_DIFFICULTY_FIELDS={"team_h_difficulty","team_a_difficulty"}
VERSION="DAY3-LIVE-EVIDENCE-V3-SCOPED"
RULE_SOURCE="https://www.premierleague.com/en/news/4361991/"

def number(value: Any, label: str, minimum: float = 0.0) -> float:
    if value is None or isinstance(value, bool):
        raise ValueError(f"Missing {label}")
    try:
        result = float(value)
    except (TypeError, ValueError) as error:
        raise ValueError(f"Invalid {label}: {value!r}") from error
    if not math.isfinite(result) or result < minimum:
        raise ValueError(f"Invalid {label}: {value!r}")
    return result


def digest(payload: Any) -> str:
    def canonical(value: Any) -> Any:
        if isinstance(value, dict):
            return {str(key): canonical(item) for key, item in value.items()}
        if isinstance(value, list):
            return [canonical(item) for item in value]
        if isinstance(value, float) and value.is_integer():
            return int(value)
        return value
    return hashlib.sha256(json.dumps(canonical(payload), sort_keys=True, allow_nan=False).encode()).hexdigest()


def material_state(bootstrap: dict[str, Any], fixtures: list[dict[str, Any]]) -> dict[str, Any]:
    fields = ("id", "code", "team", "team_join_date", "element_type", "status", "chance_of_playing_next_round", "news",
              "minutes", "starts", "defensive_contribution")
    fixture_fields = ("id", "event", "team_h", "team_a", "kickoff_time", "started", "finished",
                      "finished_provisional", "team_h_score", "team_a_score")
    fixture_state = []
    for row in sorted(fixtures, key=lambda row: row["id"]):
        fixture = {key: row.get(key) for key in fixture_fields}
        stats = row.get("stats")
        if isinstance(stats, list):
            # FPL may reorder stat categories and tied players without changing the facts.
            stats = [
                {key: sorted(value, key=lambda item: item["element"]) if key in ("h", "a") else value
                 for key, value in stat.items()}
                for stat in sorted(stats, key=lambda stat: stat["identifier"])
            ]
        fixture_state.append(dict(fixture, stats=stats))
    return {
        "players": [{key: row.get(key) for key in fields} for row in sorted(bootstrap["elements"], key=lambda row: row["id"])],
        "fixtures": fixture_state,
        "events": [{key: row.get(key) for key in ("id", "deadline_time", "finished", "data_checked")}
                   for row in sorted(bootstrap["events"], key=lambda row: row["id"])],
    }


def availability(player: dict[str, Any]) -> tuple[float | None, str]:
    status = str(player.get("status", "")).lower()
    chance = player.get("chance_of_playing_next_round")
    if chance is not None:
        chance = number(chance, "chance of playing")
        if chance > 100:
            raise ValueError("Chance of playing exceeds 100")
        if status == "a" and chance == 0:
            return None, "CONFLICTING_AVAILABILITY"
        return chance / 100, {"s": "SUSPENDED", "i": "INJURED", "u": "UNAVAILABLE", "n": "UNAVAILABLE"}.get(
            status, "DOUBTFUL" if chance < 100 else "AVAILABLE")
    if status == "a":
        return 1.0, "AVAILABLE"
    if status in {"s", "i", "u", "n"}:
        return 0.0, {"s": "SUSPENDED", "i": "INJURED"}.get(status, "UNAVAILABLE")
    return None, "AVAILABILITY_UNCONFIRMED"


def _upcoming_event(bootstrap: dict[str, Any], cutoff: str) -> dict[str, Any]:
    """Return the official event with the nearest deadline still in the future."""
    now = datetime.fromisoformat(cutoff.replace("Z", "+00:00"))
    next_events = [
        event for event in bootstrap["events"]
        if datetime.fromisoformat(event["deadline_time"].replace("Z", "+00:00")) > now
    ]
    if not next_events:
        raise RuntimeError("No upcoming official FPL deadline")
    return min(next_events, key=lambda event: event["deadline_time"])


def _score_locked_gameweeks(bootstrap: dict[str, Any]) -> set[int]:
    return {int(event["id"]) for event in bootstrap["events"] if event.get("data_checked") is True}


def _fixture_verified_final(fixture: dict[str, Any], score_locked: set[int]) -> bool:
    if fixture.get("finished") and fixture.get("finished_provisional", True):
        return True
    # Fixture flags can lag the official Gameweek score lock. Build evidence
    # still reconciles the official live player stats with the bootstrap totals.
    return (
        fixture.get("started") is True
        and fixture.get("finished_provisional") is True
        and int(fixture["event"]) in score_locked
        and all(type(fixture.get(key)) is int and fixture[key] >= 0
                for key in ("team_h_score", "team_a_score"))
    )


def _completed_prior_fixtures(
    fixtures: list[dict[str, Any]], next_gw: int, score_locked: set[int],
) -> list[dict[str, Any]]:
    return [
        row for row in fixtures
        if row.get("event") is not None
        and int(row["event"]) < next_gw
        and _fixture_verified_final(row, score_locked)
    ]


def _unfinished_prior_fixtures(
    fixtures: list[dict[str, Any]], next_gw: int, score_locked: set[int],
) -> list[dict[str, Any]]:
    """Started earlier-Gameweek fixtures that do not yet have verified final stats."""
    return sorted(
        [
            row for row in fixtures
            if row.get("event") is not None
            and int(row["event"]) < next_gw
            and row.get("started")
            and not _fixture_verified_final(row, score_locked)
        ],
        key=lambda row: (
            int(row.get("event") or 0),
            str(row.get("kickoff_time") or ""),
            int(row.get("id") or 0),
        ),
    )


def _describe_fixture_status(fixture: dict[str, Any], bootstrap: dict[str, Any]) -> str:
    teams = {int(row["id"]): str(row.get("name") or f"Team {row['id']}") for row in bootstrap.get("teams", [])}

    def team_name(value: Any) -> str:
        try:
            team_id = int(value)
        except (TypeError, ValueError):
            return f"team {value}"
        return teams.get(team_id, f"team {team_id}")

    return (
        f"GW{fixture.get('event', '?')} fixture #{fixture.get('id', '?')} "
        f"({team_name(fixture.get('team_h'))} vs {team_name(fixture.get('team_a'))}; "
        f"kickoff={fixture.get('kickoff_time') or 'unknown'}; "
        f"started={bool(fixture.get('started'))}, finished={bool(fixture.get('finished'))}, "
        f"finished_provisional={fixture.get('finished_provisional', True)})"
    )


def _describe_fixtures(fixtures: list[dict[str, Any]], bootstrap: dict[str, Any]) -> str:
    return "; ".join(_describe_fixture_status(row, bootstrap) for row in fixtures)


def _pending_prior_gameweeks(fixtures, next_gw, score_locked):
    """Exclude a whole mixed-status GW: event totals cannot be split safely."""
    prior = [row for row in fixtures if row.get("event") is not None
             and int(row["event"]) < next_gw]
    observed = {int(row["event"]) for row in prior if row.get("started")
                or _fixture_verified_final(row, score_locked)}
    return {int(row["event"]) for row in prior
            if int(row["event"]) in observed
            and (int(row["event"]) not in score_locked
                 or not _fixture_verified_final(row, score_locked))}


def build_evidence(bootstrap: dict[str, Any], fixtures: list[dict[str, Any]],
                   live_events: dict[int, dict[str, Any]], cutoff: str, *,
                   pending_live_events: dict[int, dict[str, Any]] | None = None) -> dict[str, Any]:
    # The notebook uses model-only FDR. Keep official fixture identity and
    # results, but leave the official difficulty fields out of model state.
    fixtures = [{key: value for key, value in row.items() if key not in OFFICIAL_DIFFICULTY_FIELDS}
                for row in fixtures]
    target = _upcoming_event(bootstrap, cutoff)
    next_gw = int(target["id"])
    teams = {int(row["id"]): row for row in bootstrap["teams"]}
    master = {int(row["id"]): row for row in bootstrap["elements"]}
    fixture_map = {int(row["id"]): row for row in fixtures}
    if len(master) != len(bootstrap["elements"]) or len(fixture_map) != len(fixtures):
        raise RuntimeError("Duplicate official player or fixture identity")
    positions = {int(row["id"]): str(row["singular_name_short"]).replace("GKP", "GK")
                 for row in bootstrap["element_types"]}
    score_locked = _score_locked_gameweeks(bootstrap)
    completed = _completed_prior_fixtures(fixtures, next_gw, score_locked)
    unfinished = _unfinished_prior_fixtures(fixtures, next_gw, score_locked)
    # Strict callers retain their existing rejection behavior. The live
    # forecast caller explicitly supplies separately captured pending events.
    pending_gws = set()
    if pending_live_events is None:
        if unfinished:
            raise RuntimeError(
                "An earlier Gameweek fixture is not verified final: "
                + _describe_fixtures(unfinished, bootstrap)
            )
    else:
        pending_gws = _pending_prior_gameweeks(fixtures, next_gw, score_locked)
        if set(pending_live_events) != pending_gws:
            raise RuntimeError("Pending event history does not cover excluded gameweeks")
        completed = [row for row in completed if int(row["event"]) not in pending_gws]
    history_gws = sorted({int(row["event"]) for row in completed})
    if set(history_gws) != set(live_events):
        raise RuntimeError("Official event history does not cover the completed fixture set")
    observations: dict[int, list[dict[str, Any]]] = {player_id: [] for player_id in master}
    event_totals: dict[int, list[dict[str, float]]] = {player_id: [] for player_id in master}
    for gameweek in history_gws:
        seen: set[int] = set()
        for element in live_events[gameweek].get("elements", []):
            player_id = int(element["id"])
            if player_id in seen:
                raise RuntimeError(f"Duplicate player {player_id} in GW{gameweek}")
            seen.add(player_id)
            if player_id not in master:
                continue
            stats = element["stats"]
            minutes = number(stats.get("minutes"), "official minutes")
            actions = number(stats.get("defensive_contribution"), "official DC")
            starts = number(stats.get("starts"), "official starts")
            try:
                lines = list(fixture_lines(element.get("explain", []), fixture_map, gameweek,
                                           reconcile_points=False))
            except ValueError as error:
                raise RuntimeError(str(error)) from error
            observations[player_id].extend({k: v for k, v in line.items() if k not in {"points", "score_counts"}}
                                           for line in lines)
            explained_minutes = sum(line["minutes"] for line in lines)
            if not math.isclose(explained_minutes, minutes, abs_tol=1e-6):
                raise RuntimeError(f"Player {player_id} GW{gameweek}: minutes do not reconcile")
            event_totals[player_id].append({"gameweek": gameweek, "minutes": minutes, "dc": actions, "starts": starts})
    # Use pending event aggregates only to reconcile live bootstrap totals.
    # Never pass their fixture lines, BPS, minutes or DC into settled training.
    pending_totals = {pid: {"minutes": 0.0, "dc": 0.0, "starts": 0.0} for pid in master}
    for gameweek, event in (pending_live_events or {}).items():
        elements = event.get("elements")
        if not isinstance(elements, list) or not elements:
            raise RuntimeError(f"Missing pending GW{gameweek} player evidence")
        seen = set()
        for element in elements:
            player_id = int(element["id"])
            if player_id in seen:
                raise RuntimeError(f"Duplicate pending player {player_id} in GW{gameweek}")
            seen.add(player_id)
            if player_id not in master:
                continue
            for key, field in (("minutes", "minutes"), ("dc", "defensive_contribution"), ("starts", "starts")):
                pending_totals[player_id][key] += number(element["stats"].get(field), f"pending {field}")
    output: dict[int, dict[str, Any]] = {}
    for player_id, player in master.items():
        team_id = int(player["team"])
        if team_id not in teams:
            raise RuntimeError(f"Player {player_id} has no current club mapping")
        totals = event_totals[player_id]
        minutes = sum(row["minutes"] for row in totals)
        actions = sum(row["dc"] for row in totals)
        starts = sum(row["starts"] for row in totals)
        pending = pending_totals[player_id]
        if not math.isclose(minutes + pending["minutes"], number(player.get("minutes"), "season minutes"), abs_tol=1e-6):
            raise RuntimeError(f"Player {player_id}: bootstrap/history season minutes conflict")
        if not math.isclose(actions + pending["dc"], number(player.get("defensive_contribution"), "season DC"), abs_tol=1e-6):
            raise RuntimeError(f"Player {player_id}: bootstrap/history DC conflict")
        if pending_gws and not math.isclose(starts + pending["starts"], number(player.get("starts"), "season starts"), abs_tol=1e-6):
            raise RuntimeError(f"Player {player_id}: bootstrap/history starts conflict")
        appearances = sum(row["minutes"] > 0 for row in observations[player_id])
        matches = sorted([row for row in completed if team_id in (int(row["team_h"]), int(row["team_a"]))],
                         key=lambda row: (str(row.get("kickoff_time") or ""), int(row["id"])))
        observed = {row["fixture_id"]: row["minutes"] for row in observations[player_id]}
        transferred = any(row["minutes"] > 0 and team_id not in (
            int(fixture_map[row["fixture_id"]]["team_h"]), int(fixture_map[row["fixture_id"]]["team_a"]))
            for row in observations[player_id])
        recent = matches[-6:]
        join_date = player.get("team_join_date")
        if join_date:
            try:
                joined_at = datetime.fromisoformat(str(join_date).replace("Z", "+00:00")).date()
            except ValueError as error:
                raise RuntimeError(f"Player {player_id}: invalid current-club join date") from error
            recent = [row for row in recent if datetime.fromisoformat(str(row["kickoff_time"]).replace("Z", "+00:00")).date() >= joined_at]
        if transferred:
            joined = min((fixture_id for fixture_id, value in observed.items() if value > 0
                          and team_id in (int(fixture_map[fixture_id]["team_h"]), int(fixture_map[fixture_id]["team_a"]))),
                         key=lambda fixture_id: str(fixture_map[fixture_id].get("kickoff_time") or ""), default=None)
            if joined is None:
                recent = []
            else:
                joined_time = str(fixture_map[joined].get("kickoff_time") or "")
                recent = [row for row in recent if str(row.get("kickoff_time") or "") >= joined_time]
        recent_minutes = [observed.get(int(row["id"]), 0.0) for row in recent]
        starts_by_gw = {int(row["gameweek"]): row["starts"] for row in totals}
        recent_starts = [min(1.0, starts_by_gw.get(int(row["event"]), 0) / sum(
            item["event"] == row["event"] for item in matches)) for row in recent]
        weights = [0.85 ** (len(recent_minutes) - index - 1) for index in range(len(recent_minutes))]
        denominator = sum(weights)
        mean = min(90.0, sum(value * weight for value, weight in zip(recent_minutes, weights)) / denominator) if denominator else None
        app = min(1.0, sum(weight for value, weight in zip(recent_minutes, weights) if value > 0) / denominator) if denominator else None
        p60 = min(1.0, sum(weight for value, weight in zip(recent_minutes, weights) if value >= 60) / denominator) if denominator else None
        chance, reason = availability(player)
        output[player_id] = {
            "player_id": player_id, "player_code": int(player["code"]),
            "name": (str(player.get("first_name", "")) + " " + str(player.get("second_name", ""))).strip() or str(player["web_name"]),
            "team_id": team_id, "team_name": str(teams[team_id]["name"]),
            "position": positions[int(player["element_type"])], "price": number(player["now_cost"], "price") / 10,
            "minutes": minutes, "actions": actions, "starts": starts, "appearances": appearances,
            "average_minutes": minutes / appearances if appearances else None,
            "rate90": actions * 90 / minutes if minutes else None,
            "hits": sum(row["dc_hit"] for row in observations[player_id]),
            "recent_minutes": recent_minutes, "recent_mean": mean, "appearance_rate": app, "p60_rate": p60,
            "start_rate": sum(value * weight for value, weight in zip(recent_starts, weights)) / denominator if denominator else None,
            "availability": chance, "availability_reason": reason, "news": str(player.get("news") or ""),
            "news_added": player.get("news_added"), "transferred": transferred,
            "last_dc": next((row["dc"] for row in totals if row["gameweek"] == max(history_gws)), None) if history_gws else None,
        }
    source_state = material_state(bootstrap, fixtures)
    snapshot = {
        "version": VERSION, "cutoff": cutoff, "next_gw": next_gw, "deadline": target["deadline_time"],
        "history_gameweeks": history_gws, "excluded_history_gameweeks": sorted(pending_gws),
        "excluded_history_fixture_ids": sorted(int(f["id"]) for f in fixtures
            if f.get("event") in pending_gws),
        "players": output, "teams": teams, "fixtures": fixtures,
        "event_ids": [int(event["id"]) for event in bootstrap["events"]],
        "source_hash": digest(source_state),
        "source_section_hashes": {name: digest(rows) for name, rows in source_state.items()},
        "sources": [API_ROOT + "/bootstrap-static/", API_ROOT + "/fixtures/"]
                   + [API_ROOT + f"/event/{gameweek}/live/" for gameweek in sorted(set(history_gws) | pending_gws)],
        "rules_source": RULE_SOURCE, "projection_method": "Current-season DC/90 times recency-weighted official fixture minutes; Poisson threshold per fixture. Uncalibrated independent estimate.",
    }
    return snapshot


def live_role(snapshot: dict[str, Any], player_id: int) -> dict[str, float]:
    player = snapshot["players"][int(player_id)]
    if player["recent_mean"] is None:
        if player["minutes"] > 0:
            raise RuntimeError(f"Player {player_id}: no current-club minutes evidence; do not fabricate a role")
        return {"mean": 0.0, "app": 0.0, "p60": 0.0, "start": 0.0, "sample": 0}
    return {"mean": player["recent_mean"], "app": player["appearance_rate"], "p60": player["p60_rate"],
            "start": min(player["appearance_rate"], player["start_rate"]),
            "sample": len(player["recent_minutes"])}

def fetch_uncached(route):
    """Read fresh official observations with the shared transport."""
    if route not in ('bootstrap-static/','fixtures/') and not re.fullmatch(r'event/(?:[1-9]|[12][0-9]|3[0-8])/live/',route):
        raise ValueError('unapproved official source route')
    return fetch(route, timeout=25, cache_bust=True)


def capture_role_inputs(*, load=fetch_uncached, clock=lambda:datetime.now(timezone.utc), include_recent_minutes=False, include_bps_history=False, include_phase10_availability=False, include_raw_observations=False, allow_pending_history=False):
    """Brackets complete settled official history with two rounds of fresh reads.
    Return only role/availability/DEFCON evidence. These are not final forecast
    features: rates and BPS, prior/context and phase-10 adjustments remain separate.
    """
    if any(type(flag) is not bool for flag in (include_recent_minutes, include_bps_history, include_phase10_availability, include_raw_observations, allow_pending_history)):
        raise ValueError("Expected a boolean history selection")
    def source(route):
        value=load(route)
        raw,observed,effective=checked_response(lambda _:value,route,now=clock())
        return json.loads(raw),observed,effective,hashlib.sha256(raw).hexdigest()
    def gather(routes):
        with ThreadPoolExecutor(max_workers=4) as pool:return dict(zip(routes,pool.map(source,routes)))
    before=gather(('bootstrap-static/','fixtures/'))
    boot,fix=(before[k][0] for k in ('bootstrap-static/','fixtures/'))
    start=clock()
    rounds,target=coherent_schedule(boot,fix,observed=start)
    if target is None:raise ValueError('no future GW')
    locked=_score_locked_gameweeks(boot)
    pending=_pending_prior_gameweeks(fix,target,locked) if allow_pending_history else set()
    history=sorted({x['event'] for x in _completed_prior_fixtures(fix,target,locked)}-pending)
    routes=[f'event/{gw}/live/' for gw in history]
    pending_routes={gw:f'event/{gw}/live/' for gw in sorted(pending)}
    before.update(gather(routes+list(pending_routes.values())))
    after=gather(tuple(before))
    # Public transfer counters may tick without changing selected mathematical inputs.
    def material(pair):
        b=pair['bootstrap-static/'][0]
        f=pair['fixtures/'][0]
        return (material_state(b,f), b['teams'], b['element_types'],
                [(e['id'],e.get('now_cost'),e.get('web_name'),e.get('news_added')) for e in b['elements']],
                [(e['id'],e.get('is_next')) for e in b['events']])
    if material(before)!=material(after) or any(before[k][3]!=after[k][3] for k in routes+list(pending_routes.values())):
        raise ValueError('official source changed during player evidence capture')
    now=clock()
    if not start<=now<datetime.fromisoformat(rounds[target]['deadline_time'].replace('Z','+00:00')):
        raise ValueError('deadline crossed')
    all_times=[x[2] for batch in (before,after) for x in batch.values()]
    if max(all_times)-min(all_times)>MAX_PAIR_SKEW or now-min(all_times)>MAX_SOURCE_AGE:
        raise ValueError('incoherent source windows')
    snapshot=build_evidence(boot,fix,{g:before[k][0] for g,k in zip(history,routes)},now.isoformat(),
        pending_live_events={g:before[k][0] for g,k in pending_routes.items()} if allow_pending_history else None)
    model_availability = {}
    if include_phase10_availability:
        from ..adapters.day3_phase10_availability import inputs as availability_inputs
        model_availability = availability_inputs(boot)
        if set(model_availability) != set(snapshot['players']):
            raise ValueError("Phase 10 availability and official evidence roster differ")
    rows=[]
    for pid,p in sorted(snapshot['players'].items()):
        try: role=live_role(snapshot,pid)
        except RuntimeError: role=None
        rows.append({'player_id':pid,'player_code':p['player_code'],'team_id':p['team_id'],'position':p['position'],
            'role':role,'season_minutes':p['minutes'],'season_dc':p['actions'],'season_starts':p['starts'],'dc_per90':p['rate90'],
            'availability':p['availability'],'availability_reason':p['availability_reason']})
        if include_phase10_availability:
            original = model_availability[pid]
            if original["player_code"] != p["player_code"] or original["team_id"] != p["team_id"]:
                raise ValueError("Phase 10 availability identity drift")
            rows[-1]["phase10_availability_probability"] = original["availability_probability"]
        if include_recent_minutes:
            rows[-1]['recent_fixture_minutes'] = p['recent_minutes'] if role is not None else None
    fixture_feature_input = {}
    if include_recent_minutes:
        fixture_feature_input["target_fixtures"] = [
            {k: f[k] for k in ("id", "team_h", "team_a", "kickoff_time")}
            for f in snapshot["fixtures"] if f["event"] == target
        ]
    if include_recent_minutes and include_phase10_availability:
        # All future fixtures, including unresolved assignments, from the same
        # bracketed official capture. No prediction is made for an unknown date.
        fixture_feature_input["remaining_fixtures"] = [
            {k: f.get(k) for k in ("id", "event", "team_h", "team_a", "kickoff_time",
                                   "started", "finished")}
            for f in snapshot["fixtures"]
            if f["event"] is None or f["event"] >= target
            or (not f.get("started") and not f.get("finished"))
        ]
    if include_recent_minutes and include_phase10_availability:
        fixture_feature_input["settled_fixtures"] = [
            {"fixture_id": f["id"], "gameweek": f["event"],
             "home_code": snapshot["teams"][f["team_h"]]["code"],
             "away_code": snapshot["teams"][f["team_a"]]["code"],
             "kickoff_time": f["kickoff_time"],
             "home_score": f["team_h_score"], "away_score": f["team_a_score"]}
            for f in _completed_prior_fixtures(fix, target, locked) if f['event'] in history
        ]
    if include_bps_history:
        from ..adapters.day3_bps import FIELDS
        loaded = []
        for gw, route in zip(history,routes):
            for element in before[route][0]["elements"]:
                player = snapshot["players"].get(element["id"])
                if player is None:
                    continue
                loaded.append({"player_code":player["player_code"],"position":player["position"],
                    "gameweek":gw,"stats":{k:element["stats"][k] for k in FIELDS}})
        year = datetime.fromisoformat(rounds[1]["deadline_time"].replace("Z","+00:00")).year
        fixture_feature_input["day3_bps"] = {"season":f"{year}-{(year+1)%100:02}", "settled_rows":loaded}
    if include_raw_observations:
        fixture_feature_input["bootstrap"] = boot
        fixture_feature_input["official_fixtures"] = fix
        fixture_feature_input["settled_events"] = {g:before[k][0] for g,k in zip(history,routes)}
    return {'snapshot_id':digest({'utc':now.isoformat(),'hashes':{k:x[3] for k,x in before.items()}}),
        'target_gw':target,'deadline':snapshot['deadline'],'cutoff':now.isoformat(),
        'source_sha256':{k:x[3] for k,x in before.items()},'history_gws':history,
        'excluded_history_gameweeks':snapshot['excluded_history_gameweeks'],
        'excluded_history_fixture_ids':snapshot['excluded_history_fixture_ids'],
        'stage':'OFFICIAL_DAY3_ROLE_INPUTS_ONLY',
        'unknown_role_count':sum(r['role'] is None for r in rows),'rows':rows, **fixture_feature_input}
