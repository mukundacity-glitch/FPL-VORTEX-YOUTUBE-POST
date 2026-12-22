"""Evidence-first, bounded narration for the existing Day 2 cards.

Statistical observations and projections stay in the validated hub edition.
Current official FPL status/news fields are identity-bound by the existing runner.
Search discoveries are leads only, never proof of an injury or return date.
"""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import random
import re
from urllib.parse import urlencode, urlparse
from urllib.request import Request, urlopen
from xml.etree import ElementTree

from .decision_scripts import facts, sell_decision
from .voice import speak_delivery
from .zero_stats import numeric, observed_number, status_evidence

LIMITS = {"BUY": 30, "SELL": 18, "HOLD": 12}
WORD_BUDGET = {"BUY": 61, "SELL": 35, "HOLD": 22}


def _n(x, digits=0):
    v = observed_number(x, digits)
    return v.rstrip("0").rstrip(".") if v and "." in v else v


def _recent_weeks(data, manifest, pid):
    rows = []
    for gw in manifest["finished_gameweeks"][-5:]:
        entry = next((r for r in data["history"].get(str(gw), []) if r["id"] == pid), None)
        stats = (entry or {}).get("stats", {})
        rows.append({"gameweek": gw, **{k: numeric(stats.get(k)) for k in
                     ("minutes", "starts", "total_points", "goals_scored", "assists",
                      "expected_goal_involvements", "yellow_cards", "red_cards")}})
    return rows


