"""Content-only Day 2 planning; use existing output and publishing contracts."""
from collections import defaultdict
from pathlib import Path
import json
from .private_preview import load_verified, card_models
from .buy_evidence import build_player_evidence
from .expert_panel import parse_panel, shortlist
from .voice import speak_delivery
from .zero_stats import recent_line, qualitative_news, status_evidence, numeric
from .decision_scripts import live_fields, last_three, sale_variants, hold_variants

def withhold_late_flags(evidence, flagged):
    """A player hurt after the forecast has stale xPts, so cannot be a Buy or Hold."""
    withheld=[]
    for pid in flagged:
        calls=evidence["players"].get(pid,{})
        for section in [s for s in calls if s.upper() in ("BUY","HOLD")]:
            del calls[section]
            withheld.append({"player_id":pid,"section":section})
        if pid in evidence["players"] and not calls:
            del evidence["players"][pid]
    if withheld:
        print("[DAY 2] Withheld from Buy/Hold, flagged after the forecast:",
              ", ".join(f"{w['player_id']} ({w['section']})" for w in withheld))
    return withheld

def planning(root, forecast, panel, official_bootstrap=None):
    manifest, data = load_verified(root)
    gw = manifest["next_gameweek"]
    evidence = parse_panel(panel, data["bootstrap"], gw)
    evidence["withheld"] = withhold_late_flags(evidence, manifest.get("late_flags", []))
    chosen = shortlist(evidence)
    profiles = build_player_evidence(root, manifest, [p for p,_ in chosen])
    cards = card_models(manifest,data,profiles,chosen)
    weekly = defaultdict(dict)
    for r in forecast["tables"]["player_gameweek"]:
        if gw <= r["gameweek"] < gw+5:
            weekly[r["player_id"]][r["gameweek"]] = r
    official={r["id"]:r for r in (official_bootstrap or {}).get("elements",[])}
    cutoff_gws=set(manifest["finished_gameweeks"][-5:])
    starts=[f["kickoff_time"] for f in data["fixtures"] if f["event"] in cutoff_gws and f.get("kickoff_time")]
    recent_window_start=min(starts) if starts else None
    for card in cards:
        pid = card["player"]["id"]
        card["availability_evidence"]=qualitative_news(card,official.get(pid))
        card["live_sell_fields"]=live_fields(card,official.get(pid))
        allowed=card["live_sell_fields"]
        arrived,departed=allowed.get("transfers_in_event"),allowed.get("transfers_out_event")
        if type(arrived) is int and type(departed) is int and min(arrived,departed)>=0:
            card["transfers"]={"in":arrived,"out":departed}
        # The newest availability overlay is identity-bound; historical totals,
        # price, ownership and forecasts remain the verified master values.
        for k in ("status","chance_of_playing_next_round","news","news_added"):
            if k in allowed:card["player"][k]=allowed[k]
        if "status" in allowed:profiles[pid]["squad_status"]=allowed["status"]
        if "chance_of_playing_next_round" in allowed:profiles[pid]["availability_flag_pct"]=allowed["chance_of_playing_next_round"]
        from .buy_evidence import complete_sum
        yellows=[numeric(row["stats"].get("yellow_cards")) for week in data["history"].values()
                 for row in week if row["id"]==pid]
        card["settled_yellow_cards"]=complete_sum(yellows)
        card["last_three"]=last_three(data,manifest,pid)
        card["recent_window_start"]=recent_window_start
        horizon = weekly[pid]
        if set(horizon)!=set(range(gw,min(39,gw+5))) or any(r["coverage"]!="complete" for r in horizon.values()):
            raise ValueError(f"Missing complete forecast for {pid}")
        card["next_projection"] = horizon[gw]
        for wk in card["upcoming"]:
            wk["xpts"] = horizon[wk["gameweek"]]["gameweek_expected_points"]
        card["next_five_xpts"] = sum(r["gameweek_expected_points"] for r in horizon.values())
        card["support"] = evidence["players"][pid]
    from .research_stories import research_batch, episode_stories
    evidence["research_notes"] = research_batch(cards,profiles,data,manifest)
    from .story_structure import order_within_sections
    cards=order_within_sections(cards,profiles)
    scripts=episode_stories(cards,profiles)
    return manifest, data, evidence, cards, scripts

def fmt(x, digits=1):
    return f"{x:.{digits}f}" if x is not None else None

