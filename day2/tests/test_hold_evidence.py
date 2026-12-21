from day2.hold_evidence import hold_cards_from_profiles, hold_narration, hold_script


def fixture(opponent, home):
    return {"opponent": opponent, "home": home}


def evidence():
    return {"spoken_name": "Example Wide Player", "position": "MID",
            "last_appearances": [{}, {}, {}, {}, {}],
            "last_appearance_totals": {"expected_goals": 2.13, "expected_goal_involvements": 2.6,
                                       "minutes": 380, "starts": 4, "total_points": 16},
            "availability_flag_pct": None, "squad_status": "a",
            "upcoming_by_gameweek": [
                {"gameweek": 7, "matches": [fixture("West Club", False)]},
                {"gameweek": 8, "matches": []},
                {"gameweek": 9, "matches": [fixture("North Club", True), fixture("East Club", False)]},
            ]}


def script(e):
    return " ".join(x["spoken"] for x in hold_narration(e))


def test_hold_uses_dynamically_bound_venue_and_real_starts():
    e = evidence()
    result = script(e)
    assert "2.13 expected goals" in result and "2.6 expected goal involvements" in result
    assert "started 4 of those 5 and averaged 76 minutes" in result
    assert "West Club away" in result
    assert "North Club at home and East Club away in gameweek 9" in result
    assert "clear upgrade" in result and "only reason" not in result


def test_hold_does_not_guess_missing_stats_or_starts():
    e = evidence()
    e["last_appearance_totals"]["expected_goal_involvements"] = None
    e["last_appearance_totals"]["starts"] = None
    e["availability_flag_pct"] = 50
    e["upcoming_by_gameweek"][0]["matches"] = []
    result = script(e)
    assert "expected goal involvements" not in result and "started" not in result
    assert "wait for team news" in result and "No fixture is listed" in result
    assert "if he's ruled out" in result.lower()


def test_hold_empty_coverage_does_not_force_a_recommendation():
    e = evidence()
    e["last_appearances"] = []
    assert "isn't enough completed match evidence" in script(e)
    assert "No reviewed candidates" in hold_script({"gameweek": 7, "sections": {"hold": []}})
    card = hold_cards_from_profiles({91: e})[91]
    assert card["observed_hold_evidence"] == e
