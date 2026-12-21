from copy import deepcopy

from day2.sell_evidence import replacement, sell_cards_from_profiles, sell_script


def profile(pid, price, *, position=4, n=5, starts=5, points=18, status="a", flag=None):
    return {"player_id": pid, "price_m": price, "position_id": position, "position": "FWD",
            "spoken_name": f"Player {pid}", "squad_status": status, "availability_flag_pct": flag,
            "last_appearances": [{}] * n, "last_appearance_totals": {
                "starts": starts, "total_points": points, "minutes": n * 74,
                "expected_goal_involvements": 1.42,
            },
            "settled_totals": {"total_points": 51},
            "upcoming_by_gameweek": [
                {"gameweek": 18, "matches": [{"opponent": "North Club", "home": False}]},
                {"gameweek": 19, "matches": [{"opponent": "West Club", "home": True}]},
            ]}


def buy(pid, contested=False):
    return {"player_id": pid, "contested": contested}


def test_same_position_shortlisted_cheaper_available_only():
    seller = profile(1, 8.2)
    good = profile(2, 5.6, starts=4, points=13)
    alternatives = [
        (buy(1), seller),
        (buy(3), profile(3, 4.7, position=3, points=70)),
        (buy(4), profile(4, 8.2, points=70)),
        (buy(5), profile(5, 5.0, points=70, status="i")),
        (buy(6), profile(6, 5.0, points=70, flag=75)),
        (buy(7), profile(7, 5.0, points=70, starts=None)),
        (buy(8), profile(8, 5.0, points=70, n=2, starts=2)),
        (buy(9, True), profile(9, 5, points=70)),
        (buy(10), profile(10, 5, starts=2, points=70)),
    ]
    blank = profile(11, 4, points=90)
    blank["upcoming_by_gameweek"][0]["matches"] = []
    alternatives.append((buy(11), blank))
    assert replacement(seller, alternatives) is None
    alternatives.append((buy(2), good))
    assert replacement(seller, alternatives) == good


def test_best_observed_candidate_and_exact_price_gap():
    seller, a, b = profile(1, 9.2), profile(2, 5.7, points=19), profile(3, 4.9, points=14)
    cards = sell_cards_from_profiles([{"player_id": 1}], [buy(2), buy(3)], {1: seller, 2: a, 3: b})
    c = cards[1]
    assert c["replacement_evidence"]["player_id"] == 2
    assert c["listed_price_gap_m"] == 3.5
    joined = " ".join(beat["spoken"] for beat in c["draft_narration"])
    assert "3.5 million gap at listed prices" in joined
    assert "your own selling price" in joined
    assert "started all five" in joined
    assert "if the money pays for a real upgrade" in joined
    assert "North Club away" in joined and "West Club at home in gameweek 19" in joined


def test_no_option_no_claim_and_missing_stats_stay_missing():
    seller, alt = profile(1, 8.1), profile(2, 5.6, n=4, starts=4)
    seller["last_appearance_totals"]["starts"] = None
    seller["last_appearance_totals"]["expected_goal_involvements"] = None
    empty = sell_cards_from_profiles([buy(1)], [], {1: seller})[1]
    assert empty["replacement_evidence"] is None and empty["listed_price_gap_m"] is None
    assert "no like-for-like cheaper option" in " ".join(b["spoken"] for b in empty["draft_narration"])
    alt_copy = deepcopy(alt)
    result = sell_cards_from_profiles([buy(1)], [buy(2)], {1: seller, 2: alt})[1]
    text = sell_script({"gameweek": 18, "sections": {"sell": [{"name": "Seller", "club": "ABC", **result}]}})
    assert "not an equal match sample" in text
    assert "expected goal involvements" not in text
    assert "He started" not in text
    assert alt_copy == alt
