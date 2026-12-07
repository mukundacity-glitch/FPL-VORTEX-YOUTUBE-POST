"""Day 1 adaptive gameweek facts. Pure snapshot consumer; never publishes.

Keep editorial policy separate from FPL scoring and the original forecasting
models. An observed points subtotal is not an official settled manager score.
"""
from __future__ import annotations

from collections import Counter
from datetime import datetime
from .snapshot import digest, instant, index
from vortex.day1_player_hero import verified_full_time

POLICY_VERSION = 1


def _fixture_status(fixture, observed):
    if fixture.get("finished") is True:
        if not all(type(fixture.get(k)) is int and fixture[k] >= 0
                   for k in ("team_h_score", "team_a_score")):
            raise ValueError("Finished fixture without official score")
        return "COMPLETE"
    if verified_full_time(fixture):
        return "FULL_TIME_PROVISIONAL"
    if fixture.get("started") is True:
        return "LIVE"
    kickoff = fixture.get("kickoff_time")
    if kickoff is None:
        return "UNSCHEDULED"
    return "AWAITING_STATUS" if instant(kickoff) <= observed else "SCHEDULED"


def gameweek_context(snapshot):
    """Select focus and preview using official event deadlines, not a fixed GW38.

    Fixtures without an assigned event are retained separately. Missing kickoff
    means unscheduled, not proof of postponement. No results are inferred from
    a past kickoff or from the passage of 90 minutes alone.
    """
    data = snapshot.data
    observed = instant(data["observed_at"])
    events = sorted(data["bootstrap"]["events"],
                    key=lambda event: (instant(event["deadline_time"]), event["id"]))
    past = [e for e in events if instant(e["deadline_time"]) <= observed]
    upcoming = [e for e in events if instant(e["deadline_time"]) > observed]
    review = past[-1] if past else None
    preview = upcoming[0] if upcoming else None
    focus = review or preview
    gw = focus["id"]
    matches = sorted((f for f in data["fixtures"] if f.get("event") == gw),
                     key=lambda f: f["id"])
    states = {f["id"]: _fixture_status(f, observed) for f in matches}
    counts = Counter(states.values())
    completed = counts["COMPLETE"] + counts["FULL_TIME_PROVISIONAL"]
    remaining = [f for f in matches if states[f["id"]] not in
                 {"COMPLETE", "FULL_TIME_PROVISIONAL"}]
    locked = (review is not None and focus.get("finished") is True
              and focus.get("data_checked") is True and completed == len(matches)
              and counts["FULL_TIME_PROVISIONAL"] == 0)
    if locked:
        mode = "FINAL"
    elif counts["LIVE"]:
        mode = "LIVE"
    elif not matches and review is not None:
        mode = "PROVISIONAL"
    elif completed and remaining:
        mode = "PARTIAL"
    elif completed:
        mode = "PROVISIONAL"
    else:
        mode = "PRE_MATCH"
    team_counts = Counter(team for f in matches for team in (f["team_h"], f["team_a"]))
    team_remaining = Counter(team for f in remaining for team in (f["team_h"], f["team_a"]))
    teams = sorted(t["id"] for t in data["bootstrap"]["teams"])
    players = data["bootstrap"]["elements"]
    remaining_by_team = {
        team: [f["id"] for f in remaining if team in (f["team_h"], f["team_a"])]
        for team in teams
    }
    return {
        "policy_version": POLICY_VERSION, "snapshot_id": snapshot.snapshot_id,
        "season": data["season"], "focus_gw": gw,
        "review_gw": review["id"] if review else None,
        "preview_gw": preview["id"] if preview else None,
        "preview_deadline_utc": instant(preview["deadline_time"]).isoformat() if preview else None,
        "season_opening": review is None, "season_closing": preview is None,
        "mode": mode, "score_locked": locked, "blank_gameweek": not matches,
        "fixture_states": states, "completed_count": completed,
        "remaining_count": len(remaining), "live_count": counts["LIVE"],
        "remaining_fixture_ids": [f["id"] for f in remaining],
        "unassigned_fixture_ids": sorted(f["id"] for f in data["fixtures"] if f.get("event") is None),
        "remaining_kickoffs": [
            {"fixture": f["id"], "kickoff": f.get("kickoff_time"), "status": states[f["id"]]}
            for f in remaining
        ],
        "team_fixture_counts": dict(sorted(team_counts.items())),
        "double_or_more_team_ids": sorted(t for t in team_counts if team_counts[t] > 1),
        "blank_team_ids": sorted(t for t in teams if not team_counts[t]),
        "team_remaining_counts": dict(sorted(team_remaining.items())),
        # Current club association only, not a guarantee of selection/appearance.
        "player_remaining_fixtures": {
            p["id"]: remaining_by_team[p["team"]]
            for p in players if remaining_by_team[p["team"]]
        },
        "bonus_may_change": not locked,
        "autosubs_may_change": not locked,
    }