def research(card, profile, data=None, manifest=None):
    f = facts(card, profile)
    player = card["player"]
    live = card.get("live_sell_fields", {})
    text, status, history = status_evidence(card, profile)
    status = f["status"] or status
    weeks = _recent_weeks(data, manifest, player["id"]) if data and manifest else []
    minutes = numeric(card["next_projection"].get("expected_minutes"))
    starts = f["last5_starts"]
    recent = profile.get("last_appearance_totals", {})
    count = len(profile.get("last_appearances", []))
    actual = numeric(recent.get("minutes"))
    low = (minutes is not None and minutes < 70) or (actual is not None and actual < 90) or starts == 0 
    missed = [w["gameweek"] for w in weeks if w["minutes"] == 0 and
              (not data or any(x.get("event") == w["gameweek"] and player["team"] in
                               (x.get("team_h"),x.get("team_a")) for x in data["fixtures"]))]
    # Zero on a blank week is not rotation or absence.
    low = low or bool(missed)
    causes = []
    if status == "s":
        causes.append("official FPL lists him as suspended")
    elif status == "i":
        causes.append("official FPL lists him as injured")
    elif status == "u":
        causes.append("official FPL lists him as unavailable")
    elif status == "d" or (f["chance"] is not None and f["chance"] < 100):
        causes.append("availability is uncertain")
    if status == "a" and re.search(r"\b(returned|back from|recovered|fit again)\b", text) and re.search(r"\b(injur\w*|knock|hamstring|ankle|knee|calf|groin|muscle)\b", text):
        causes.append("official news confirms a return from injury")
    if actual is not None and actual > 0 and starts == 0:
        causes.append("recent appearances were from the bench")
    if starts == 0 and not actual and actual is not None:
        causes.append("no recent starting or playing time")
    # A red card in history is an observation, not evidence of ban length.
    reds = [w["gameweek"] for w in weeks if w["red_cards"] and w["red_cards"] > 0]
    red_card_match = None
    if reds:
        causes.append("red card recorded in recent game history")
        if data:
            # Exact match attribution only, never infer which game in a double.
            week = data["history"].get(str(reds[-1]), [])
            player_week = next((r for r in week if r["id"]==player["id"]),{})
            entries = [ex for ex in player_week.get("explain",[]) if any(v.get("identifier")=="red_cards" and numeric(v.get("value")) and numeric(v["value"])>0 for v in ex.get("stats",[]))]
            if len(entries)==1:
                fixture_row = next((x for x in data["fixtures"] if x["id"]==entries[0]["fixture"]),None)
                if fixture_row and player["team"] in (fixture_row["team_h"],fixture_row["team_a"]):
                    opposing = fixture_row["team_a"] if fixture_row["team_h"]==player["team"] else fixture_row["team_h"]
                    red_card_match = next((t["name"] for t in data["bootstrap"]["teams"] if t["id"]==opposing),None)
    if f["yellow_risk"]:
        causes.append("one booking away from a confirmed suspension threshold")
    if missed and not causes:
        causes.append("reason for missed matches unconfirmed")
    if not causes and low:
        causes.append("limited minutes; reason unconfirmed")
    if count < 5:
        causes.append("small recent appearance sample")
    if not causes and (recent.get("total_points") == 0 or recent.get("expected_goal_involvements") == 0):
        causes.append("recent return or attacking involvement absent; cause unconfirmed")
    fixture = [m for w in card.get("upcoming", []) for m in w.get("matches", [])]
    return {
        "player_id": player["id"], "name": profile["spoken_name"], "club": card.get("club_name", profile.get("club")),
        "data_time": profile.get("as_of"), "gameweek": card["next_gameweek"],
        "deadline": (manifest or {}).get("target_deadline"), "facts": f,
        "recent_gameweeks": weeks, "recent_appearances": count, "missed_gameweeks": missed,
        "cause_of_zero_or_low_output": causes, "availability_state": status,
        "official_news": f["news"], "news_added": live.get("news_added"),
        "red_card_match": red_card_match, "reason_status": "confirmed_observation" if causes and not any("unconfirmed" in k for k in causes) else "unconfirmed" if causes else "not_required",
        "role_state": {"starts": starts, "recent_minutes": actual, "projected_minutes": minutes},
        "minutes_risk": minutes is None or minutes < 70 or (starts is not None and starts < 3),
        "fixture_state": {"avg_fdr": f["avg_fdr"], "fixtures": fixture,
                          "blanks": [w["gameweek"] for w in card.get("upcoming", []) if not w.get("matches")],
                          "doubles": [w["gameweek"] for w in card.get("upcoming", []) if len(w.get("matches", [])) > 1]},
        "underlying_state": {"xgi": f["last5_xgi"], "goals_assists": f["last5_ga"], "recent_points": recent.get("total_points")},
        "crowd_state": {"ownership": f["ownership"], "transfers": card.get("transfers")},
        "price_state": {"price": profile["price_m"], "change": f["cost_change"]},
        "risk_flags": causes, "catalyst": "team news" if status != "a" or low else "starting role or fixture news",
        "search_required": bool(f["news"] or status != "a" or low or missed or
                                (len(weeks) > 1 and weeks[-1]["total_points"] is not None and weeks[-2]["total_points"] is not None
                                 and abs(weeks[-1]["total_points"]-weeks[-2]["total_points"]) >= 8)),
    }


def discover_news(note):
    """Non-blocking discovery. Do not treat snippets as confirmed reporting."""
    if not note["search_required"]:
        return {"state": "not_required", "leads": []}
    query = f'{note["name"]} {note["club"]} injury suspension team news return minutes'
    url = "https://www.bing.com/news/search?" + urlencode({"q": query, "format": "rss"})
    try:
        with urlopen(Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=5) as response:
            root = ElementTree.fromstring(response.read(256_000))
        leads = []
        for item in root.findall(".//item")[:5]:
            link = item.findtext("link", "")
            if urlparse(link).scheme == "https":
                leads.append({"title": item.findtext("title", "")[:240], "url": link,
                              "published": item.findtext("pubDate", ""), "verified": False})
        return {"state": "discovery_only", "leads": leads}
    except Exception:
        return {"state": "unavailable", "leads": []}


def research_batch(cards, profiles, data, manifest):
    notes = [research(c, profiles[c["player"]["id"]], data, manifest) for c in cards]
    with ThreadPoolExecutor(max_workers=6) as executor:
        for note, search in zip(notes, executor.map(discover_news, notes)):
            note["search"] = search
    for c, note in zip(cards, notes):
        c["research_note"] = note
    return notes


