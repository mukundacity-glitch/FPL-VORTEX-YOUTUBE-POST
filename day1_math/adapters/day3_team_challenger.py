"""Research challenger: original team calculations, lower direct prior blend."""
from math import hypot, isfinite


def prior_weight(n):
    """5% direct prior at ten eligible matches; adaptive for small samples."""
    if type(n) is not int or n < 0:
        raise ValueError("Invalid team sample size")
    return 1.0 - 0.095 * min(n, 10)


from .day3_team_prior import compute
from .day3_news_context import project as context_projection
from .day3_team_goal_components import project as goal_projection, team_uncertainty
from .day3_team_odds import project as odds_projection
from ..ingestion.point_in_time import instant


def calculate_team_forecasts(*, match_rows, context_rows, previous_season,
                             current_season, as_of, injuries, suspensions,
                             fixtures, target_gameweek, news=None):
    """Fit observed results once; predict all scheduled fixtures through GW38.

    Squad changes belong in the original roster context deltas. Fixture-specific
    adjustments belong in news, not a second application of squad changes.
    Unplayed fixtures never update the fitted team strengths.
    """
    matches = list(match_rows)
    context = list(context_rows)
    prior, signal, baseline = compute(matches, context, previous_season=previous_season,
        current_season=current_season, as_of=as_of, injuries=injuries, suspensions=suspensions)
    priors = prior.set_index("team_id")
    signals = signal.set_index("team_id")
    state = {}
    mappings = {
        "attack_home": "season_home_attack_signal",
        "defence_home": "season_home_defence_signal",
        "attack_away": "season_away_attack_signal",
        "defence_away": "season_away_defence_signal",
        "attack_overall": "season_attack_signal",
        "defence_overall": "season_defence_signal",
        "penalty_attack_signal": "season_penalty_attack_signal",
        "penalty_defence_signal": "season_penalty_defence_signal",
    }
    for tid, p in priors.iterrows():
        s = signals.loc[tid]
        n = int(s["sample_size"])
        w = 1.0 - prior_weight(n)
        updated = {}
        for name, key in mappings.items():
            a, b = float(p["prior_"+name]), float(s[key])
            if not all(isfinite(v) and v > 0 for v in (a,b)):
                raise ValueError("Invalid team strength")
            updated[name] = (1-w)*a + w*b
        updated.update(completed_matches=n, prior_weight=1-w, current_season_weight=w,
            uncertainty=team_uncertainty(prior_weight=1-w, current_season_weight=w,
                prior_uncertainty=float(p["prior_uncertainty"]),
                recency_effective_sample_size=float(s.get("recency_effective_sample_size", n)),
                completed_matches=n))
        state[int(tid)] = updated
    if type(target_gameweek) is not int or not 1 <= target_gameweek <= 38:
        raise ValueError("Invalid forecast gameweek")
    seen = set()
    goals, probabilities, pending = [], [], []
    news = {} if news is None else dict(news)
    valid_news = set()
    for fx in fixtures:
        fid, gw, h, a = (fx[k] for k in ("id","event","team_h","team_a"))
        if gw is not None and gw < target_gameweek:
            continue
        if fid in seen or h == a or h not in state or a not in state:
            raise ValueError("Invalid fixture identity")
        seen.add(fid)
        if fx["started"] is not False or fx["finished"] is not False:
            raise ValueError("Non-future fixture in forecast schedule")
        if gw is None or fx["kickoff_time"] is None:
            pending.append(dict(fx))
            continue
        if not target_gameweek <= gw <= 38 or instant(fx["kickoff_time"]) <= instant(as_of):
            raise ValueError("Invalid future fixture date or gameweek")
        adjustments = []
        for tid in (h,a):
            key = (fid,tid)
            valid_news.add(key)
            entry = news.get(key)
            if entry is not None and entry["override_active"] and (
                    not entry.get("source_name") or instant(entry["source_timestamp"]) > instant(as_of)):
                raise ValueError("Team adjustment is not supported by pre-forecast evidence")
            adjustments.append(entry)
        home, away = state[h], state[a]
        row = dict(fixture_id=fid, gameweek=gw, home_team_id=h, away_team_id=a,
                   kickoff_time=fx["kickoff_time"],
                   forecast_timestamp=as_of, data_snapshot_timestamp=as_of,
                   is_pre_deadline_data=True,
                   league_home_nonpenalty_baseline=baseline["league_home_npxg"],
                   league_away_nonpenalty_baseline=baseline["league_away_npxg"],
                   league_home_penalty_baseline=baseline["league_home_penalty_xg"],
                   league_away_penalty_baseline=baseline["league_away_penalty_xg"],
                   home_attack_strength=home["attack_home"], away_attack_strength=away["attack_away"],
                   home_defensive_weakness=home["defence_home"], away_defensive_weakness=away["defence_away"],
                   home_penalty_attack_signal=home["penalty_attack_signal"],
                   away_penalty_attack_signal=away["penalty_attack_signal"],
                   home_penalty_defence_signal=home["penalty_defence_signal"],
                   away_penalty_defence_signal=away["penalty_defence_signal"])
        row.update(context_projection(*adjustments))
        u = hypot(home["uncertainty"], away["uncertainty"])
        row.update(goal_projection(row, fixture_uncertainty=u),
                   home_lambda_uncertainty=u, away_lambda_uncertainty=u)
        goals.append(row)
        probabilities.append(dict(row, **odds_projection(row["model_lambda_home"],row["model_lambda_away"])))
    if set(news)-valid_news:
        raise ValueError("Unknown forecast fixture news identity")
    return dict(team_strength=state, team_goals=goals, team_probabilities=probabilities,
                pending_fixtures=pending, start_gameweek=target_gameweek, through_gameweek=38)