def club_spoken(name):
    return {"Man Utd":"Manchester United","Man City":"Manchester City","Spurs":"Tottenham Hotspur",
            "Nott'm Forest":"Nottingham Forest","Newcastle":"Newcastle United","Wolves":"Wolverhampton Wanderers"}.get(name,name)

def episode_scripts(cards, profiles):
    """Apply the owner's ranked BUY templates; all other beats stay intact."""
    result=[]
    buy_rank=0; sell_rank=0; hold_rank=0
    for c in cards:
        p=profiles[c["player"]["id"]]
        if c["category"]=="BUY":
            buy_rank+=1
            if buy_rank==1:
                result.append(first_buy_script(c,p))
                continue
            if 2<=buy_rank<=10:
                result.append(ranked_buy_script(c,p,buy_rank))
                continue
        if c["category"]=="SELL":
            sell_rank+=1
            d,variants=sale_variants(c,p,sell_rank)
            c["decision_verdict"]=d["verdict"];c["decision_kind"]=d["kind"]
            c["narration_variants"]=variants; c["narration_limit"]=18
            result.append(variants[0]);continue
        if c["category"]=="HOLD":
            hold_rank+=1
            d,variants=hold_variants(c,p,hold_rank)
            c["decision_verdict"]=d["verdict"];c["decision_kind"]=d["kind"]
            c["narration_variants"]=variants; c["narration_limit"]=12
            result.append(variants[0]);continue
        result.append(script(c,p,cards))
    return result


def fixture_list(c):
    rows=c["upcoming"]
    fixtures=[]
    for week in rows:
        matches=week["matches"]
        label=" and ".join(club_spoken(m["opponent"])+(" at home" if m["home"] else " away") for m in matches)
        fixtures.append(label or f"a blank in gameweek {week['gameweek']}")
    if not fixtures:raise ValueError("BUY card has no upcoming gameweek data")
    return ", ".join(fixtures[:-1])+(", and " if len(fixtures)>2 else " and ")+fixtures[-1] if len(fixtures)>1 else fixtures[0]


def season_value(p,first=False,season=False):
    points,ownership=p["settled_totals"].get("total_points"),p.get("ownership_pct")
    base=f"He's on {fmt(points,0)} points "+("this season" if season else "through the last settled round") if points is not None else "His settled points total is unavailable"
    if ownership is None:return base+"; current ownership is unavailable."
    return base+(f", and {fmt(ownership)} percent of managers own him." if first else f" and is owned by {fmt(ownership)} percent of managers.")


def projection(c,first=False,horizon_suffix=True):
    pr=c["next_projection"];horizon=len(c["upcoming"])
    lead="I'm projecting" if first else "My model projects"
    return f"{lead} {fmt(pr['gameweek_expected_points'])} points and {fmt(pr['expected_minutes'],0)} minutes in gameweek {c['next_gameweek']}, and {fmt(c['next_five_xpts'])} expected points over the next {horizon}"+(" gameweeks." if horizon_suffix else ".")


def first_buy_script(c,p):
    """Owner's first BUY template; recent figures use the global zero-stat rule."""
    if c["category"]!="BUY":raise ValueError("First BUY template requires a BUY")
    original=[
        f"Over the next {len(c['upcoming'])} gameweeks, the fixtures are {fixture_list(c)}.",
        f"If you're after a {c['position_name'].lower()} this week, {p['spoken_name']} is the one I'd look at, at {fmt(p['price_m'])} million.",
        season_value(p,first=True),
        recent_line(c,p),
        projection(c,first=True,horizon_suffix=False),
        "The plan is simple. If he upgrades your starting eleven and fits your budget, buy him. If it's a sideways move that costs you a four-point hit, save it.",
    ]
    return speak_delivery(" ".join(original))


def ranked_buy_script(c,p,rank):
    if c["category"]!="BUY" or not 2<=rank<=10:raise ValueError("Unsupported ranked BUY template")
    if rank==5:
        return fifth_buy_script(c,p)
    if 6<=rank<=10:
        return later_buy_script(c,p,rank)
    pos,name,price=c["position_name"].lower(),p["spoken_name"],fmt(p["price_m"])
    start=(f"My next {pos} target is {name}, priced at {price} million." if rank==3 else
           f"If you're looking for a {pos} this week, {name} is a player I'd consider at {price} million.")
    closing={2:"If he improves your starting eleven and fits your budget, make the move. If it's a sideways transfer that costs a four-point hit, save it.",
             3:"If he upgrades your starting eleven and fits your budget, make the move. If it's a sideways swap that costs a four-point hit, hold.",
             4:"I'd consider the move if he improves your starting eleven, but I'd wait until team news. Don't take a points hit just to chase a recent return."}[rank]
    beats=[f"The next {len(c['upcoming'])} fixtures are {fixture_list(c)}.", start,
           season_value(p,season=rank==3),recent_line(c,p),
           projection(c,horizon_suffix=rank!=3),closing]
    return speak_delivery(" ".join(beats))


