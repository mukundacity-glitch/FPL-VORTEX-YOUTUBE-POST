"""Reconcile the notebook's selected transfer or roll plan before delivery."""
from collections import Counter
from math import isfinite


SQUAD_POSITIONS = Counter({"GK": 2, "DEF": 5, "MID": 5, "FWD": 3})


def validate_plan(summary, players, *, roll: bool) -> None:
    ids = [int(pid) for pid in summary.get("final_squad_ids", summary["current_squad_ids"])]
    if len(ids) != 15 or len(set(ids)) != 15 or any(pid not in players for pid in ids):
        raise ValueError("Day 3 plan requires 15 distinct official FPL players")
    if Counter(players[pid]["position"] for pid in ids) != SQUAD_POSITIONS:
        raise ValueError("Day 3 plan has an invalid squad position split")
    if max(Counter(players[pid]["team_id"] for pid in ids).values()) > 3:
        raise ValueError("Day 3 planned squad exceeds the three-player club cap")
    if any(not isfinite(float(summary[field])) for field in ("projected_score", "bench_xpts", "bank")):
        raise ValueError("Day 3 plan contains non-finite totals")
    if float(summary["bank"]) < 0:
        raise ValueError("Day 3 plan exceeds its available budget")
    if summary["captain_id"] == summary["vice_id"] or not {summary["captain_id"], summary["vice_id"]} <= set(ids):
        raise ValueError("Day 3 captain and vice-captain must be distinct squad members")
    transfers, hit = int(summary["transfers_used"]), int(summary["transfer_cost"])
    free = summary.get("effective_free_transfers", summary.get("free_transfers"))
    if roll and (transfers or hit or summary["chip"] != "NONE"):
        raise ValueError("Day 3 ROLL requires zero transfers, zero hit and no active chip")
    if not roll:
        previous = {int(pid) for pid in summary["current_squad_ids"]}
        if not 1 <= transfers <= 5 or len(previous - set(ids)) != transfers or len(set(ids) - previous) != transfers:
            raise ValueError("Day 3 transfer count does not match the squads")
    if free is not None and str(free).isdigit():
        free = int(free)
        if not 0 <= free <= 5 or hit != 4 * max(0, transfers - free):
            raise ValueError("Day 3 transfer cost does not match verified free transfers")
        if int(summary["next_gameweek_free_transfers"]) != min(5, max(0, free - transfers) + 1):
            raise ValueError("Day 3 free transfer banking does not reconcile")
