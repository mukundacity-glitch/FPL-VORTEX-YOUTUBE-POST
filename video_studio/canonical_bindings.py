"""Bind Studio forecasts to the verified MY-FPL-DATA edition; never recalculate."""
import argparse
import gzip
import json
import os
import subprocess
import tempfile
from pathlib import Path

from video_studio.episode_inputs import fetch
from video_studio.next6_xpts import build_next6_xpts
from video_studio.master_reports import build_reports, load_observations
from video_studio.colab_report_bindings import build_colab_observations
from video_studio.xg_player_stats import build_xg_player_stats
from video_studio.owned_game_state import load_game_state
from video_studio.official_assets import stage_assets
from video_studio.player_history import historical_points
from video_studio.archive_reports import load_current_observed_reports
from vortex.day1_master_xpts import canonical_view, verify_master_checkout, MAX_FORECAST_BYTES


def bind_model(plan, bootstrap, fixtures, view, receipt, *, reports=None, blocked=None, observations=None, shot_maps=None, point_history=None):
    if plan['target_gameweek'] != view['start_gameweek']:
        raise ValueError('Script and model target Gameweeks differ')
    if view['forecast_recomputed'] is not False or view['forecast_sha256'] != receipt['forecast_sha256']:
        raise ValueError('Only a verified canonical edition may be used')
    leaderboard = build_next6_xpts(bootstrap, view)
    all_players = leaderboard['rows'] + leaderboard.get('unranked_rows', [])
    by_id = {row['player_id']: row for row in all_players}
    clubs = {club['short_name']: club for club in bootstrap['teams']}
    for row in all_players:
        for week in row['weeks']:
            for fixture in week['fixtures']:
                fixture['opponent_club_code'] = clubs[fixture['opponent']]['code']
    reports = dict(reports or {})
    blocked = dict(blocked or {})
    observations = observations or {}
    shot_maps = shot_maps or {}
    if plan.get('review') is not None:
        reports['MANAGER_REVIEW'] = plan['review']
    roster={p['id']:p for p in bootstrap['elements']}
    for row in all_players:
        p=roster[row['player_id']]
        row['full_name']=' '.join(str(p.get(k) or '') for k in ('first_name','second_name')).strip() or row['name']
        row['ownership_pct']=float(p['selected_by_percent']) if p.get('selected_by_percent') is not None else None
        row['historical_points']=(point_history or {}).get(row['player_id'],[])
        row['observed'] = observations.get(row['player_id'])
        row['shot_heatmap'] = shot_maps.get(row['player_id'])
    scenes = []
    for scene in plan['scene_routes']:
        ids = scene['player_ids']
        absent = [pid for pid in ids if pid not in by_id]
        sources = scene['data_sources']
        scenes.append({'section': scene['section'], 'sources': sources,
                       'player_cards': [by_id[pid] for pid in ids if pid in by_id],
                       'missing_player_ids': absent,
                       'ambiguous_players': scene['ambiguous_players'],
                       'unbound_sources': [s for s in sources if s != 'NEXT6_XPTS' and s not in reports],
                       'blocked_source_reasons': {s: blocked.get(s, 'Verified report not available') for s in sources if s != 'NEXT6_XPTS' and s not in reports}})
    return {'schema': 'studio-canonical-bindings-v1',
            'provenance': {key: receipt[key] for key in
                           ('season', 'start_gameweek', 'calculated_at', 'engine_commit', 'run_id', 'forecast_sha256')},
            'next6_xpts': leaderboard, 'reports': reports, 'blocked_reports': blocked, 'scenes': scenes,
            'status': 'data_bound_not_rendered'}


def report_asset_ids(bindings):
    """Stage only identities on the visible sixteen-row boards and manager squad."""
    players=set();teams=set()
    for report in [*bindings['reports'].values(),bindings['next6_xpts']]:
        for row in report.get('rows',[])[:16]:
            if 'player_id' in row:
                players.add(row['player_id'])
            elif 'team_id' in row:
                teams.add(row['team_id'])
        for key in ('transfer_in_rows','transfer_out_rows'):
            for row in report.get(key,[])[:8]:players.add(row['player_id'])
        for row in report.get('squad',[]):
            if 'player_id' in row:players.add(row['player_id'])
        for key in ('wildcard_view','free_hit_view'):
            for row in (report.get(key) or {}).get('squad',[]):players.add(row['player_id'])
    return players,teams


