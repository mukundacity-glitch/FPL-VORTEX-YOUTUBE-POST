"""Generate a weekly Early Thoughts title from verified transfer evidence."""
import re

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
    elif buyers:
        player = min(buyers, key=lambda p: (-p["in"], -p["net"], p["id"]))
        action = "buy"
    else:
        return {"gameweek": gameweek, "action": "review"}
    return {"gameweek": gameweek, "action": action, "player_id": player["id"],
            "name": player["name"], "transfers_in": player["in"], "transfers_out": player["out"]}

def early_thoughts_title(gameweek, hook=None):
    if type(gameweek) is not int or not 1 <= gameweek <= 38:
        raise ValueError("Invalid preview Gameweek")
    suffix = f"FPL GW{gameweek} Early Thoughts 🔥"
    hook = hook or {}
    if hook and hook.get("gameweek") != gameweek:
        raise ValueError("Title evidence does not match preview Gameweek")
    name = re.sub(r"[\s\x00-\x1f<>]+", " ", str(hook.get("name") or "")).strip(" ?!.")
    incoming, outgoing = hook.get("transfers_in"), hook.get("transfers_out")
    verified = type(incoming) is int and type(outgoing) is int and min(incoming,outgoing)>=0
    action = hook.get("action")
    if verified and name and ((action=="sell" and outgoing>incoming) or (action=="buy" and incoming>outgoing)):
        opening = f"Time to {action} {name}? 🤔"
        if len(opening+" "+suffix)<=70:
            return opening+" "+suffix
    return f"Time to rethink your team? 🤔 {suffix}"
