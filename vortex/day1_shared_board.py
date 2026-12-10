"""Map a validated shared forecast edition to the existing Day 1 Value Board."""
from vortex.day1_value_board import build_value_board


def build_shared_board(prepared):
    """Consume the master squad and weekly forecasts; never run a local optimizer."""
    inputs = prepared["value_board"]
    provenance = prepared["provenance"]
    if inputs["gameweek"] != provenance["start_gameweek"] or not inputs["canonical_weekly_plans"]:
        raise ValueError("Value Board gameweek or canonical lineup plan missing")
    board = build_value_board(**inputs)
    players = {p["id"]: p for p in inputs["squad"]}
    current = {
        r["player_id"]: r for r in inputs["forecasts"]
        if r["gameweek"] == inputs["gameweek"]
    }
    teams = inputs["teams"]
    for row in [*board["starters"], *board["bench"]]:
        pid = row["id"]
        row["photoCode"] = players[pid]["code"]
        if "transfers_in_event" in players[pid]:
            row["transfersIn"] = players[pid]["transfers_in_event"]
        if type(row["photoCode"]) is not int or row["photoCode"] <= 0:
            raise ValueError(f"Missing official portrait code for player {pid}")
        row["clubSpeechName"] = teams[row["teamId"]]["name"]
        row["expectedMinutesNextGW"] = current[pid]["expected_minutes"]
        for tile in row["fixtures"]:
            tile["opponentSpeechName"] = teams[tile["opponentId"]]["name"]
    board["dataOrigin"] = "MY-FPL-DATA shared forecast edition"
    board["forecastProvenance"] = {
        key: provenance[key] for key in (
            "forecast_sha256", "engine_commit", "run_id", "season",
            "start_gameweek", "through_gameweek", "calculated_at",
        )
    }
    board["personalized"] = False
    return board