def pick_verdict(c, p, note):
    f = note["facts"]
    if c["category"] in ("SELL", "HOLD"):
        d = sell_decision(f)
        # The new standard requires some evidence for low-form selling.
        if d["kind"] == "form" and f["last5_xgi"] is not None and f["last5_xgi"] >= 2:
            d = {"verdict": "WATCH", "kind": "underlying"}
        if d["kind"] == "baseline" and note["minutes_risk"]:
            return "WATCH", "minutes"
        if d["kind"] == "unconfirmed":
            return "WATCH", "unconfirmed"
        return d["verdict"], d["kind"]
    if f["status"] in ("i", "s", "u") or f["chance"] is not None and f["chance"] <= 50:
        return "SELL", "unavailable"
    if f["status"] != "a" or f["chance"] not in (None, 100):
        return "WATCH", "doubt"
    if f["yellow_risk"]:
        return "WATCH", "yellow"
    if note["minutes_risk"]:
        return "WATCH", "minutes"
    if f["avg_fdr"] is None or f["gw_points"] is None:
        return "WATCH", "unconfirmed"
    if f["avg_fdr"] >= 4 and f["gw_points"] < 4:
        return "WATCH", "fixtures"
    return "BUY", "opportunity"


def _rng(note):
    return random.Random(int.from_bytes(hashlib.sha256(f'{note["gameweek"]}:{note["player_id"]}'.encode()).digest()[:8], "big"))


def _choose(rng, options):
    return rng.choice(options)


