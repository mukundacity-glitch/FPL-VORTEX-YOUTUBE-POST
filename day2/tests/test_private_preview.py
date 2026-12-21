import pytest
from day2.private_preview import fixture_rows, series


def test_series_distinguishes_missing_and_zero():
    h = {"3": [{"id": 7, "stats": {"value": "1.25"}}],
         "1": [{"id": 7, "stats": {"value": 0}}], "2": []}
    assert series(h, 7, "value") == [(1, 0), (2, None), (3, 1.25)]


def test_invalid_series_fails_closed():
    with pytest.raises(ValueError, match="Non-finite"):
        series({"1": [{"id": 7, "stats": {"value": "nan"}}]}, 7, "value")


def test_five_rounds_contain_blanks_and_both_double_fixtures():
    teams = {2: {"short_name": "ONE"}, 3: {"short_name": "TWO"}}
    fixtures = [
        {"id": 2, "event": 17, "team_h": 2, "team_a": 7, "kickoff_time": "26"},
        {"id": 3, "event": 17, "team_h": 7, "team_a": 3, "kickoff_time": "28"},
        {"id": 4, "event": 22, "team_h": 7, "team_a": 2, "kickoff_time": "30"},
    ]
    assert fixture_rows(fixtures, teams, 7, 17) == [
        (17, ["ONE A", "TWO H"]), (18, []), (19, []), (20, []), (21, [])]
    assert fixture_rows([], {}, 7, 37) == [(37, []), (38, [])]


def _fixture(fid, gw, day, *, finished=True):
    return {"id": fid, "event": gw, "kickoff_time": f"2026-08-{day:02}T19:00:00Z",
            "finished": finished, "finished_provisional": False}


def _player(entries, total):
    explain = []
    for fixture, minutes, value in entries:
        stats = [{"identifier": "minutes", "value": minutes}]
        if value is not None:
            stats.append({"identifier": "expected_goals", "value": value})
        explain.append({"fixture": fixture, "stats": stats})
    return {"id": 7, "stats": {"minutes": sum(e[1] for e in entries), "expected_goals": total},
            "explain": explain}


def test_recent_matches_are_a_presentation_only_slice_ordered_by_kickoff():
    from copy import deepcopy
    import day2.private_preview as preview

    fixtures = [_fixture(1, 1, 20), _fixture(2, 2, 22), _fixture(3, 3, 24),
                _fixture(4, 4, 25), _fixture(5, 4, 26), _fixture(6, 5, 27),
                _fixture(7, 6, 29), _fixture(8, 7, 28), _fixture(9, 8, 30)]
    history = {"1": [_player([(1, 90, None)], "0.3")],
               "2": [_player([(2, 90, None)], "0.9")],
               "3": [_player([(3, 0, None)], "0.0")],
               "4": [_player([(5, 90, "0.4"), (4, 90, None)], "0.9")],
               "5": [_player([(6, 90, None)], "0")],
               "6": [_player([(7, 90, None)], "0.8")],
               "7": [_player([(8, 90, None)], None)]}
    original = deepcopy(history)
    assert preview.recent_appearances(history, fixtures, 7, "expected_goals") == [
        (4, 4, None), (4, 5, 0.4), (5, 6, 0.0), (7, 8, None), (6, 7, 0.8)]
    assert history == original
    assert len(preview.series(history, 7, "expected_goals")) == 7


def test_recent_matches_dont_pad_early_season_or_mislabel_provisional_data():
    from day2.private_preview import appearance_subtitle, recent_appearances

    history = {"1": [_player([(1, 90, None), (2, 0, None)], "0.2")]}
    matches = recent_appearances(history, [_fixture(1, 1, 20)], 7, "expected_goals")
    assert matches == [(1, 1, 0.2)]
    assert appearance_subtitle("Chance quality", matches).endswith("1 COMPLETED APPEARANCE")
    with pytest.raises(ValueError, match="Invalid historical appearance"):
        recent_appearances(history, [_fixture(1, 1, 20, finished=False)], 7, "expected_goals")


def test_recent_matches_reject_partial_fixture_attribution():
    from day2.private_preview import recent_appearances

    player = _player([(1, 90, None)], "0.2")
    player["stats"]["minutes"] = 180
    with pytest.raises(ValueError, match="minutes do not reconcile"):
        recent_appearances({"1": [player]}, [_fixture(1, 1, 20)], 7, "expected_goals")