def manager_points(snapshot, context, picks_payload=None):
    """Reconcile observed live points using official supplied multipliers.

    Do not invent an eleven, captaincy substitutions, pending bonus, rank, or
    deductions. Missing/mismatched entry data means no calculated score.
    This is explicitly not a rules-engine prediction of final autosubs.
    """
    result = {"observed_gross": None, "observed_net": None,
              "transfer_cost": None, "official_points": None,
              "official_rank": None, "missing_player_ids": [],
              "provisional": not context["score_locked"]}
    if picks_payload is None or context["review_gw"] is None:
        return result
    if not isinstance(picks_payload, dict):
        raise ValueError("Entry picks must be an official object")
    history = picks_payload.get("entry_history")
    if not isinstance(history, dict) or history.get("event") != context["focus_gw"]:
        raise ValueError("Entry history gameweek mismatch")
    picks = picks_payload.get("picks")
    if not isinstance(picks, list) or len(picks) != 15:
        raise ValueError("Expected fifteen official entry picks")
    by_player = {}
    for pick in picks:
        if not isinstance(pick, dict):
            raise ValueError("Invalid entry pick")
        player, multiplier = pick.get("element"), pick.get("multiplier")
        if (type(player) is not int or player <= 0 or player in by_player
                or type(multiplier) is not int or not 0 <= multiplier <= 3):
            raise ValueError("Invalid or duplicate official entry pick")
        by_player[player] = multiplier
    players = {p["id"] for p in snapshot.data["bootstrap"]["elements"]}
    if not set(by_player).issubset(players):
        raise ValueError("Unknown entry player")
    cost = history.get("event_transfers_cost")
    if type(cost) is int and cost >= 0:
        result["transfer_cost"] = cost
    live = snapshot.data["live"].get(str(context["focus_gw"]))
    if live is not None:
        records = index(live["elements"], "live players")
        missing = []
        gross = 0
        for player, multiplier in by_player.items():
            if not multiplier:
                continue
            points = records.get(player, {}).get("stats", {}).get("total_points")
            if type(points) is not int:
                missing.append(player)
            else:
                gross += points * multiplier
        result["missing_player_ids"] = sorted(missing)
        if not missing:
            result["observed_gross"] = gross
            if result["transfer_cost"] is not None:
                result["observed_net"] = gross - result["transfer_cost"]
    if context["score_locked"]:
        official = history.get("points")
        if type(official) is int:
            result["official_points"] = official
        rank = history.get("overall_rank")
        if type(rank) is int and rank > 0:
            result["official_rank"] = rank
    return result


def status_narration(context, points=None):
    """Verified factual copy for future Ryan/scene integration."""
    gw = context["focus_gw"]
    mode = context["mode"]
    if context["blank_gameweek"]:
        lead = f"Gameweek {gw} has no currently assigned fixtures."
    elif mode == "PRE_MATCH":
        lead = f"Gameweek {gw} has not recorded a verified match in progress or at full time."
    elif mode == "FINAL":
        lead = f"Gameweek {gw} is officially finalized."
    else:
        lead = f"Gameweek {gw} is not yet officially finalized."
    text = (f"{lead} {context['completed_count']} fixtures have reached full time, "
            f"with {context['remaining_count']} fixtures not yet at verified full time.")
    if points:
        if context["score_locked"] and points.get("official_points") is not None:
            text += f" Official gameweek points are {points['official_points']}."
        elif points.get("observed_net") is not None:
            text += (f" Observed provisional net points are {points['observed_net']} "
                     "using the currently supplied multipliers and transfer deductions.")
    if not context["score_locked"]:
        text += " Bonus points, substitutions and overall rank may still change."
    if context["preview_gw"] is None:
        text += " There is no upcoming official gameweek in this season."
    return text


def revision_identity(snapshot, context, *, render_version, picks_payload=None):
    """Stable facts-based candidate identity, independent of retrieval timestamps.

    This is not the upload receipt/lookup integration; retain existing upload
    protections until the renderer binds the identity to its actual inputs.
    """
    if not isinstance(render_version, str) or not render_version.strip():
        raise ValueError("A nonempty render version is required")
    data = snapshot.data
    return digest({
        "policy": POLICY_VERSION, "season": data["season"],
        "review": context["review_gw"], "preview": context["preview_gw"],
        "mode": context["mode"], "fixture_states": sorted(context["fixture_states"].items()),
        "source_content": {path: receipt["sha256"] for path, receipt in data["sources"].items()},
        "entry": picks_payload, "render_version": render_version,
    })
