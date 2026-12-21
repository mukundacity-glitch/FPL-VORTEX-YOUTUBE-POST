"""FPL-FDR equations with conditional score intervals."""
from datetime import datetime
import numpy as np
from . import odds
from .probabilities import band, calibrated, score_matrix, summary

def season_of(boot: dict) -> str:
    """Use official deadlines, never the calendar year of the refresh host."""
    year = min(int(event['deadline_time'][:4]) for event in boot['events'])
    return f'{year}-{str(year + 1)[-2:]}'


def forecasts(boot, fixtures, base, state, calibration, report, evaluated, market, available, config, now, source_stamp):
    """Keep all quantities coherent after availability, market and CS calibration."""
    teams = {t['id']: t for t in boot['teams']}
    base = {r['fixture_id']: r for r in base}
    old = {r['fixture_id']: r for r in evaluated}
    season = season_of(boot)
    future_events = [e['id'] for e in boot['events'] if datetime.fromisoformat(e['deadline_time'].replace('Z', '+00:00')) > now]
    upcoming = min(future_events) if future_events else None
    rows, ledger = [], {}
    for fixture in fixtures:
        if fixture.get('event') is None:
            continue
        fid, gw, home, away = fixture['id'], fixture['event'], fixture['team_h'], fixture['team_a']
        weight, news_applied, market_status = 0., False, 'unavailable'
        intervals = None
        if fixture.get('finished'):
            record = old.get(fid)
            if not record:
                raise ValueError(f'Missing historical replay for fixture {fid}')
            prefix = 'new_' if report['selected'] == 'challenger' else 'base_'
            values = {k[len(prefix):]: v for k,v in record.items() if k.startswith(prefix)}
            stamp, status = record['cutoff'], 'reconstructed historical forecast'
        else:
            if report['selected'] == 'challenger':
                rates, rho = state.rates(home, away), state.rho
            else:
                current = base.get(fid)
                if current is None:
                    raise ValueError(f'Current VORTEX output missing fixture {fid}')
                rates = np.array([current['model_lambda_home'], current['model_lambda_away']])
                rho = 0.
            if gw == upcoming:
                h, a = available[home], available[away]
                rates *= [h['attack_multiplier'] * a['defence_multiplier'], a['attack_multiplier'] * h['defence_multiplier']]
                news_applied = True
            matrix = score_matrix(*rates, rho, config['probability'])
            if report['selected'] == 'challenger':
                matrix = calibrated(matrix, calibration, config['probability'])
            if fid in market:
                fitted, loss = odds.fit_rates(market[fid], rates, config['probability'], config['market'])
                market_status = 'fit rejected' if fitted is None else 'fresh h2h+totals'
                if fitted is not None:
                    weight = odds.weight(min(state.counts.get(home, 0), state.counts.get(away, 0)), config['market'])
                    # Mix joint probabilities, padding score grids without changing the mass.
                    market_matrix = score_matrix(*fitted, 0., config['probability'])
                    size = max(len(matrix), len(market_matrix))
                    matrix = (1 - weight) * np.pad(matrix, ((0,size-len(matrix)),)*2) + weight * np.pad(market_matrix, ((0,size-len(market_matrix)),)*2)
            values = summary(matrix)
            from .uncertainty import score_intervals
            intervals = score_intervals(matrix)
            stamp, status = source_stamp, 'current research forecast'
            ledger[str(fid)] = {'as_of_utc': now.isoformat(), 'prediction': values, 'model_version': config['model_version'], 'market_weight': weight, 'score_intervals':intervals}
        for side, other, tid, oid, venue in (('home','away',home,away,'H'),('away','home',away,home,'A')):
            attack = band(values[side+'_xg'], config['probability']['attack_thresholds'])
            defence = band(values[side+'_cs'], config['probability']['defence_thresholds'])
            row = {'key': f'{season}:{fid}:{tid}', 'season': season, 'fixture_id': fid, 'gameweek': gw,
                   'team_id': tid, 'team': teams[tid]['name'], 'opponent_id': oid, 'opponent': teams[oid]['short_name'], 'venue': venue,
                   'kickoff': fixture.get('kickoff_time'), 'attack_fdr': attack, 'defence_fdr': defence, 'overall_fdr': (attack+defence)/2,
                   'projected_goals': values[side+'_xg'], 'projected_goals_against': values[other+'_xg'], 'cs_probability': values[side+'_cs'],
                   'win_probability': values[side+'_win'], 'draw_probability': values['draw'], 'loss_probability': values[other+'_win'],
                   'expected_league_points': values[side+'_expected_points'], 'market_weight': weight, 'market_status': market_status,
                   'availability_applied': news_applied, 'status': status, 'as_of_utc': stamp, 'generated_at_utc': now.isoformat(),
                   'model_version': config['model_version'], 'source': 'Official FPL + VORTEX verified archive' + (' + market' if weight else ''),
                   'finished': bool(fixture.get('finished')), 'started': bool(fixture.get('started')),
                   'actual_goals_for': fixture.get('team_h_score' if venue == 'H' else 'team_a_score'),
                   'actual_goals_against': fixture.get('team_a_score' if venue == 'H' else 'team_h_score'),
                   'market_as_of_utc': market.get(fid,{}).get('as_of_utc') if weight else None,
                   'official_fdr': fixture.get('team_h_difficulty' if venue == 'H' else 'team_a_difficulty'),
                   'score_interval':intervals[side] if intervals else None,
                   'score_interval_level':intervals['level'] if intervals else None,
                   'uncertainty_status': 'Conditional outcome interval; no validated parameter interval' if intervals else 'No original forecast interval',
                   'rest_status': 'Not applied: complete all-competition rest feed unavailable', 'travel_status': 'not available'}
            if not 0 <= row['cs_probability'] <= 1 or abs(row['win_probability'] + row['draw_probability'] + row['loss_probability'] - 1) > config['probability']['epsilon']:
                raise ValueError('Forecast probability contract violated')
            rows.append(row)
    return rows, ledger
