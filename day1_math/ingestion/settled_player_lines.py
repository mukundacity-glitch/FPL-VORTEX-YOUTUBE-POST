"""One official fixture-lines decoder for appearances and DEFCON awards."""

RECONCILED_SCORE_COUNTS = ("goals_scored", "assists", "yellow_cards", "red_cards",
                           "bonus", "own_goals", "penalties_saved", "penalties_missed")


def fixture_lines(explain, fixture_map, gameweek, *, reconcile_points=True):
    if not isinstance(explain, list):
        raise ValueError("Expected fixture explanations")
    seen = set()
    for match in explain:
        fid = match["fixture"]
        if (type(fid) is not int or fid in seen or fid not in fixture_map
                or fixture_map[fid]["event"] != gameweek):
            raise ValueError("Unknown, duplicate, or wrong-gameweek explanation fixture")
        seen.add(fid)
        stats = match["stats"]
        index = {}
        for row in stats:
            key = row["identifier"]
            if not isinstance(key, str) or not key or key in index:
                raise ValueError("Invalid or duplicate explanation statistic")
            index[key] = row
        if "minutes" not in index:
            raise ValueError("Missing fixture minutes")
        minutes = index["minutes"]["value"]
        award = index.get("defensive_contribution", {}).get("points", 0)
        if type(minutes) is not int or not 0 <= minutes <= 90:
            raise ValueError("Invalid fixture minutes")
        if type(award) is not int or award not in (0, 2) or (award and not minutes):
            raise ValueError("Invalid fixture DEFCON award")
        points = 0
        for row in stats if reconcile_points else ():
            score, extra = row["points"], row.get("points_modification", 0)
            if type(score) is not int or type(extra) is not int:
                raise ValueError("Invalid fixture scoring explanation")
            points += score + extra
        breakdown = {}
        if reconcile_points:
            for name in RECONCILED_SCORE_COUNTS:
                count = index.get(name, {}).get("value", 0)
                if type(count) is not int or count < 0:
                    raise ValueError("Invalid fixture scoring category count")
                breakdown[name] = count
        yield {"score_counts": breakdown, "fixture_id": fid, "minutes": minutes, "dc_hit": int(award > 0),
               "gameweek": gameweek, "points": points}
