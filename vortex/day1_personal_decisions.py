"""Presentation-only binding from private MY-FPL-DATA decisions to Day 1."""
from math import isfinite


def bind_personal_decisions(prepared, private_doc):
    """Only bind a retrieved private result from the exact same forecast run."""
    receipt = prepared["provenance"]
    if private_doc.get("schema_version") != 1 or private_doc.get("scope") != "private_manager_no_chips_single_transfer":
        raise ValueError("Unexpected personal decision contract")
    for key in ("season", "forecast_sha256", "run_id", "engine_commit", "target_deadline"):
        if private_doc.get(key) != receipt[key]:
            raise ValueError("Personal decision edition mismatch")
    gw = receipt["start_gameweek"]
    if private_doc.get("gameweek") != gw:
        raise ValueError("Personal decision gameweek mismatch")
    plans = private_doc["hold_lineups"]
    if not plans or plans[0]["gameweek"] != gw:
        raise ValueError("Missing personal lineup for the upcoming gameweek")
    plan = plans[0]
    xi, bench = plan["xi"], plan["bench"]
    ids = set(xi+bench)
    if len(xi) != 11 or len(bench) != 4 or len(ids) != 15 or min(ids) <= 0:
        raise ValueError("Invalid personal XI or bench")
    captain, vice = plan["captain_id"], plan["vice_captain_id"]
    if captain == vice or not {captain, vice} <= set(xi):
        raise ValueError("Invalid personal captaincy")
    rows = []
    for option in private_doc["transfer_options"]:
        gain = option["net_expected_gain"]
        if (option["out_player_id"] not in ids or option["in_player_id"] in ids or option["in_player_id"] <= 0
                or type(gain) not in (int,float) or not isfinite(gain) or gain <= 0):
            raise ValueError("Invalid personal transfer recommendation")
        rows.append({key:option[key] for key in ("out_player_id","in_player_id","net_expected_gain",
                                                 "hit_points","bank_after_tenths")})
    return {
        "recommended_lineup": [{"player_id": pid} for pid in xi],
        "bench_order": [{"player_id": pid} for pid in bench],
        "captain_rankings": [{"player_id": captain, "role": "captain"},
                             {"player_id": vice, "role": "vice_captain"}],
        "transfer_shortlist": rows,
    }
