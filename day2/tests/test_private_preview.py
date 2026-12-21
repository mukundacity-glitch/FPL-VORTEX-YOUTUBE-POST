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