def _story(c, p, n, verdict, kind, used):
    """Return short, semantically separate beats rather than interchangeable stat lists."""
    f = n["facts"]
    name = n["name"]
    rng = _rng(n)
    mins = n["role_state"]["projected_minutes"]
    starts = f["last5_starts"]
    xgi = _n(f["last5_xgi"], 1)
    ga = _n(f["last5_ga"])
    xp = _n(f["gw_points"], 1)
    x5 = _n(f["next5_xpts"], 1)
    price = _n(p["price_m"], 1)
    own = _n(f["ownership"], 1)
    fixtures = n["fixture_state"]["fixtures"]
    opp = fixtures[0]["opponent"] if fixtures else None
    fixture = f'{opp} {"at home" if fixtures[0]["home"] else "away"}' if opp else None
    recent_points = _n(n["underlying_state"]["recent_points"])
    def diverse(candidates):
        # Deterministically shuffled by player and gameweek, prioritizing a
        # different evidence theme across adjacent and earlier player stories.
        options = list(candidates)
        rng.shuffle(options)
        why, proof, theme = min(options, key=lambda t: used.get((verdict,t[2]),0))
        used[(verdict,theme)] = used.get((verdict,theme),0)+1
        return why, proof, theme
    # Strongest actual decision cause, named even in shortest variant.
    if kind == "unavailable":
        state = {"s": "is suspended", "i": "is injured", "u": "is unavailable"}.get(f["status"], "is a serious fitness doubt")
        news = f["news"]
        injury = re.search(r"\b(hamstring|ankle|knee|groin|calf|foot|shoulder|back|thigh|muscle)\s+(?:injury|problem|issue)\b", news, re.I)
        if f["status"] == "i" and injury:
            state = f"has a confirmed {injury.group(0).lower()}"
        why = f"{name} {state}."
        if f["status"]=="s" and n.get("red_card_match"):
            why = f"{name} is suspended after a red card against {n['red_card_match']}."
        proof = "FPL lists him as unavailable." if f["status"] == "u" else ""
        call = "Move him on if you need a starter." if verdict == "SELL" else "Wait for the club update."
    elif kind == "yellow":
        why = _choose(rng, [f"{name} is one booking from a ban.", f"Don't overlook the suspension risk for {name}. One more booking means a ban."])
        proof = f"I project {xp} points this week." if xp else ""
        call = "Keep him until the risk changes." if verdict == "HOLD" else "Wait before committing."
    elif kind in ("doubt", "unconfirmed"):
        why = f"{name}'s availability or role isn't clear."
        proof = f"FPL gives him a {_n(f['chance'])} percent chance of playing." if f["chance"] not in (None, 0, 100) else ""
        call = _choose(rng, ["Wait for confirmation.", "Reassess after the press conference."])
    elif kind == "minutes":
        why = (_choose(rng, [f"{name} hasn't been starting regularly.", f"Game time is the concern with {name}."])
               if n["minutes_risk"] or f["last3_starts"] == 0 else f"{name}'s starting role needs checking.")
        proof = f"My model has him at {_n(mins)} minutes this week." if _n(mins) else "The reason for limited minutes hasn't been confirmed."
        call = "Free up the squad spot if you need a starter." if verdict == "SELL" else "Wait for a more secure role."
    elif kind == "fixtures":
        why = f"The schedule turns awkward for {name}."
        proof = f"VORTEX projects {_n(f['ep_next'],1)} points next round." if _n(f["ep_next"],1) else (f"I project {xp} points." if xp else "")
        call = "Move on if you've got a stronger replacement." if verdict == "SELL" else "Wait for a better fixture."
    elif kind == "form":
        why = _choose(rng, [f"{name}'s recent output has dipped.", f"The points have dried up for {name}.", f"I'm concerned about {name}'s form."])
        proof = f"VORTEX forecasts {_n(f['ep_next'],1)} {'point' if f['ep_next']==1 else 'points'} this round." if _n(f["ep_next"],1) else ""
        call = "Sell if the alternative improves your lineup."
    elif kind == "overperformance":
        why = f"{name}'s returns have run ahead of his chances."
        proof = (f"His {ga} goals and assists came from {xgi} expected." if ga and xgi else "The underlying chances are thin.")
        call = "I'd cash in while the returns are strong."
    elif kind == "underlying":
        why = f"Don't judge {name} on recent points alone."
        proof = f"He's had {xgi} expected goal involvements." if xgi else ""
        call = "Watch whether the chances continue."
    elif verdict == "BUY":
        candidates = []
        if xgi and f["last5_xgi"] >= 2:
            candidates.append((_choose(rng,[f"{name} is getting into dangerous areas.", f"The attacking threat puts {name} on my radar.", f"Look past the scoreline with {name}."]), f"Recent expected goals and assists total {xgi}.", "attacking"))
        if f["avg_fdr"] is not None and f["avg_fdr"] <= 3:
            candidates.append((f"The fixtures open up for {name}.", f"Next up, {fixture}." if fixture else "", "fixtures"))
        if starts is not None and starts >= 4:
            candidates.append((_choose(rng,[f"Reliable minutes are part of {name}'s appeal.", f"The starting role makes {name} interesting.", f"With {name}, the key is game time."]), f"He's started {_n(starts)} of his last five appearances.", "role"))
        if own and f["ownership"] < 10:
            candidates.append((f"Need a differential? Look at {name}.", f"Only {own} percent own him.", "ownership"))
        if price and p["price_m"] <= 5.5:
            candidates.append((f"{name} could release funds elsewhere.", f"At {price} million, he doesn't eat up the budget.", "value"))
        if recent_points and numeric(recent_points) >= 20:
            candidates.append((f"{name} has been delivering.", f"He has {recent_points} points across recent appearances.", "points"))
        if not candidates:
            candidates.append((f"{name} has a case on the forecast.", f"I project {xp} points next round." if xp else "", "projection"))
        why, proof, theme = diverse(candidates)
        # One real trade-off: price is an opportunity cost, and projection not certainty.
        if n["fixture_state"]["blanks"]:
            risk = "There's a blank in the schedule, so check your bench."
        elif mins is not None and mins < 80:
            risk = "He may not get the full match."
        elif f["avg_fdr"] is not None and f["avg_fdr"] >= 3.4:
            risk = "The upcoming schedule isn't uniformly easy."
        elif price and p["price_m"] >= 8 and theme not in ("value","role"):
            risk = "The trade-off is budget for the rest of your team."
        elif n["fixture_state"]["fixtures"] and any(m.get("fpl_fdr") in (4,5) for m in n["fixture_state"]["fixtures"]):
            hard = next(m for m in n["fixture_state"]["fixtures"] if m.get("fpl_fdr") in (4,5))
            risk = f"{hard['opponent']} {'at home' if hard['home'] else 'away'} is a tougher test."
        elif n["recent_appearances"] < 5:
            risk = "The recent sample is thin."
        elif n["fixture_state"]["fixtures"]:
            risk = (f"His next match is {fixture}, so check team news." if fixture and theme!="fixtures" else
                    "Check whether his starting role survives the schedule.")
        else:
            risk = "The forecast isn't a guarantee."
        call = _choose(rng, ["I'd bring him in with a free transfer.", "Target him if this fills a gap in your lineup.", "Worth the move if you need this role.", "Consider him before buying a more expensive option."])
        if theme != "projection" and x5:
            proof += _choose(rng,[f" I project {x5} points across the next five gameweeks.",f" The next-five forecast totals {x5} points.",f" My model gives him {x5} projected points in that run."])
        # If a recent absence cannot be explained, don't invent one.
        if n["missed_gameweeks"] and n["reason_status"] == "unconfirmed":
            risk = "He missed recent games; the reason hasn't been confirmed."
        elif "official news confirms a return from injury" in n["cause_of_zero_or_low_output"]:
            risk = "He's back from injury; watch how the club manages his minutes."
        return why, proof, risk, call
    else:
        # HOLD: one useful reason and one catalyst, not a repeated closing ritual.
        candidates = []
        if starts is not None and starts >= 4:
            candidates.extend([(f"{name} keeps getting starts.", f"He's started {_n(starts)} of his last five appearances.", "role"),
                               (f"Don't panic about {name}.", f"He's started {_n(starts)} of his last five.", "role")])
        if f["avg_fdr"] is not None and f["avg_fdr"] <= 3 and fixture:
            candidates.append((f"{name}'s schedule still offers chances.", f"Next up, {fixture}.", "fixtures"))
        if xgi and f["last5_xgi"] >= 2:
            candidates.append((f"{name}'s chances justify patience.", f"His recent x G I is {xgi}.", "underlying"))
        if xp:
            candidates.append((f"I wouldn't move {name} yet.", f"My forecast is {xp} points this week.", "projection"))
        if own and f["ownership"] < 10:
            candidates.append((f"{name} still offers a differential.", f"Only {own} percent own him.", "ownership"))
        if f["cost_change"] is not None and f["cost_change"] > 0:
            candidates.append((f"Don't rush to sell {name}.", "His price has risen.", "price"))
        why, proof, _ = diverse(candidates or [(f"There's no confirmed sale trigger for {name}.", "", "uncertain")])
        call = _choose(rng, ["Keep him unless his role changes.", "Hold; reassess if minutes drop.", "Stick with him, barring bad team news.", "Stay put until his starts dry up."])
    if verdict == "SELL":
        # A fair reason to wait: only state actual next fixture or known role.
        risk = (f"{fixture} is the reason to pause." if fixture and fixtures[0].get("fpl_fdr") in (1,2) else
                "His starting role is the counterargument." if starts is not None and starts >= 4 else
                "If the replacement isn't better, wait.")
    elif verdict == "WATCH":
        risk = ""
    else:
        risk = ""
    return why, proof, risk, call


