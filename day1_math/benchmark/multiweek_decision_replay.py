"""Paired 2026/27 multiweek replay with verified pre-deadline decisions.

This is not an optimiser or a forecast producer. The verifier requires
independently timestamped source receipts. Creating timestamps after the fact
does not constitute historical manager evidence.
"""

from ..ingestion.point_in_time import instant
from .transfer_replay import (
    SQUAD, _list_ids, _score, legal_squad, number, state_digest, unique_ids,
)

CHIPS = {"wildcard", "free_hit", "bench_boost", "triple_captain"}
HALF2 = 20


def _receipt(receipt, payload, *, earliest, before=None):
    if receipt.get("sha256") != state_digest(payload):
        raise ValueError("Missing or inconsistent independently pinned decision evidence")
    when = instant(receipt["captured_at"])
    if when < earliest or (before is not None and when >= before):
        raise ValueError("Decision evidence was captured outside its required window")
    return when


def _chips(entries, *, before):
    history = []
    slots = set()
    for row in entries:
        chip, played = row["chip"],number(row["gameweek"],1,38)
        if (chip not in CHIPS or played>=before or (chip in ("free_hit","wildcard") and played==1)
                or (chip,played>=HALF2) in slots or any(previous==played for _,previous in history)):
            raise ValueError("Invalid prior chip history")
        slots.add((chip,played>=HALF2))
        history.append((chip,played))
    free_hits={gw for chip,gw in history if chip=="free_hit"}
    if any(gw-1 in free_hits for gw in free_hits):
        raise ValueError("Free Hits cannot be played in consecutive gameweeks")
    return sorted(history,key=lambda x:x[1])


def _state(s):
    return (tuple(sorted((number(pid,1),number(price,1)) for pid,price in s["squad"])),
            number(s["bank_tenths"]),number(s["free_transfers"],1,5),
            tuple(_chips(s["used_chips"],before=s["gameweek"])))


def _outcome(settlement):
    out = _list_ids(settlement["players"],"id")
    for row in out.values():
        if (type(row["points"]) is not int or type(row["played"]) is not bool or
                (number(row["minutes"])>0 and not row["played"]) or
                (not row["played"] and row["points"]!=0)):
            raise ValueError("Invalid settled player outcomes")
    return out


def _step(state, plan, market, result, cutoff, observation):
    gw = state["gameweek"]
    old,bank,free,history = _state(state)
    chip = plan["chip"]
    if chip is not None:
        history=tuple(_chips([dict(chip=c,gameweek=n) for c,n in history]+[
            dict(chip=chip,gameweek=gw)],before=gw+1))
    if chip in ("free_hit","wildcard") and not plan["transfers"]:
        raise ValueError("No confirmed acquisition in recorded chip round")
    verdict=_score(plan,state,market,result,cutoff,observation,multiround=True)
    next_team=tuple(tuple(row) for row in verdict.pop("post_trade_purchase_prices"))
    if chip=="free_hit":
        next_team,next_bank=old,bank
    else:
        next_bank=verdict["bank_tenths"]
    next_free = free if chip in ("free_hit","wildcard") else min(5,max(0,free-len(plan["transfers"]))+1)
    next_state = (next_team,next_bank,next_free,history)
    return dict(**verdict,gameweek=gw,chip=chip,next_bank_tenths=next_bank,next_free_transfers=next_free),next_state


def replay(rounds):
    """Replay distinct strategies on shared markets and settlements with continuity.

    Each record supplies market, settlement, incumbent/challenger state and plan,
    plus separately trusted receipts for all six objects. Only consecutive
    gameweeks/deadlines from one season are accepted. Assumes the manager was
    already entered and uses a single legal net transfer batch per gameweek.
    """
    if not isinstance(rounds,(list,tuple)) or len(rounds)<2:
        raise ValueError("A multiweek replay requires at least two rounds")
    handlers=("incumbent","challenger")
    states,results={}, {key:[] for key in handlers}
    previous_gw=previous_deadline=None
    for record in rounds:
        market_doc,settlement,receipts=(record[k] for k in ("market","settlement","receipts"))
        gw=number(market_doc["gameweek"],2,38)
        cutoff,observation=map(instant,(market_doc["deadline"],market_doc["observed_at"]))
        settled=instant(settlement["observed_at"])
        if (market_doc["season"]!="2026-27" or settlement["season"]!=market_doc["season"]
                or settlement["gameweek"]!=gw or settlement["data_checked"] is not True
                or settlement["finished"] is not True
                or not observation<cutoff<settled or
                (previous_gw is not None and (gw!=previous_gw+1 or not previous_deadline<=observation<cutoff))):
            raise ValueError("Expected consecutive pre-deadline markets and official settled rounds")
        market_receipt=_receipt(receipts["market"],market_doc,earliest=observation,before=cutoff)
        _receipt(receipts["settlement"],settlement,earliest=settled)
        lookup = _list_ids(market_doc["players"],"id")
        for p in lookup.values():
            if p["position"] not in SQUAD:
                raise ValueError("Invalid archived player position")
            number(p["price_tenths"],1)
            number(p["club"],1)
        settled_rows = _outcome(settlement)
        for path in handlers:
            state,plan=record[path]["state"],record[path]["plan"]
            since,submitted=map(instant,(state["observed_at"],plan["submitted_at"]))
            if (state["season"]!=market_doc["season"] or state["gameweek"]!=gw
                    or instant(state["deadline"])!=cutoff or state["market"]!=market_doc["players"]
                    or not market_receipt<=since<=submitted<cutoff):
                raise ValueError("Strategy state/plan did not use the same dated market")
            state_at=_receipt(receipts[path+"_state"],state,earliest=since,before=cutoff)
            if state_at>submitted:
                raise ValueError("Plan was submitted before its state was pinned")
            _receipt(receipts[path+"_plan"],plan,earliest=max(submitted,state_at),before=cutoff)
            ids = unique_ids(pid for pid,_ in state["squad"])
            if not set(ids)<=lookup.keys():
                raise ValueError("Starting squad missing from archived market")
            # If FPL club assignments changed, carried ownership can briefly
            # exceed three from a club. A nonempty trade must restore legality.
            # The first starting squad is still required to be normally legal.
            legal_squad(ids,lookup,carry_existing_club_overflow=previous_gw is not None)
            current = _state(state)
            if not previous_gw and path=="challenger" and current!=start:
                raise ValueError("Paired strategies must have the same initial manager state")
            if previous_gw and states[path]!=current:
                raise ValueError("Manager state transition does not follow the previous round")
            if not previous_gw and path=="incumbent":
                start=current
            verdict,states[path]=_step(state,plan,lookup,settled_rows,cutoff,since)
            results[path].append(verdict)
        previous_gw,previous_deadline=gw,cutoff
    totals={path:sum(x["net_points"] for x in rows) for path,rows in results.items()}
    return dict(status="research_only_multiweek",promotion_allowed=False,
                first_gameweek=rounds[0]["market"]["gameweek"],last_gameweek=previous_gw,
                rounds=results,net_points=totals,challenger_gain=totals["challenger"]-totals["incumbent"])
