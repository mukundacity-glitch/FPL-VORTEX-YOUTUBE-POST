"""Validate and expose upstream observations; no local price prediction."""
import math

FIELDS = ('price_gbp_m', 'price_pressure_pct', 'net_transfers_event',
          'event_price_delta_gbp_m', 'season_price_delta_gbp_m',
          'transfers_in_event', 'transfers_out_event')


def market_fields(obs):
    """Keep missing optional values null, never turn absence into zero."""
    result = {key: obs.get(key) for key in FIELDS}
    for key, value in result.items():
        if value is not None and (isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value)):
            raise ValueError(f'Invalid upstream market field: {key}')
    if result['price_gbp_m'] is None or result['price_gbp_m'] <= 0:
        raise ValueError('Missing or invalid upstream player price')
    for key in ('transfers_in_event', 'transfers_out_event', 'net_transfers_event'):
        if not isinstance(result[key], int) or isinstance(result[key], bool):
            raise ValueError(f'Missing or invalid upstream transfer field: {key}')
    if min(result['transfers_in_event'], result['transfers_out_event']) < 0:
        raise ValueError('Negative transfer counts')
    if result['transfers_in_event'] - result['transfers_out_event'] != result['net_transfers_event']:
        raise ValueError('Inconsistent upstream net transfers')
    return result


def market_coverage(rows):
    return {'players': len(rows), 'non_null': {key: sum(row[key] is not None for row in rows) for key in FIELDS}}