def fifth_buy_script(c,p):
    pr=c["next_projection"]; minutes=pr["expected_minutes"]; own=p.get("ownership_pct")
    horizon=len(c["upcoming"])
    start=f"The player is {p['spoken_name']}. He's a {c['position_name'].lower()} at just {fmt(p['price_m'])} million"
    if own is not None and own<10:
        start+=f", and only {fmt(own)} percent of managers have him. That's a real edge."
    elif own is not None:
        start+=f", and {fmt(own)} percent of managers have him."
    else:start+="."
    points=p["settled_totals"].get("total_points")
    value=f"He's already on {fmt(points,0)} points through the last settled round." if points is not None else "His settled points total is unavailable."
    if minutes==0:
        minutes_note="Be aware, my model has no projected minutes for him, so wait for his role to improve."
    elif minutes<70:
        precision=1 if round(minutes)>=70 else 0
        minutes_note=f"Be aware, my model has him at only {fmt(minutes,precision)} minutes, so he may be taken off early. That's the trade-off."
    else:
        minutes_note=f"And he's projected for {fmt(minutes,0)} minutes, so the role looks solid."
    projected=f"My model projects {fmt(pr['gameweek_expected_points'])} points in gameweek {c['next_gameweek']}, and {fmt(c['next_five_xpts'])} expected points across the next {horizon}. {minutes_note}"
    return speak_delivery(" ".join([
        f"This is the pick that could quietly make your week. Look at the next {horizon} fixtures: {fixture_list(c)}.",
        start,value,recent_line(c,p,wording="delivered"),projected,
        "So here's my call. If he improves your starting eleven and fits your budget, go for it. If it's a sideways move that costs you a four-point hit, don't. Save the transfer.",
    ]))


def needs_team_news(c,p):
    import re
    text,status,_=status_evidence(c,p)
    chance=numeric(p.get("availability_flag_pct"))
    return status!="a" or (chance is not None and chance<100) or bool(
        re.search(r"\b(assess\w*|doubt\w*|uncertain|late test|fitness test|wait and see)\b",text))


