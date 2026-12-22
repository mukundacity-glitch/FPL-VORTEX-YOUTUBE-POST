"""Content types. A new video topic is a new JSON file; a new kind of logic is one function here."""
from collections import Counter

from .data import checks


def tally(voices):
    totals = {}
    for calls in voices.values():
        for pid, action in calls.items():
            totals.setdefault(pid, Counter())[action] += 1
    return totals


def score(rows, weights):
    """Weighted forecast rank against players in the same position, from 0 to 1."""
    for position, parts in weights.items():
        group = [r for r in rows if r["position"] == position]
        for r in group:
            r["score"] = 0.0
        for key, weight in parts.items():
            ordered = sorted(group, key=lambda r: r[key] or 0)
            for index, r in enumerate(ordered):
                r["score"] += weight * (index + 1) / len(ordered)
        for index, r in enumerate(sorted(group, key=lambda r: -r["score"])):
            r["rank_no"], r["rank_of"] = index + 1, len(group)


def why(r, words):
    """Plain reasons for the call, built only from this run's data."""
    out = []
    if r["news"]:
        out.append(words["news"].format(news=r["news"].rstrip(".") + "."))
    if r["status"] == "s":
        out.append(words["suspended"])
    if r["no_keeper"]:
        out.append(words["no_keeper"])
        if r["fixtures"]:
            out.append(words["fixtures"].format(fixtures=r["fixtures"]))
        return out
    if "rank_no" in r:
        out.append(words["rank"].format(rank=r["rank_no"], total=r["rank_of"]))
    out.append(words["minutes"].format(minutes=r["minutes"]))
    if r["run"]:
        out.append(words["run"].format(points=", ".join(f"GW{n} {v:.1f}" for n, v in r["run"])))
    if r["fixtures"]:
        out.append(words["fixtures"].format(fixtures=r["fixtures"]))
    return out


def _finish(group, spec, metrics, words):
    out = []
    for r in group:
        rows = checks(r, spec["checks"][r["position"]] if isinstance(spec["checks"], dict) else spec["checks"],
                      spec, metrics)
        if len(rows) >= spec["min_checks"]:
            out.append({k: r[k] for k in ("id", "name", "club", "position", "price")} | {"why": why(r, words), "checks": rows})
        if len(out) == spec["limit"]:
            break
    return out


def ranking(rows, spec, metrics, voices, words):
    group = [r for r in rows if r["position"] in spec["positions"] and r[spec["sort_by"]] is not None]
    group.sort(key=lambda r: (-r[spec["sort_by"]], r["id"]))
    return {"TOP": _finish(group, spec, metrics, words)}


def buy_sell_hold(rows, spec, metrics, voices, words):
    """The forecast decides; outside calls only nudge. One list per player, never padded."""
    said, moved = voices
    rules = spec["rules"]
    score(rows, spec["score_weights"])
    heard, followed = tally(said), tally(moved)
    lists = {"BUY": [], "SELL": [], "HOLD": [], "AVOID": []}
    review = []
    for r in rows:
        opinion, manager = heard.get(r["id"], Counter()), followed.get(r["id"], Counter())
        lean = 0.0
        if said:
            lean += (opinion["buy"] - opinion["sell"] - opinion["avoid"]) / max(len(said), rules["min_opinion_base"])
        if moved:
            lean += (manager["buy"] - manager["sell"]) / len(moved)
        value = r["score"] + rules["opinion_weight"] * lean
        secure = r["status"] == "a" and r["chance"] in (None, 100) and r["minutes"] >= rules["secure_minutes"]
        owned = r["ownership"] >= rules["owned_percent"]
        net = r["net_transfers"]
        popular = net >= rules["popular_net"]
        # A ban or a broken club forecast is not evidence for a transfer; a person decides.
        if (owned or popular) and (r["status"] in rules["review_statuses"] or r["no_keeper"]):
            review.append(r)
            continue
        if r["no_keeper"]:
            continue
        if owned and (not secure or value < rules["weak_score"]):
            lists["SELL"].append((r["ownership"] * (1 - value), r))
        elif popular and (not secure or value < rules["weak_score"]):
            lists["AVOID"].append((net * (1 - value), r))
        elif secure and value >= rules["buy_score"] and (not owned or net >= 0):
            lists["BUY"].append((value, r))
        elif secure and owned and value >= rules["hold_score"]:
            lists["HOLD"].append((value, r))
    result = {action: _finish([r for _, r in sorted(group, key=lambda g: (-g[0], g[1]["id"]))],
                              spec, metrics, words)
              for action, group in lists.items()}
    result["CHECK"] = [{k: r[k] for k in ("id", "name", "club", "position", "price")} | {"why": why(r, words)}
                       for r in sorted(review, key=lambda r: -r["ownership"])]
    return result


TYPES = {"ranking": ranking, "buy_sell_hold": buy_sell_hold}
