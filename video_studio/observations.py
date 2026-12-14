"""Official-only optional data adapters. No public artifact or repository writes."""
from __future__ import annotations

from vortex.day1_preflight import fetch_json


def positive_id(value, label="ID"):
    if type(value) is not int or value <= 0:
        raise ValueError("Invalid " + label)
    return value


def public_manager(entry_id, gameweek, *, fetch=fetch_json):
    """Load only public, revealed manager records for an explicit entry and GW.

    Never synthesize a hidden squad. Let unavailable or failed public endpoints
    surface to the caller; do not log or persist the returned manager payload.
    """
    entry_id = positive_id(entry_id, "manager ID")
    if type(gameweek) is not int or not 1 <= gameweek <= 38:
        raise ValueError("Invalid Gameweek")
    path = f"/entry/{entry_id}/"
    entry = fetch(path)
    if not isinstance(entry, dict) or entry.get("id") != entry_id:
        raise ValueError("Official manager identity mismatch")
    picks = fetch(path + f"event/{gameweek}/picks/")
    if (not isinstance(picks, dict) or not isinstance(picks.get("entry_history"), dict)
            or picks["entry_history"].get("event") != gameweek):
        raise ValueError("Official manager Gameweek mismatch")
    rows = picks.get("picks")
    if not isinstance(rows, list) or len(rows) != 15:
        raise ValueError("Official manager squad is not available")
    ids = [positive_id(p["element"], "player ID") for p in rows]
    if len(set(ids)) != 15:
        raise ValueError("Duplicate player in manager squad")
    history = fetch(path + "history/")
    transfers = fetch(path + "transfers/")
    if (not isinstance(history, dict) or not isinstance(history.get("current"), list)
            or not isinstance(transfers, list)):
        raise ValueError("Invalid official manager history or transfers")
    return {"entry": entry, "picks": picks, "history": history, "transfers": transfers}


def player_history(player_id, *, fetch=fetch_json):
    player_id = positive_id(player_id, "player ID")
    data = fetch(f"/element-summary/{player_id}/")
    if (not isinstance(data, dict) or not isinstance(data.get("history"), list)
            or any(row.get("element") != player_id for row in data["history"])):
        raise ValueError("Official player history mismatch")
    return data


def price_index(bootstrap):
    result = {}
    for row in bootstrap["elements"]:
        player_id = positive_id(row["id"], "player ID")
        code = positive_id(row["code"], "player code")
        cost = row["now_cost"]
        if type(cost) is not int or cost <= 0 or player_id in result:
            raise ValueError("Invalid or duplicate official player price")
        result[player_id] = (code, cost)
    return result


def observed_price_changes(previous, current, *, previous_season, current_season):
    """Compare two verified same-season snapshots. Integer units are tenths of GBP million.

    The caller must establish timestamps and provenance. No claim that this
    interval is today's change unless its timestamps actually support that.
    """
    if not previous_season or previous_season != current_season:
        raise ValueError("Price comparisons require the same verified season")
    old, new = price_index(previous), price_index(current)
    return [
        {"player_id": player_id, "previous_cost": old[player_id][1],
         "current_cost": cost, "change_tenths_million": cost - old[player_id][1]}
        for player_id, (code, cost) in sorted(new.items())
        if player_id in old and code == old[player_id][0]
        and cost != old[player_id][1]
    ]
