"""Private Sell scripts and conditional replacement comparisons, not forecasts."""
from __future__ import annotations

from day2.buy_evidence import section_script, spoken_number
from day2.hold_evidence import fixture_phrase

MIN_REPLACEMENT_APPEARANCES = 3


def replacement(seller, nominees):
    """Pick a cheaper Buy nominee with an upcoming fixture and observed usage."""
    candidates = []
    for nominee, e in nominees:
        if (e["player_id"] == seller["player_id"] or
                e["position_id"] != seller["position_id"] or nominee["contested"]
                or not 0 < e["price_m"] < seller["price_m"]):
            continue
        horizon = e["upcoming_by_gameweek"]
        if (e["squad_status"] != "a" or e["availability_flag_pct"] not in (None, 100)
                or not horizon or not horizon[0]["matches"]):
            continue
        n = len(e["last_appearances"])
        recent = e["last_appearance_totals"]
        if (n < MIN_REPLACEMENT_APPEARANCES or recent["starts"] is None
                or recent["starts"] * 5 < n * 3 or recent["total_points"] is None):
            continue
        # Comparison only: recent observed output, starts, minutes, then lower list price.
        # No crowd counts, estimated returns, or assumed budget enter this ranking.
        candidates.append(e)
    return min(candidates, key=lambda e: (
        -e["last_appearance_totals"]["total_points"] / len(e["last_appearances"]),
        -e["last_appearance_totals"]["starts"] / len(e["last_appearances"]),
        -e["last_appearance_totals"]["minutes"] / len(e["last_appearances"]),
        e["price_m"], e["player_id"],
    ), default=None)


def sell_narration(seller, alternative, saving):
    name = seller["spoken_name"]
    n = len(seller["last_appearances"])
    a = seller["last_appearance_totals"]
    opening = (f"Would I sell {name}? Only if the move makes another part of my team better."
               if alternative else f"I wouldn't rush to sell {name} without a replacement I'd actually start.")
    beats = [{"subheading": "Opening", "spoken": opening}]
    if alternative:
        other = alternative["spoken_name"]
        value = (f"{name} is {seller['price_m']:.1f} million and {other} is {alternative['price_m']:.1f}. "
                 f"That's a {saving:.1f} million gap at listed prices. Check your own selling price first.")
        if seller["settled_totals"].get("total_points") is not None and alternative["settled_totals"].get("total_points") is not None:
            sa = seller["settled_totals"]["total_points"]
            sb = alternative["settled_totals"]["total_points"]
            if sa == sb:
                value += f" Both scored {sa} points through the last settled gameweek."
            else:
                value += f" Through the last settled gameweek, it was {sa} points for {name} and {sb} for {other}."
        beats.append({"subheading": "Price and replacement", "spoken": value})
    else:
        beats.append({"subheading": "Price and replacement",
                      "spoken": f"At {seller['price_m']:.1f} million, he's worth reviewing. "
                                "There's no like-for-like cheaper option in this shortlist that I'd name on this evidence."})

    risk = ""
    if n and a["starts"] is not None:
        if n == 5 and a["starts"] == 5:
            risk = f"He started all five of his most recent appearances and played {a['minutes']} minutes. "
            risk += "The recent starts don't, on their own, make the case for selling."
        else:
            risk = f"He started {a['starts']} of his last {n} appearances and played {a['minutes']} minutes."
    elif n:
        risk = f"He played {a['minutes']} minutes across his last {n} appearances."
    if seller["squad_status"] not in (None, "a") or seller["availability_flag_pct"] not in (None, 100):
        risk += (" " if risk else "") + "There's an availability flag, so check team news before making the switch."
    if risk:
        beats.append({"subheading": "Minutes and team news", "spoken": risk})

    if alternative:
        b = alternative["last_appearance_totals"]
        m = len(alternative["last_appearances"])
        if n and a["total_points"] is not None and b["total_points"] is not None:
            if n == m:
                form = f"Over their last {n} appearances each, {other} has {b['total_points']} points to {name}'s {a['total_points']}."
            else:
                form = (f"{name} scored {a['total_points']} points in his last {n} "
                        f"and {other} scored {b['total_points']} in his last {m}. That's not an equal match sample.")
            beats.append({"subheading": "Recent returns", "spoken": form})
        ax, bx = a["expected_goal_involvements"], b["expected_goal_involvements"]
        if seller["position"] != "GKP" and n and n == m and ax is not None and bx is not None:
            line = (f"In those matches, {name} had {spoken_number(ax)} expected goal involvements "
                    f"to {other}'s {spoken_number(bx)}.")
            if ax > bx:
                line += f" So I wouldn't call {other} a straight upgrade. The case is what the extra money buys you."
            elif ax < bx:
                line += f" That's another reason to look at {other}, not a guarantee he'll outscore him."
            else:
                line += " The underlying numbers don't separate them in that stretch."
            beats.append({"subheading": "Underlying numbers", "spoken": line})
    elif n and a["total_points"] is not None:
        beats.append({"subheading": "Recent returns",
                      "spoken": f"He scored {a['total_points']} fantasy points across his last {n} appearances."})

    horizon = seller["upcoming_by_gameweek"]
    if horizon:
        this_week = fixture_phrase(horizon[0])
        text = f"{name} has {this_week} next." if this_week else "No fixture is listed for him next gameweek."
        later = next((week for week in horizon[1:] if week["matches"]), None)
        if later:
            text += f" Then it's {fixture_phrase(later)} in gameweek {later['gameweek']}."
        if alternative:
            text += f" {other} has {fixture_phrase(alternative['upcoming_by_gameweek'][0])} next."
        beats.append({"subheading": "Fixtures", "spoken": text})
    closing = ("I'd sell if the money pays for a real upgrade in my starting eleven and the move doesn't need a hit. "
               "If team news backs him to start and the cash would sit in the bank, I'd hold."
               if alternative else "Don't sell just for one blank or an awkward fixture. Check the team news and wait "
               "until there's a replacement that fits your team and improves your eleven.")
    beats.append({"subheading": "Decision", "spoken": closing})
    return beats


def sell_cards_from_profiles(sellers, buy_nominees, profiles):
    nominees = [(row, profiles[row["player_id"]]) for row in buy_nominees]
    cards = {}
    for candidate in sellers:
        pid = candidate["player_id"]
        seller = profiles[pid]
        alt = replacement(seller, nominees)
        saving = round(seller["price_m"] - alt["price_m"], 1) if alt else None
        cards[pid] = {"observed_sell_evidence": seller, "replacement_evidence": alt,
                      "listed_price_gap_m": saving, "draft_narration": sell_narration(seller, alt, saving),
                      "replacement_basis": "observed_shortlist_comparison_only"}
    return cards


def sell_script(brief):
    return section_script(brief, "sell")
