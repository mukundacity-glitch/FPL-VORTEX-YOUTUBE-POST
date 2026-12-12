"""Local Day 1 forecast composition on normalized observations; no publication."""
from pathlib import Path
from .adapters.day3_team_forecast import calculate_team_forecasts
from .adapters.day3_player_forecast import forecast_from_history

ROOT = Path(__file__).resolve().parent
NOTEBOOK = ROOT / "legacy_benchmarks/v1/notebooks/DAY3_source.ipynb"

def calculate_predictions(*, team_match_rows, team_context_rows, player_rows,
                          role_rows, player_match_rows, gameweek_rows, defcon_rows,
                          fixtures, team_codes, previous_season, current_season,
                          settled_gameweeks, target_gameweek, as_of, injuries,
                          suspensions, news=None, include_return_distributions=True,
                          notebook=NOTEBOOK):
    """Use the original selected forecast chain with the locally pinned notebook.

    Inputs must be fresh normalized observations supplied by the caller.
    No archived forecast, git checkout, renderer, or publisher is invoked.
    This is not yet an autonomous live ingestion entry point.
    """
    if type(target_gameweek) is not int or not 1 <= target_gameweek <= 38:
        raise ValueError("Invalid target gameweek")
    teams = calculate_team_forecasts(
        match_rows=team_match_rows, context_rows=team_context_rows,
        previous_season=previous_season, current_season=current_season,
        as_of=as_of, injuries=injuries, suspensions=suspensions, fixtures=fixtures,
        target_gameweek=target_gameweek, news=news)
    player_fixtures, player_gameweeks = forecast_from_history(
        team_forecast=teams, team_codes=team_codes, notebook=notebook,
        include_return_distributions=include_return_distributions,
        players=player_rows, role_rows=role_rows, match_rows=player_match_rows,
        gameweek_rows=gameweek_rows, defcon_rows=defcon_rows,
        previous_season=previous_season, current_season=current_season,
        settled_gameweeks=settled_gameweeks, target_gameweek=target_gameweek,
        as_of=as_of)
    return dict(team_forecasts=teams, player_fixture=player_fixtures,
                player_gameweek=player_gameweeks, start_gameweek=target_gameweek,
                through_gameweek=38)
