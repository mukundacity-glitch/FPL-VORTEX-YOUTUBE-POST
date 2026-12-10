"""Offline one-deadline paired, chip-free transfer decision scoring.

Inputs must already be authenticated archived state, plans and FPL outcomes.
This evaluates a single fixed transfer batch and does not prove provenance,
forecast parity, chip planning, future adaptive decisions or promotion.
"""

from collections import Counter
from hashlib import sha256
from itertools import combinations
import json

from ..ingestion.point_in_time import instant
from ..contracts.fpl_scoring import score_manager_picks

SQUAD = {"GK": 2, "DEF": 5, "MID": 5, "FWD": 3}


def number(value, lo=0, hi=None):
    if type(value) is not int or value < lo or hi is not None and value > hi:
        raise ValueError("Invalid integer in benchmark")
    return value


def unique_ids(rows):
    ids = tuple(number(x, 1) for x in rows)
    if len(set(ids)) != len(ids):
        raise ValueError("Repeated player identity")
    return ids


def state_digest(state):
    return sha256(json.dumps(state, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def selling_price(bought, current):
    bought, current = number(bought, 1), number(current, 1)
    return current if current <= bought else bought + (current - bought) // 2


def legal_squad(ids, market, *, carry_existing_club_overflow=False):
    positions = Counter(market[p]["position"] for p in ids)
    clubs = Counter(number(market[p]["club"], 1) for p in ids)
    if positions != SQUAD or (not carry_existing_club_overflow and any(n > 3 for n in clubs.values())):
        raise ValueError("Illegal 15-player squad")


def legal_xi(ids, market):
    roles = Counter(market[p]["position"] for p in ids)
    return len(ids) == 11 and roles["GK"] == 1 and roles["DEF"] >= 3 and roles["FWD"] >= 1


def _lineup(picks, bench, market, outcomes):
    """Use highest-priority appearing reserves consistent with a legal XI."""
    keepers = [p for p in picks if market[p]["position"] == "GK"]
    reserve_keepers = [p for p in bench if market[p]["position"] == "GK"]
    if len(keepers) != 1 or len(reserve_keepers) != 1:
        raise ValueError("Missing starting or reserve goalkeeper")
    start, sub = keepers[0], reserve_keepers[0]
    active_keeper = sub if not outcomes[start]["played"] and outcomes[sub]["played"] else start
    working = tuple(active_keeper if p == start else p for p in picks)
    inactive = tuple(p for p in working if market[p]["position"] != "GK" and not outcomes[p]["played"])
    ordered_bench = tuple(p for p in bench if market[p]["position"] != "GK" and outcomes[p]["played"])
    legal = []
    for count in range(min(len(inactive), len(ordered_bench)) + 1):
        for brought in combinations(ordered_bench, count):
            for taken in combinations(inactive, count):
                candidate = tuple(p for p in working if p not in taken) + brought
                if legal_xi(candidate, market):
                    priority = tuple(p in brought for p in ordered_bench)
                    legal.append((priority, tuple(-p for p in taken), candidate))
    if not legal:
        raise ValueError("No legal substitution outcome")
    return max(legal)[2]


def _list_ids(mapping, id_key):
    ids = unique_ids(row[id_key] for row in mapping)
    return dict(zip(ids, mapping, strict=True))


def _score(plan, state, market, outcome, deadline, observed, *, multiround=False):
    if (plan["state_sha256"] != state_digest(state) or
            not observed <= instant(plan["submitted_at"]) < deadline):
        raise ValueError("Plan did not use the same authenticated pre-deadline state")
    if plan["chip"] is not None and not multiround:
        raise ValueError("This benchmark does not evaluate chips")
    holders = dict(state["squad"])
    seen, incoming = set(), set()
    trades = plan["transfers"]
    if len(trades) > 15:
        raise ValueError("Batch includes unsupported repeat trades")
    cash = number(state["bank_tenths"])
    for trade in trades:
        out, new = number(trade["out"], 1), number(trade["in"], 1)
        if out not in holders or new in holders or out in seen or new in incoming or new not in market:
            raise ValueError("Transfer is not a single net exchange")
        cap = market[out]
        incoming_price = number(market[new]["price_tenths"], 1)
        if cap["position"] != market[new]["position"]:
            raise ValueError("Transfer changes position")
        cash += selling_price(holders[out], cap["price_tenths"]) - incoming_price
        seen.add(out)
        incoming.add(new)
    if cash < 0:
        raise ValueError("Transfer batch exceeds squad budget")
    squad = (set(holders) - seen) | incoming
    legal_squad(squad, market, carry_existing_club_overflow=multiround and not trades)
    picks, bench = unique_ids(plan["xi"]), unique_ids(plan["bench"])
    if len(bench) != 4 or set(picks) & set(bench) or set(picks + bench) != squad or not legal_xi(picks, market):
        raise ValueError("Illegal starting XI or bench")
    captain, vice = number(plan["captain"], 1), number(plan["vice"], 1)
    if captain == vice or captain not in picks or vice not in picks:
        raise ValueError("Illegal captain or vice-captain")
    if not squad <= outcome.keys():
        raise ValueError("Missing official player outcomes")
    lineup = _lineup(picks, bench, market, outcome)
    final_bench = sorted(squad-set(lineup))
    verdict = score_manager_picks(state["season"], lineup, final_bench, captain=captain, vice=vice,
                                  outcomes=outcome, transfers_made=len(trades),
                                  free_transfers=number(state["free_transfers"], 1, 5), chip=plan["chip"])
    verdict.pop("captain_bonus")
    if multiround:
        bought = [[pid,holders[pid] if pid not in incoming else market[pid]["price_tenths"]] for pid in sorted(squad)]
        verdict["post_trade_purchase_prices"] = bought
    return {**verdict, "bank_tenths": cash, "scoring_xi": sorted(lineup)}


def score_transfer_pair(state, incumbent, challenger, settlement, *, receipts):
    """Compare two actions using independently pinned canonical SHA-256 receipts.

    The caller must establish receipt trust from an immutable archive, not
    generate receipts from the input values at scoring time. Transfers are one
    fresh net batch using captured prices; prior same-round trades or real
    order fill prices are outside this one-deadline benchmark.
    """
    gw = number(state["gameweek"], 2, 38)
    if state["season"] != "2026-27" or settlement["season"] != state["season"] or number(settlement["gameweek"], 2, 38) != gw:
        raise ValueError("Wrong season or gameweek")
    deadline, observed = instant(state["deadline"]), instant(state["observed_at"])
    settled = instant(settlement["observed_at"])
    if not observed < deadline < settled or settlement["data_checked"] is not True:
        raise ValueError("Point-in-time state and official settlement required")
    for name, payload, earliest, latest in (
            ("state", state, observed, deadline),
            ("incumbent", incumbent, instant(incumbent["submitted_at"]), deadline),
            ("challenger", challenger, instant(challenger["submitted_at"]), deadline),
            ("settlement", settlement, settled, None)):
        receipt = receipts.get(name, {})
        if receipt.get("sha256") != state_digest(payload):
            raise ValueError(f"Independently pinned {name} digest is missing or inconsistent")
        frozen = instant(receipt["captured_at"])
        if frozen < earliest or latest and frozen >= latest:
            raise ValueError(f"Receipt for {name} was not frozen in the required window")
    if any(instant(receipts["state"]["captured_at"])>instant(p["submitted_at"]) for p in (incumbent,challenger)):
        raise ValueError("Plan was submitted before its state was pinned")
    market = _list_ids(state["market"], "id")
    if any(row["position"] not in SQUAD or number(row["price_tenths"], 1) < 1 for row in market.values()):
        raise ValueError("Invalid archived player market")
    holder_ids = unique_ids(pid for pid, _ in state["squad"])
    if set(holder_ids) - market.keys():
        raise ValueError("Starting players missing from market")
    for _, cost in state["squad"]:
        number(cost, 1)
    legal_squad(holder_ids, market)
    outcomes = _list_ids(settlement["players"], "id")
    for row in outcomes.values():
        if (type(row["points"]) is not int or type(row["played"]) is not bool or
                number(row["minutes"]) > 0 and not row["played"] or
                not row["played"] and row["points"] != 0):
            raise ValueError("Invalid outcome or participation evidence")
    a, b = (_score(p, state, market, outcomes, deadline, observed) for p in (incumbent, challenger))
    return {"status": "research_only_single_deadline", "promotion_allowed": False,
            "gameweek": gw, "incumbent": a, "challenger": b,
            "challenger_gain_after_hits": b["net_points"] - a["net_points"]}