CLOSINGS = {
    "BUY": ["I'd bring him in with a free transfer.", "Target him if this fills a gap in your lineup.",
            "Upgrade that position if the budget allows.", "Worth targeting instead of a sideways swap.",
            "Use the free transfer if you need him.", "He's on my shortlist for a genuine upgrade.",
            "This is where I'd look to spend.", "Make room if the rest of your team is settled.",
            "Bring him in only if the move adds value.", "If that position needs attention, I like this pick."],
    "HOLD": ["Keep him unless his role changes.", "Reassess if minutes drop.", "Stick with him, barring bad team news.",
             "Stay put until his starts dry up.", "I'd bank the transfer and review next week.", "Give him the upcoming fixture.",
             "Don't rush without a clear replacement.", "Revisit if his projection falls.", "The next lineup is the checkpoint.",
             "Keep him while the chances are there.", "Save your move for a bigger problem.", "Leave that spot alone for now.",
             "Hold while he's getting game time.", "I'd review after the next match.", "Don't chase last week's points.",
             "Stay patient unless the club gives bad news.", "A change in minutes would change my mind.", "Keep the option open for next week.",
             "No need to force the transfer.", "Check the lineup before changing course."],
    "WATCH": ["Wait before committing.", "Reassess after the press conference.", "Don't move until that's clearer.",
              "Let the next lineup guide you.", "Team news comes first.", "Check his role before using a transfer.",
              "Hold off until the club confirms.", "I'd wait for another update.", "Revisit before the deadline.", "This needs another look."],
    "SELL": ["Move on if the replacement improves your team.", "I'd cash out if you can strengthen the lineup.",
             "Use the free transfer on a better starter.", "Look for a replacement with more upside.",
             "Don't make the swap unless the gain is real.", "Prioritize a player who can actually start.",
             "Release the money only for a genuine upgrade.", "I'd move him on, not just chase a haul.",
             "Find a stronger option at the price.", "Make the switch if you can improve the squad."]
}