REQUIRED_RANKED_REPORTS=('TEAM_STATS','xG','DEFCON','GAME_STATE','OPPONENT_EXPLOIT','OWNERSHIP','NEXT6_XPTS')


def coverage_issues(bindings):
    issues=[]
    for source in REQUIRED_RANKED_REPORTS:
        data=bindings['next6_xpts'] if source=='NEXT6_XPTS' else bindings['reports'].get(source)
        count=len(data['rows']) if data else 0
        if count<16:
            reason=bindings['blocked_reports'].get(source,'fewer than sixteen eligible verified rows')
            issues.append(f'{source}: {count}/16 rows; {reason}')
    market=bindings['reports'].get('OWNERSHIP',{})
    if not market.get('transfer_counters_available') or any(len(market.get(key,[]))<8 for key in ('transfer_in_rows','transfer_out_rows')):
        issues.append('OWNERSHIP: complete current transfer-in/out boards not available')
    chips=bindings['reports'].get('CHIP_STRATEGY',{})
    if not chips.get('wildcard_view') or not chips.get('free_hit_view'):
        issues.append('CHIP_STRATEGY: verified wildcard/free-hit squads missing')
    return issues


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--episode', type=Path, required=True)
    parser.add_argument('--master-directory', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--observation-directory', type=Path)
    parser.add_argument('--history-directory', type=Path)
    parser.add_argument('--asset-directory', type=Path)
    parser.add_argument('--require-ranked-reports', action='store_true')
    args = parser.parse_args()
    try:
        plan = json.loads(args.episode.read_bytes())
        receipt = json.loads((args.master_directory / 'receipt.json').read_bytes())
        verify_master_checkout(args.master_directory, receipt)
        with gzip.open(args.master_directory / 'current-predictions.json.gz', 'rb') as stream:
            raw = stream.read(MAX_FORECAST_BYTES + 1)
        bootstrap, fixtures = fetch('bootstrap-static/'), fetch('fixtures/')
        view = canonical_view(raw, receipt, bootstrap, fixtures, plan['target_gameweek'])
        players = clubs = commit = None
        if args.observation_directory is not None:
            try:
                players, clubs, commit = load_observations(args.observation_directory)
            except (ValueError, KeyError, OSError, RuntimeError, TypeError, subprocess.CalledProcessError):
                print('Master observations unavailable or failed integrity checks; affected reports blocked.')
        document = json.loads(raw)
        reports, blocked, observations = build_reports(document, players, clubs, observation_commit=commit)
        # Use the original Colab completed-fixture calculation for descriptive
        # boards. It includes verified provisional fixtures without changing the
        # settled historical cutoff of the canonical forecasting engine.
        with tempfile.TemporaryDirectory(prefix='studio-colab-observations-') as cache:
            colab_reports, observations = build_colab_observations(bootstrap, fixtures,
                target_gameweek=plan['target_gameweek'], cache_dir=Path(cache), fetch=fetch)
        reports.update(colab_reports)
        for source in colab_reports:
            blocked.pop(source, None)
        print('Colab completed-fixture observations reconciled through the previous Gameweek.')
        maps = {}
        if document['metadata']['provider_commit'] != receipt['provider_commit']:
            raise ValueError('Forecast and observation provider commit differ')
        try:
            supplement={}
            historical, unavailable, maps = load_current_observed_reports(document, bootstrap, fixtures,
                observation_rows=list(observations.values()),supplement_out=supplement)
            original=reports['xG']
            reports['xG']={**original,**build_xg_player_stats(bootstrap['elements'],list(observations.values()),supplement)}
            print('Original CC/PENS supplement joined only where official player and fixture coverage agrees.')
            reports.update(historical)
            for source in historical:
                blocked.pop(source, None)
            blocked.update(unavailable)
            print('Pinned current observational match archive checked against completed fixtures.')
        except (ValueError, KeyError, OSError, RuntimeError, TypeError, subprocess.SubprocessError) as exc:
            # Only audited static messages from the archive validator are safe.
            import traceback
            locations=[f'{Path(frame.filename).name}:{frame.lineno}' for frame in traceback.extract_tb(exc.__traceback__) if Path(frame.filename).name in ('archive_reports.py','game_state_math.py','opponent_exploit_math.py')]
            blocked['OPPONENT_EXPLOIT']='Current completed-fixture positional shot or appearance evidence incomplete; older cutoff prohibited'
            print('Pinned historical match archive unavailable or failed coverage checks; no substitute inserted. '+type(exc).__name__+' at '+' -> '.join(locations))
        if args.history_directory is not None:
            reports['GAME_STATE']=load_game_state(args.history_directory,bootstrap,fixtures,plan['target_gameweek'])
            blocked.pop('GAME_STATE',None)
            print('Owned game-state archive reconciled against current official fixture scores and timelines.')
        # Reuse the original joint reference-chip planner on the verified forecast.
        from video_studio.chip_strategy import build_chip_plan
        timing=build_chip_plan(bootstrap,view)
        if timing['forecast_sha256']!=receipt['forecast_sha256'] or timing['gameweek']!=plan['target_gameweek']:
            raise ValueError('Chip timing forecast provenance mismatch')
        reports['CHIP_STRATEGY']['reference_timing']=timing
        print('Original Colab reference-chip schedule calculated from verified canonical forecast.')
        point_history=historical_points(bootstrap,fixtures,plan['target_gameweek'],fetch)
        bindings = bind_model(plan, bootstrap, fixtures, view, receipt, reports=reports,
                              blocked=blocked, observations=observations, shot_maps=maps, point_history=point_history)
        bindings['speech_roster'] = {'elements': [{k: p.get(k) for k in ('id','first_name','second_name','web_name')} for p in bootstrap['elements']],
                                     'teams': [{k: t.get(k) for k in ('id','short_name','name')} for t in bootstrap['teams']]}
        if args.require_ranked_reports:
            issues=coverage_issues(bindings)
            if issues:
                for issue in issues:print('Studio coverage blocker: '+issue,flush=True)
                raise SystemExit('Incomplete ranked report coverage; no video rendered or uploaded.')
            print('Studio coverage: all seven ranked reports contain at least sixteen verified rows.')
        if args.asset_directory is not None:
            # The same roster used to validate the forecast supplies every image identity.
            cards = [row for scene in bindings['scenes'] for row in scene['player_cards']]
            cards.extend(bindings['next6_xpts']['rows'][:16])
            report_players, report_teams = report_asset_ids(bindings)
            bindings['team_codes'] = {str(t['id']):t['code'] for t in bootstrap['teams']}
            bindings['official_assets'] = stage_assets(cards, bootstrap, args.asset_directory,
                report_players=report_players, report_teams=report_teams)
        fd = os.open(args.output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, 'w', encoding='utf-8') as stream:
            json.dump(bindings, stream, ensure_ascii=False, allow_nan=False)
    except (ValueError, KeyError, OSError, RuntimeError, TypeError) as exc:
        # Do not emit raw script, manager identifiers, or underlying payloads.
        raise SystemExit('Studio canonical forecast binding failed: verify current master edition, roster, fixture schedule and target Gameweek.') from None
    print('Verified MY-FPL-DATA edition bound to Studio player cards and next-six-GW leaderboard.')
    if args.asset_directory is not None:
        print('Official player and opponent assets staged; no generated or legacy portraits used.')
    if any(s['unbound_sources'] or s['missing_player_ids'] or s['ambiguous_players'] for s in bindings['scenes']):
        print('Some scene data remains unresolved; affected reports require review.')
    for source,reason in bindings['blocked_reports'].items():
        print(f'Studio report status: {source}: {reason}')


if __name__ == '__main__':
    main()
