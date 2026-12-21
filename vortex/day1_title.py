"""Generate a weekly Early Thoughts title from verified transfer evidence."""
import re

def price_change(value):
    """Observed official event price change, in tenths of a million."""
    if type(value) is int:
        return value
    if isinstance(value, str) and re.fullmatch(r"[+-]?\d+", value.strip()):
        return int(value)
    return None

def market_categories(players):
    known = [p for p in players if price_change(p.get("price_change")) is not None]
    return {
        "rise": sorted((p for p in known if price_change(p["price_change"]) > 0), key=lambda p: (-price_change(p["price_change"]), -p["in"], p["id"])),
        "fall": sorted((p for p in known if price_change(p["price_change"]) < 0), key=lambda p: (price_change(p["price_change"]), -p["out"], p["id"])),
        "in": sorted((p for p in players if p["in"] > 0), key=lambda p: (-p["in"], p["id"])),
        "out": sorted((p for p in players if p["out"] > 0), key=lambda p: (-p["out"], p["id"])),
    }


def select_title_hook(players, gameweek):
    """Use actual gross outgoing counts, restricted to net sellers.
    If nobody has net sales, use actual incoming counts for net buyers.
    No claims about injuries, future performance, or news without evidence.
    """
    if type(gameweek) is not int or not 1 <= gameweek <= 38:
        raise ValueError("Invalid preview Gameweek")
    sellers = [p for p in players if p["net"] < 0 and p["out"] > 0]
    buyers = [p for p in players if p["net"] > 0 and p["in"] > 0]
    if sellers:
        player = min(sellers, key=lambda p: (-p["out"], p["net"], p["id"]))
        action = "sell"
    elif market_categories(players)['fall']:
        player = market_categories(players)['fall'][0]
        action = 'sell'
    elif buyers:
        player = min(buyers, key=lambda p: (-p["in"], -p["net"], p["id"]))
        action = "buy"
    else:
        return {"gameweek": gameweek, "action": "review"}
    result = {"gameweek": gameweek, "action": action, "player_id": player["id"],
              "name": player["name"], "transfers_in": player["in"], "transfers_out": player["out"]}
    change = price_change(player.get("price_change"))
    if change is not None:
        result["price_change"] = change
    return result

def early_thoughts_title(gameweek, hook=None):
    if type(gameweek) is not int or not 1 <= gameweek <= 38:
        raise ValueError("Invalid preview Gameweek")
    suffix = f"FPL GW{gameweek} Early Thoughts"
    hook = hook or {}
    if hook and hook.get("gameweek") != gameweek:
        raise ValueError("Title evidence does not match preview Gameweek")
    name = re.sub(r"[\s\x00-\x1f<>]+", " ", str(hook.get("name") or "")).strip(" ?!.")
    incoming, outgoing = hook.get("transfers_in"), hook.get("transfers_out")
    verified = type(incoming) is int and type(outgoing) is int and min(incoming,outgoing)>=0
    action = hook.get("action")
    change = price_change(hook.get("price_change"))
    if verified and name and ((action=="sell" and (outgoing>incoming or (change is not None and change<0))) or (action=="buy" and incoming>outgoing)):
        opening = f"Time to {action.title()} {name}?"
        if len(opening+" | "+suffix)<=70:
            return opening+" | "+suffix
    return f"Time to Rethink Your Team? | {suffix}"



def title_hook_from_bootstrap(bootstrap, gameweek):
    """Use the same official transfer counts as the market outlook."""
    marked = [e["id"] for e in bootstrap.get("events",[]) if e.get("is_next")]
    if marked != [gameweek]:
        raise ValueError("Title snapshot does not match the official upcoming gameweek")
    from .day1_player_hero import number
    players = []
    for row in bootstrap.get("elements",[]):
        incoming, outgoing = number(row.get("transfers_in_event")), number(row.get("transfers_out_event"))
        if incoming is None or outgoing is None or min(incoming,outgoing)<0 or not incoming.is_integer() or not outgoing.is_integer() or not row.get("web_name"):
            continue
        incoming,outgoing = int(incoming),int(outgoing)
        players.append({"id":row["id"],"name":row["web_name"],"in":incoming,"out":outgoing,"net":incoming-outgoing,"price_change":price_change(row.get("cost_change_event"))})
    return select_title_hook(players,gameweek)


def opening_question(gameweek, hook):
    title = early_thoughts_title(gameweek, hook)
    question = title.split(" | ",1)[0]
    return question.replace("Time to Sell ", "Time to sell ", 1).replace("Time to Buy ", "Time to buy ", 1).replace("Time to Rethink Your Team?", "Time to rethink your team?", 1)
