"""Bind Studio forecasts to the verified MY-FPL-DATA edition; never recalculate."""
import argparse
import gzip
import json
import os
from pathlib import Path

from video_studio.episode_inputs import fetch
from video_studio.next6_xpts import build_next6_xpts
from vortex.day1_master_xpts import canonical_view, verify_master_checkout, MAX_FORECAST_BYTES


def bind_model(plan, bootstrap, fixtures, view, receipt):
    if plan['target_gameweek'] != view['start_gameweek']:
        raise ValueError('Script and model target Gameweeks differ')
    if view['forecast_recomputed'] is not False or view['forecast_sha256'] != receipt['forecast_sha256']:
        raise ValueError('Only a verified canonical edition may be used')
    leaderboard = build_next6_xpts(bootstrap, view)
    by_id = {row['player_id']: row for row in leaderboard['rows']}
    clubs = {club['short_name']: club for club in bootstrap['teams']}
    for row in leaderboard['rows']:
        for week in row['weeks']:
            for fixture in week['fixtures']:
                fixture['opponent_club_code'] = clubs[fixture['opponent']]['code']
    scenes = []
    for scene in plan['scene_routes']:
        ids = scene['player_ids']
        absent = [pid for pid in ids if pid not in by_id]
        sources = scene['data_sources']
        scenes.append({'section': scene['section'], 'sources': sources,
                       'player_cards': [by_id[pid] for pid in ids if pid in by_id],
                       'missing_player_ids': absent,
                       'ambiguous_players': scene['ambiguous_players'],
                       'unbound_sources': [s for s in sources if s not in ('NEXT6_XPTS', 'MANAGER_REVIEW')]})
    return {'schema': 'studio-canonical-bindings-v1',
            'provenance': {key: receipt[key] for key in
                           ('season', 'start_gameweek', 'calculated_at', 'engine_commit', 'run_id', 'forecast_sha256')},
            'next6_xpts': leaderboard, 'scenes': scenes,
            'status': 'data_bound_not_rendered'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--episode', type=Path, required=True)
    parser.add_argument('--master-directory', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    try:
        plan = json.loads(args.episode.read_bytes())
        receipt = json.loads((args.master_directory / 'receipt.json').read_bytes())
        verify_master_checkout(args.master_directory, receipt)
        with gzip.open(args.master_directory / 'current-predictions.json.gz', 'rb') as stream:
            raw = stream.read(MAX_FORECAST_BYTES + 1)
        bootstrap, fixtures = fetch('bootstrap-static/'), fetch('fixtures/')
        view = canonical_view(raw, receipt, bootstrap, fixtures, plan['target_gameweek'])
        bindings = bind_model(plan, bootstrap, fixtures, view, receipt)
        fd = os.open(args.output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, 'w', encoding='utf-8') as stream:
            json.dump(bindings, stream, ensure_ascii=False, allow_nan=False)
    except (ValueError, KeyError, OSError, RuntimeError, TypeError) as exc:
        # Do not emit raw script, manager identifiers, or underlying payloads.
        raise SystemExit('Studio canonical forecast binding failed: verify current master edition, roster, fixture schedule and target Gameweek.') from None
    print('Verified MY-FPL-DATA edition bound to Studio player cards and next-six-GW leaderboard.')
    if any(s['unbound_sources'] or s['missing_player_ids'] or s['ambiguous_players'] for s in bindings['scenes']):
        print('Some scene data remains unresolved. No rendering or publication performed.')


if __name__ == '__main__':
    main()
