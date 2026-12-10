PROFILE = {
    "version": "vortex-master-shadow-v1",
    "scoring": "official_2026_27_attributed_fixture_and_manager_scoring",
    "player_forecast": "VORTEX-V3-LIVE-ROLE-VERIFIED-DEFCON",
    "team_goals": "VORTEX-V2-PHASE3-COMPONENT-TOTAL-GOAL-LAMBDA",
    "team_probabilities": "VORTEX-V1-PHASE4-BASELINE-POISSON",
    "team_fdr": "VORTEX-V1-PHASE4-POISSON-CS-FDR",
}

def calculate_predictions(*, notebook, team_match_rows, team_context_rows,
                          player_rows, role_rows, player_match_rows, gameweek_rows,
                          defcon_rows, fixtures, team_codes, previous_season,
                          current_season, settled_gameweeks, target_gameweek,
                          as_of, injuries, suspensions, news=None, include_return_distributions=True):
    """One calculation entry point for team and player forecasts through GW38.

    All inputs are observed history, current squad/availability context, or
    future fixture identities. No archived forecasts are read. Data collection
    and presentation are outside this mathematical function.
    """
    from .adapters.day3_team_forecast import calculate_team_forecasts
    from .adapters.day3_player_forecast import forecast_from_history

    teams = calculate_team_forecasts(match_rows=team_match_rows,
        context_rows=team_context_rows, previous_season=previous_season,
        current_season=current_season, as_of=as_of, injuries=injuries,
        suspensions=suspensions, fixtures=fixtures,
        target_gameweek=target_gameweek, news=news)
    player_fixtures, player_gameweeks = forecast_from_history(
        team_forecast=teams, team_codes=team_codes, notebook=notebook,
        include_return_distributions=include_return_distributions,
        players=player_rows, role_rows=role_rows, match_rows=player_match_rows,
        gameweek_rows=gameweek_rows, defcon_rows=defcon_rows,
        previous_season=previous_season, current_season=current_season,
        settled_gameweeks=settled_gameweeks, target_gameweek=target_gameweek,
        as_of=as_of)
    return {"team_forecasts": teams, "player_fixture": player_fixtures,
            "player_gameweek": player_gameweeks, "start_gameweek": target_gameweek,
            "through_gameweek": 38}