def later_buy_script(c,p,rank):
    if c["category"]!="BUY" or rank not in (6,7,8,9,10):raise ValueError("Invalid later BUY rank")
    h=len(c["upcoming"]); schedule=fixture_list(c)
    ordinary=all(len(w["matches"])==1 for w in c["upcoming"])
    matches_word="matches" if ordinary else "gameweeks"
    pos,name,price=c["position_name"].lower(),p["spoken_name"],fmt(p["price_m"])
    points,own=p["settled_totals"].get("total_points"),p.get("ownership_pct")
    point_text=fmt(points,0) if points is not None else None
    ownership=fmt(own) if own is not None else None
    if point_text=="0":point_text=None
    openings={
        6:(f"Buy {rank}. Here's the fixture run: {schedule}.", f"Looking for a {pos}? {name} is worth a serious look at {price} million.", f"He's banked {point_text} points through the last settled round" if point_text is not None else "His settled points total is not available or he has yet to register points", f", and he's in {ownership} percent of squads."),
        7:(f"Buy {rank}. Look at this upcoming schedule: {schedule}.", f"My pick at {price} million is {name}, a {pos} the numbers like.", f"He's racked up {point_text} points so far" if point_text is not None else "His settled points are not yet available or he has yet to register points", f", and {'only ' if own is not None and own<10 else ''}{ownership} percent of managers hold him."),
        8:(f"Buy {rank}. His next {h} {matches_word} are {schedule}.", f"I'm backing {name} at {price} million. He's a {pos} who could help your first team.", f"He's collected {point_text} points" if point_text is not None else "His settled points total is not available or he has yet to register points", f", and he sits in {ownership} percent of squads."),
        9:(f"Buy {rank}. Check the fixture run first: {schedule}.", f"{name} is a smart buy at {price} million, and he's a {pos}"+(" who's easy to overlook." if own is not None and own<10 else " worth considering."), f"He's sitting at {point_text} points" if point_text is not None else "His settled returns are not yet available or he has yet to register points", f", held by {'only ' if own is not None and own<10 else ''}{ownership} percent of teams."),
        10:(f"Buy {rank}, our last pick. The upcoming schedule is {schedule}.", f"The standout {pos} at {price} million is {name}.", f"He's got {point_text} points to his name" if point_text is not None else "His settled points are not yet available or he has yet to register points", f", and {ownership} percent of managers own him."),
    }
    intro,player,pts,owned=openings[rank]
    if rank==7 and len(c["upcoming"])>=2:
        # Include "then" between the first and second match, as specified.
        first=fixture_list({"upcoming":c["upcoming"][:1]})
        tail=fixture_list({"upcoming":c["upcoming"][1:]})
        intro=f"Buy {rank}. Look at this upcoming schedule: {first}, then {tail}."
    metrics=pts+(owned if ownership is not None else "; current ownership is unavailable.")
    xgi_phrases={6:"expected goals and assists combined",7:"expected attacking involvement",8:"expected goal contributions",9:"expected scoring and assisting returns",10:"expected goal involvements"}
    history=recent_line(c,p,xgi_label=xgi_phrases[rank])
    # Each ranked clip uses a distinct narration while retaining the facts.
    if history.startswith("Over his last "):
        phrases={7:("Over his last ","In his last "),8:("Over his last ","Across his last "),9:("Over his last ","Looking back at his last "),10:("Over his last ","From his last ")}
        if rank in phrases:
            old,fresh=phrases[rank];history=history.replace(old,fresh,1)
    pr=c["next_projection"];gw=c["next_gameweek"];xp=fmt(pr["gameweek_expected_points"]);x5=fmt(c["next_five_xpts"])
    projections={
        6:f"I project {xp} points in gameweek {gw} and {x5} expected points across the next {h}.",
        7:f"My model gives him {xp} points in gameweek {gw}, and {x5} over the next {h} {matches_word}.",
        8:f"That points to {xp} points in gameweek {gw} and {x5} across {h} gameweeks.",
        9:f"I'm projecting {xp} points for gameweek {gw} and {x5} over the next {h}.",
        10:f"My numbers say {xp} points in gameweek {gw} and {x5} across the next {h} gameweeks.",
    }
    mins=pr["expected_minutes"];m=fmt(mins,1 if mins<70 and round(mins)>=70 else 0)
    if mins==0:
        minute_note="My model gives him no projected minutes, so wait for his role to improve."
    elif mins<70:
        minute_note={6:f"My model has him at only {m} minutes, so he could come off early. That's the trade-off.",
                     7:f"At just {m} projected minutes, an early withdrawal is possible. That's the trade-off.",
                     8:f"The model puts him at {m} minutes. Be mindful he could come off early.",
                     9:f"Projected for just {m} minutes, he's not guaranteed a full game.",
                    10:f"My estimate is {m} minutes, so factor possible early substitutions into the decision."}[rank]
    else:
        minute_note={6:f"He's projected for {m} minutes, so the role looks solid.",
                     7:f"At {m} expected minutes, his role looks reassuring.",
                     8:f"The model gives him {m} minutes, which suggests a solid role.",
                     9:f"With {m} projected minutes, the role looks strong.",
                     10:f"I'm expecting {m} minutes, so his role looks solid."}[rank]
    safe={6:"Buy if he improves your starting eleven and fits your budget. If it's a sideways transfer for a four-point hit, save it.",
          7:"Pull the trigger if he upgrades your first team and fits the budget. Avoid a like-for-like swap with a four-point penalty.",
          8:"Go for it if he strengthens your lineup and you can afford him. A lateral move isn't worth a four-point cost.",
          9:"Bring him in if he upgrades your starting XI and fits your budget. Don't take a minus four for a no-gain switch.",
          10:"Make the switch if he improves your playing squad within budget. A pointless swap that needs a transfer hit can wait."}
    pending={6:"I'd back the move if he improves your starting eleven, but wait for team news. Don't take a points hit just to chase a recent return.",
             7:"Pull the trigger only if team news is positive and he upgrades your first team. Don't pay a four-point penalty to chase a return.",
             8:"Wait for team news before adding him to your lineup. A recent haul alone isn't worth a four-point cost.",
             9:"Bring him in if team news is encouraging and he improves your starting XI. Avoid a minus four just for recent points.",
             10:"Wait for an update on his availability before you make the switch. Don't spend a transfer hit chasing one return."}
    closing=(pending if needs_team_news(c,p) or mins==0 else safe)[rank]
    return speak_delivery(" ".join([intro,player,metrics,history,projections[rank],minute_note,closing]))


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
    recent=recent_line(c,p)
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
