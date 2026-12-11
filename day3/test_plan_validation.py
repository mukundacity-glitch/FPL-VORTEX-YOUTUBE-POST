import pytest

from day3.plan_validation import validate_plan


@pytest.fixture
def squad():
    players = {
        i: {"team_id": (i - 1) // 3 + 1, "position": position}
        for i, position in enumerate(["GK"] * 2 + ["DEF"] * 5 + ["MID"] * 5 + ["FWD"] * 3, 1)
    }
    summary = {
        "current_squad_ids": list(players), "projected_score": 55.0, "bench_xpts": 8.0,
        "bank": 0.5, "captain_id": 10, "vice_id": 11, "transfers_used": 0, "transfer_cost": 0,
        "chip": "NONE", "free_transfers": "5", "next_gameweek_free_transfers": "5",
    }
    return summary, players


def test_roll_caps_free_transfer_bank(squad):
    validate_plan(*squad, roll=True)


def test_transfer_cost_reconciles_against_two_moves_and_one_free_transfer(squad):
    summary, players = squad
    players[16] = {"team_id": 6, "position": "FWD"}
    players[17] = {"team_id": 6, "position": "FWD"}
    summary.update(final_squad_ids=[*range(1, 14), 16, 17], transfers_used=2,
                   effective_free_transfers=1, transfer_cost=4, next_gameweek_free_transfers=1)
    validate_plan(summary, players, roll=False)
    summary["transfer_cost"] = 0
    with pytest.raises(ValueError, match="cost"):
        validate_plan(summary, players, roll=False)


@pytest.mark.parametrize(("field", "value", "match"), [
    ("bank", -0.1, "budget"),
    ("projected_score", float("nan"), "non-finite"),
    ("current_squad_ids", [1] * 15, "distinct"),
])
def test_invalid_plan_blocks_delivery(squad, field, value, match):
    summary, players = squad
    summary[field] = value
    with pytest.raises(ValueError, match=match):
        validate_plan(summary, players, roll=True)