def story_variants(card, profile, note, used=None):
    verdict, kind = pick_verdict(card, profile, note)
    used = {} if used is None else used
    why, proof, risk, call = _story(card, profile, note, verdict, kind, used)
    rng = _rng(note)
    # Use unused endings within the whole episode; preserve the action and its
    # actual uncertainty. Injury/suspension wording stays conditional.
    options = list(CLOSINGS[verdict]); rng.shuffle(options)
    if kind=="overperformance":
        options = ["Cash in if there's a stronger underlying option.", "Sell high if you have a clear upgrade.",
                   "Take the profit only for a stronger pick.", "Don't chase the past returns."]
        rng.shuffle(options)
    elif kind=="yellow":
        options = ["Factor that ban risk in.", "Wait until the booking risk clears.",
                   "Don't rush with that risk.", "Make sure your bench can cover him.",
                   "Keep an eye on his bookings.", "Review after the next match."]
        rng.shuffle(options)
    elif kind=="unavailable":
        options = [f"Replace {note['name']} if you need an available starter.",
                   f"Only keep {note['name']} if your bench can cover him."]
        rng.shuffle(options)
    call = next((x for x in options if x not in used), call)
    used[call] = True
    # Shorten optional proof first, never the named decision reason or call.
    versions = [speak_delivery(" ".join(s for s in items if s)) for items in
                [(why, proof, risk, call), (why, risk, call), (why, proof, call), (why, call)]]
    cap = WORD_BUDGET[card["category"]]
    unique = list(dict.fromkeys(s for s in versions if len(s.split()) <= cap))
    if not unique and kind=="yellow":
        unique=[speak_delivery(f"{note['name']} is one booking from a ban. {call}")]
    if not unique:
        raise ValueError(f"No concise evidence-led script for {note['player_id']}")
    return verdict, kind, unique


def episode_stories(cards, profiles):
    result = []
    used = {}
    for c in cards:
        profile = profiles[c["player"]["id"]]
        note = c.get("research_note") or research(c, profile)
        verdict, kind, versions = story_variants(c, profile, note, used)
        c["research_note"] = note
        c.update(decision_verdict=verdict, decision_kind=kind,
                 narration_variants=versions, narration_limit=LIMITS[c["category"]])
        result.append(versions[0])
    return result
