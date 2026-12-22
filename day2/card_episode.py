"""Content-only Day 2 planning; use existing output and publishing contracts."""
from collections import defaultdict
from pathlib import Path
import json
from .private_preview import load_verified, card_models
from .buy_evidence import build_player_evidence
from .expert_panel import parse_panel, shortlist
from .voice import speak_delivery

def planning(root, forecast, panel):
    manifest, data = load_verified(root)
    gw = manifest["next_gameweek"]
    evidence = parse_panel(panel, data["bootstrap"], gw)
    chosen = shortlist(evidence)
    profiles = build_player_evidence(root, manifest, [p for p,_ in chosen])
    cards = card_models(manifest,data,profiles,chosen)
    weekly = defaultdict(dict)
    for r in forecast["tables"]["player_gameweek"]:
        if gw <= r["gameweek"] < gw+5:
            weekly[r["player_id"]][r["gameweek"]] = r
    for card in cards:
        pid = card["player"]["id"]
        horizon = weekly[pid]
        if set(horizon)!=set(range(gw,min(39,gw+5))) or any(r["coverage"]!="complete" for r in horizon.values()):
            raise ValueError(f"Missing complete forecast for {pid}")
        card["next_projection"] = horizon[gw]
        for wk in card["upcoming"]:
            wk["xpts"] = horizon[wk["gameweek"]]["gameweek_expected_points"]
        card["next_five_xpts"] = sum(r["gameweek_expected_points"] for r in horizon.values())
        card["support"] = evidence["players"][pid]
    scripts=[script(c,profiles[c["player"]["id"]],cards) for c in cards]
    return manifest, data, evidence, cards, scripts

def fmt(x, digits=1):
    return f"{x:.{digits}f}" if x is not None else None

def club_spoken(name):
    return {"Man Utd":"Manchester United","Man City":"Manchester City","Spurs":"Tottenham Hotspur",
            "Nott'm Forest":"Nottingham Forest","Newcastle":"Newcastle United","Wolves":"Wolverhampton Wanderers"}.get(name,name)

def script(c,p,cards):
    """Owner's Buy / Hold / Sell storytelling beats, populated only from the card evidence."""
    category=c["category"]; name=p["spoken_name"]; games=p["last_appearances"]
    n=len(games); obs=p["last_appearance_totals"]; pr=c["next_projection"]; gw=c["next_gameweek"]
    next_points=pr["gameweek_expected_points"]; mins=pr["expected_minutes"]
    price=fmt(p["price_m"]); own=p["ownership_pct"]
    xgi=obs.get("expected_goal_involvements"); pts=obs.get("total_points"); recent_mins=obs.get("minutes")
    season=p["settled_totals"]; points=season.get("total_points"); starts=obs.get("starts")
    matches=c["upcoming"][0]["matches"] if c["upcoming"] else []
    fxs=" and ".join(club_spoken(m["opponent"])+(" at home" if m["home"] else " away") for m in matches)
    next_phrase=f"Next up: {fxs}." if fxs else "He has no scheduled fixture in the next gameweek."
    if len(c["upcoming"])>1:
        future=c["upcoming"][1]["matches"]
        if future:
            next_phrase+=" After that, "+ " and ".join(club_spoken(m["opponent"])+(" at home" if m["home"] else " away") for m in future)+"."
    projected=f"I project {fmt(next_points)} points and {fmt(mins,0)} minutes in gameweek {gw}, with {fmt(c['next_five_xpts'])} expected points over the next {len(c['upcoming'])} gameweeks."
    recent=f"He earned {fmt(pts,0)} points across his last {n} completed appearances." if pts is not None and n else "Recent match evidence is incomplete."
    if xgi is not None and p["position"] in ("MID","FWD"):
        recent+=f" He had {fmt(xgi)} expected goal involvements."
    if recent_mins is not None and n:
        recent+=f" He played {fmt(recent_mins,0)} minutes"
        if starts is not None:
            recent+=f" with {fmt(starts,0)} recorded starts"
        recent+="."
    risky=mins<55 or p["squad_status"] not in ("a",None)
    votes=c["support"][category]
    mixed="SELL" in c["support"] and "HOLD" in c["support"]
    sparse=votes["support"]<3
    if category=="BUY":
        intro=f"If you're looking for a {c['position_name'].lower()} this week, {name} is a player I'd consider at {price} million."
        value=f"For that price, he has {fmt(points,0)} points through the last settled round." if points is not None else ""
        if own is not None:
            value+=f" He's owned by {fmt(own)} percent of managers."
        if risky:
            closing="So my plan is to wait for positive team news. Buy only if his expected minutes improve and he upgrades your starting eleven."
        elif sparse or mixed:
            closing="I'd consider the move if he improves your starting eleven, but I'd wait until team news. Don't take a points hit just to chase a recent return."
        else:
            closing="So the plan is simple. Buy if he improves your starting eleven and fits your budget. If this is just a sideways transfer for a four-point hit, save it."
        beats=[intro,value,recent,next_phrase,projected,closing]
    elif category=="HOLD":
        intro=f"I'd hold {name} this week."
        hard=any(m.get("fpl_fdr",0) and m["fpl_fdr"]>=4 for m in matches)
        context="Yes, the next fixture is tough. But one hard fixture isn't enough reason to sell." if hard else "Don't sell a player just because of one game."
        closing=("If you have a stronger starter, bench him and save the transfer. Revisit if his minutes or availability drop."
                 if risky or sparse or mixed else "If you have a stronger starter this week, bench him. Keep him while the minutes and underlying numbers justify it. Save the transfer.")
        beats=[intro,context,recent,next_phrase,projected,closing]
    else:
        intro=f"I'd review {name} for a sale, but only if the move makes another part of my team better."
        value=f"The issue is the investment: {price} million" + (f" for {fmt(points,0)} points through the last settled round." if points is not None else ".")
        if risky:
            value+=" With the current expected minutes or availability, there's a risk he cannot deliver a full game."
        else:
            value+=" He may still start, so I wouldn't sell him just because he blanked."
        alts=[a for a in cards if a["category"]=="BUY" and a["player"]["element_type"]==c["player"]["element_type"] and a["price_m"]<c["price_m"] and a["next_projection"]["expected_minutes"]>=55]
        alt=max(alts,key=lambda a:a["next_five_xpts"],default=None)
        compare=""
        if alt:
            compare=f"So ask one question: what could you do with that money? {alt['display_name']} is one cheaper way to release {fmt(c['price_m']-alt['price_m'])} million at list prices."
            if alt["next_five_xpts"]<c["next_five_xpts"]:
                compare+=" He has a lower five-gameweek projection, so the second upgrade needs to compensate for that."
        closing="Sell only if the move improves your team and the transfer cost is justified. If the spare money would sit in the bank and he is expected to start, keep him."
        if sparse:
            closing="This is a low-confidence sale candidate. "+closing
        beats=[intro,value,recent,next_phrase,projected,compare,closing]
    return speak_delivery(" ".join(x for x in beats if x))
