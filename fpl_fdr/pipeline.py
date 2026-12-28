"""Fetch → normalise → backtest → select → forecast → export → Drive delivery."""
from __future__ import annotations

import hashlib
import json
import math
import time
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from pathlib import Path

import numpy as np

from .temporal import archive_feeds, validate_timing, instant as observation_time
from . import MODEL_VERSION
from . import availability, baseline_audit, calendar, odds, schedule as schedule_data, forward, history
from .assets import load as load_assets
from .backtest import metrics, run_incumbent as backtest
from .config import load
from .excel import export as excel_export
from .feeds import Client, bootstrap as validate_bootstrap, fixtures as validate_fixtures
from .normalise import matches
from .probabilities import band, calibrated, score_matrix, summary
from .render import export as render_export
from .display_windows import STEMS
from .source import collect, module
from .temporal import training_rows


def write_source_package(output: Path, source_root: Path) -> None:
    """Bundle original binary assets while keeping the readable code export UTF-8."""
    import zipfile
    docs = [source_root/'RESEARCH_AND_DESIGN.md',source_root/'README.md']
    for document in docs:
        (output/document.name).write_bytes(document.read_bytes())
    files = sorted(p for p in source_root.rglob('*') if p.is_file() and '__pycache__' not in p.parts and p.suffix != '.pyc')
    workflow = source_root.parent/'.github/workflows/fpl-fdr.yml'
    files.append(workflow)
    with zipfile.ZipFile(output/'FPL-FDR_SOURCE.zip','w',zipfile.ZIP_DEFLATED) as bundle:
        for path in files:
            bundle.write(path,path.relative_to(source_root.parent))
    code = '# FPL-FDR — complete current source\n'
    for path in files:
        relative = path.relative_to(source_root.parent)
        if path.suffix.lower() in {'.png', '.jpg', '.jpeg', '.webp'}:
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            code += f'\n## {relative}\n\nBinary artwork in FPL-FDR_SOURCE.zip (SHA-256: `{digest}`).\n'
        else:
            language = 'python' if path.suffix == '.py' else ''
            code += f'\n## {relative}\n\n```{language}\n{path.read_text(encoding="utf-8")}\n```\n'
    (output/'FPL-FDR_FULL_CODE.md').write_text(code)


def season_of(boot: dict) -> str:
    """Use official deadlines, never the calendar year of the refresh host."""
    year = min(int(event['deadline_time'][:4]) for event in boot['events'])
    return f'{year}-{str(year + 1)[-2:]}'


def archived_report(previous: dict, fixtures: list[dict], boot: dict, config: dict) -> dict:
    """Score pre-deadline selected-model ledger entries with stable fixture identity."""
    rows, excluded = [], 0
    events = {e['id']: e for e in boot['events']}
    for f in fixtures:
        entry = previous.get('forecast_ledger', {}).get(str(f['id']))
        if not f.get('finished') or not entry:
            continue
        try:
            cutoff = schedule_data.instant(events[f['event']]['deadline_time'])
            kickoff = schedule_data.instant(f['kickoff_time'])
            stamp = schedule_data.instant(entry['as_of_utc'])
            valid = (stamp < min(cutoff,kickoff) and entry.get('production_model') == 'baseline'
                     and bool(entry.get('verified_storage_time'))
                     and entry.get('model_version') == config['model_version']
                     and entry.get('gameweek') == f['event']
                     and entry.get('home_team_id') == f['team_h'] and entry.get('away_team_id') == f['team_a']
                     and schedule_data.instant(entry['kickoff_utc']) == kickoff
                     and schedule_data.instant(entry['deadline_utc']) == cutoff)
            if not valid:
                excluded += 1
                continue
            r = {'fixture_id': f['id'], 'gameweek': f['event'], 'home_goals': f['team_h_score'], 'away_goals': f['team_a_score']}
            r.update({'arch_' + k: v for k, v in entry['prediction'].items()})
            r.update(official_home_fdr=entry.get('official_home_fdr'), official_away_fdr=entry.get('official_away_fdr'), listed_rest=entry.get('listed_rest'), score_intervals=entry.get('score_intervals'))
            rows.append(r)
        except (KeyError, ValueError, TypeError):
            excluded += 1
    completed = sum(bool(f.get('finished')) for f in fixtures)
    from .provider_benchmark import official_rank_benchmark
    from .congestion import congestion_report
    from .uncertainty import interval_coverage
    return {'status':'verified original pre-deadline incumbent forecasts',
            'provider_benchmark':official_rank_benchmark(rows, config),
            'congestion':congestion_report(rows),
            'interval_coverage':interval_coverage(rows),
            'scored_fixtures':len(rows), 'excluded_identity_or_legacy':excluded,
            'completed_fixtures_missing_forecasts':completed-len(rows),
            'metrics':metrics(rows,'arch_',config) if rows else None}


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


def single_forecast_archive(fixture_rows, events, ledger_updates, recorded_at, fresh):
    """Record only original, fresh, pre-deadline and pre-kickoff predictions."""
    single_forecasts = {}
    for fixture in fixture_rows:
        fid = str(fixture['id'])
        if fid not in ledger_updates or fixture.get('started') or fixture.get('finished') or not fixture.get('kickoff_time') or fixture.get('event') not in events:
            continue
        deadline = schedule_data.instant(events[fixture['event']]['deadline_time'])
        kickoff = schedule_data.instant(fixture['kickoff_time'])
        if fresh and recorded_at < min(deadline, kickoff):
            single_forecasts[fid] = {**ledger_updates[fid], 'as_of_utc':recorded_at.isoformat(),
                'gameweek':fixture['event'], 'home_team_id':fixture['team_h'], 'away_team_id':fixture['team_a'],
                'deadline_utc':deadline.isoformat(), 'kickoff_utc':kickoff.isoformat(), 'production_model':'baseline'}
    return single_forecasts


def run(output: Path, cache: Path, *, snapshot: Path | None = None, publish: bool = False, defer_delivery: bool = False, config_path: Path | None = None) -> dict:
    """Preserve old Drive exports on failure; only publish after complete local verification."""
    started = time.monotonic()
    config = load(config_path)
    output.mkdir(parents=True, exist_ok=True)
    cache.mkdir(parents=True, exist_ok=True)
    now = datetime.now(timezone.utc)
    generated_at = now.isoformat()
    if snapshot and publish:
        raise ValueError('Saved-snapshot replay cannot publish or advance the live forecast ledger')
    client = Client(cache/'feeds', config['source'], now)
    def stage(name):
        print(f'FPL-FDR: {name}',flush=True)
    stage('Read and validate official data')
    warnings = []
    if snapshot:
        boot = json.loads((snapshot/'bootstrap-static.json').read_text())
        fixture_rows = json.loads((snapshot/'fixtures.json').read_text())
        receipt = json.loads((snapshot/'rebuild_inputs/fpl_core_refresh_report.json').read_text())
        now = datetime.fromisoformat(receipt['checked_at'])
        offline_core = snapshot/'rebuild_inputs/fpl_core_live'/receipt['commit']
        source_stamp = now.isoformat()
        warnings.append('Saved source snapshot; no current odds or player-news requests made')
    else:
        base_url = config['source']['fpl_base']
        boot_feed = client.feed('bootstrap', base_url+'bootstrap-static/', 'bootstrap', validate_bootstrap, force_refresh=True)
        fixtures_feed = client.feed('fixtures', base_url+'fixtures/', 'fixtures', validate_fixtures, force_refresh=True)
        try:
            news_feed = client.feed('player_news', base_url+'bootstrap-static/', 'news', validate_bootstrap)
        except RuntimeError:
            news_feed = replace(boot_feed,stale=True)
            client.feeds['player_news'] = news_feed
            warnings.append('Player-news refresh unavailable; last-good bootstrap availability retained and marked stale')
        boot, fixture_rows = dict(boot_feed.data), fixtures_feed.data
        boot['elements'] = news_feed.data['elements']
        source_stamp = min(f.as_of_utc for f in (boot_feed, fixtures_feed, news_feed))
        offline_core = None
    validate_bootstrap(boot)
    validate_fixtures(fixture_rows)
    teams, events = {t['id'] for t in boot['teams']}, {e['id']: e for e in boot['events']}
    if any(f['team_h'] not in teams or f['team_a'] not in teams or (f.get('event') is not None and f['event'] not in events) for f in fixture_rows):
        raise ValueError('Fixtures and bootstrap disagree on club or event identities')
    season = season_of(boot)
    from .drive import Drive
    drive = Drive({**config['source'], **config['drive']}, now) if publish else None
    state_path = cache/f'state-{season}.json'
    previous = {} if snapshot else (drive.read_state(season) if drive else {})
    if not snapshot and not previous and state_path.exists():
        previous = json.loads(state_path.read_text())
    inputs = cache/season
    inputs.mkdir(exist_ok=True)
    model = module(client, inputs, config['source'])
    stage('Verify VORTEX source and match coverage')
    try:
        base, raw = collect(model, client, boot, fixture_rows, inputs, now, offline_core)
    except RuntimeError as exc:
        if snapshot or not str(exc).startswith("Current-season coverage gaps:"):
            raise
        stage("Archive incomplete. Checking independent bookmaker coverage before stopping")
        (output/'fdr_coverage_report.json').write_bytes((inputs/'fdr_coverage_report.json').read_bytes())
        from .market_coverage import recover
        from .market_board import build
        try:
            quotes, status = odds.collect(client, boot, fixture_rows, now, config['market'], model._vx_norm_team_name)
        except RuntimeError:
            quotes, status = {}, "No live market feed"
            for error in client.errors:
                if error.startswith("market_odds:"):
                    print(error, flush=True)
        observed = datetime.now(timezone.utc)
        recovered, diagnostics = recover(client.feeds.get('market_odds'), boot['teams'], fixture_rows,
                                         observed, config['market'], model._vx_norm_team_name)
        board = build(boot['teams'], boot['events'], fixture_rows, {**recovered, **quotes}, observed, config)
        stage(f"Market GW{board['gameweek']}: {board['covered']}/{len(board['matches'])} fixtures. {status}")
        (output/'market_intelligence.json').write_text(json.dumps(board, indent=2))
        (output/'market_coverage.json').write_text(json.dumps(diagnostics, indent=2))
        raise
    training = matches(model.PHASE1_FPL_CORE_ROOT, model, boot)
    replay_dir = inputs/'replay'
    stage('Replay the single selected incumbent without future matches')
    baseline = baseline_audit.run(boot, fixture_rows, model, raw, replay_dir, completion_hours=config['strength']['completion_buffer_hours'])
    report, calibration = backtest(baseline, config, output)
    evaluated = json.loads((output/'backtest_predictions.json').read_text())
    # Archive scoring is performed below, after verifying original storage receipts.
    report['replay_selected'] = report['selected']
    # State is a compact convenience index, not independently persisted evidence.
    # Production scoring recovers actual original snapshots from the existing
    # Drive archive; local dry runs retain diagnostics without granting promotion.
    verified_index, history_report, verified_single = history.reconcile(
        drive,cache,season,single_fingerprint=forward.fingerprint(config)) if drive else ({}, {
        'status':'original remote evidence not verified in non-publishing dry run',
        'new_external_data_imports':0}, {})
    # Pre-migration paired forecasts are admissible only if the exact baseline
    # fingerprint and original timing have been verified.
    for pair in verified_index.values():
        if pair['fingerprint'] != forward.fingerprint(config):
            continue
        fid = str(pair['fixture_id'])
        old = verified_single.get(fid)
        if old and schedule_data.instant(old['as_of_utc']) >= schedule_data.instant(pair['as_of_utc']):
            continue
        verified_single[fid] = {k:pair[k] for k in ('gameweek','home_team_id','away_team_id','as_of_utc','deadline_utc','kickoff_utc')}
        verified_single[fid].update(production_model='baseline',model_version=config['model_version'],prediction=pair['base'],verified_storage_time='verified original paired receipt',
                                    official_home_fdr=pair.get('official_home_fdr'), official_away_fdr=pair.get('official_away_fdr'))
    report['archived_forecast_evaluation'] = archived_report({'forecast_ledger':verified_single}, fixture_rows, boot, config)
    # Calendar GW windows, using only the latest independently verified original
    # prediction per fixture. Not a six-GW-origin forecast accuracy claim.
    completed_gws = sorted(e['id'] for e in boot['events'] if e.get('finished'))
    rolling = {}
    for span in (5, 10):
        weeks = completed_gws[-span:]
        subset = [f for f in fixture_rows if f.get('event') in weeks]
        rolling[str(span)] = {'weeks':weeks, **archived_report(
            {'forecast_ledger':verified_single}, subset, boot, config)}
    report['interval_coverage'] = report['archived_forecast_evaluation']['interval_coverage']
    (output/'interval_coverage.json').write_text(json.dumps(report['interval_coverage'], indent=2))
    report['congestion'] = report['archived_forecast_evaluation']['congestion']
    (output/'congestion_validation.json').write_text(json.dumps(report['congestion'], indent=2))
    report['provider_benchmark'] = report['archived_forecast_evaluation']['provider_benchmark']
    (output/'provider_benchmark.json').write_text(json.dumps(report['provider_benchmark'], indent=2))
    report['rolling_live_accuracy'] = rolling
    (output/'rolling_live_accuracy.json').write_text(json.dumps(rolling, indent=2))
    forward_report = forward.evaluate(verified_index, fixture_rows, boot, config)
    forward_report['production_promotion_enabled'] = False
    forward_report['history'] = history_report
    forward_report['unverified_state_index_entries'] = history.unverified_state_entries(previous.get('paired_forecast_index',{}), verified_index)
    (output/'history_report.json').write_text(json.dumps(history_report,indent=2))
    (output/'historical_validation.json').write_text(json.dumps({'fixtures':len(evaluated), 'baseline':report.get('metrics',{}).get('baseline'), 'scope':'single incumbent reconstructed replay'},indent=2))
    report['forward_validation'] = forward_report
    report['selected'] = 'baseline'
    report['production_selection_reason'] = 'Single incumbent retained after GW1–14 comparison; no automatic promotion'
    report['automatic_model_promotion'] = False
    (output/'backtest_report.json').write_text(json.dumps(report,indent=2))
    (output/'forward_validation.json').write_text(json.dumps(forward_report,indent=2))
    with (output/'BACKTEST.md').open('a') as handle:
        handle.write('\n## Production decision\n\n'+report['selected']+' — '+report['production_selection_reason']+'\n')
    # Preserve the incumbent market-weight effective sample counts exactly,
    # without fitting an unused challenger team-strength model.
    counts = {}
    strength_cfg = config['strength']
    full_season = f'{int(season[:4])}-{int(season[:4])+1}'
    for match in training_rows(training, now):
        kickoff = schedule_data.instant(match['kickoff'])
        if match['season'] != full_season or kickoff + timedelta(hours=strength_cfg['completion_buffer_hours']) >= now:
            continue
        weight = .5 ** ((now-kickoff).total_seconds()/86400/strength_cfg['half_life_days'])
        if match['red_card']:
            weight *= strength_cfg['red_card_weight']
        for side in ('home','away'):
            counts[match[side]] = counts.get(match[side],0.) + weight
    state = SimpleNamespace(counts=counts)
    summaries = {}
    stage('Read availability and fresh market data')
    if not snapshot:
        for player in boot['elements']:
            if player.get('status') == 'a' or int(player.get('minutes') or 0) < config['availability']['minimum_minutes']:
                continue
            try:
                def valid_summary(data):
                    if not isinstance(data.get('history'),list):
                        raise ValueError('Invalid player summary')
                feed = client.feed(f"element-{player['id']}", config['source']['fpl_base']+f"element-summary/{player['id']}/", 'history', valid_summary)
                if not feed.stale:
                    summaries[player['id']] = feed.data
            except (RuntimeError, ValueError):
                warnings.append(f"Player {player['id']} summary unavailable; season-minute fallback")
    available = availability.estimate(boot, summaries, config['availability'])
    market, market_status = {}, 'Not requested in saved-snapshot replay'
    if not snapshot:
        try:
            market, market_status = odds.collect(client, boot, fixture_rows, now, config['market'], model._vx_norm_team_name)
        except RuntimeError:
            market_status = 'Market unavailable; model-only forecasts'
    if not market:
        warnings.append(market_status)
    rows, ledger_updates = forecasts(boot, fixture_rows, base, state, calibration, report, evaluated, market, available, config, now, source_stamp)
    for row in rows:
        row['generated_at_utc'] = generated_at
    supplement, schedule_status = schedule_data.collect(client, boot['teams'], now, config['schedule']) if not snapshot else ({'events':[], 'complete_club_coverage':[]}, 'PL-only: saved replay; supplemental schedule not requested')
    if not snapshot:
        supplement, retained = schedule_data.recent_listings(
            supplement, previous.get('recent_competition_listings', []), boot['teams'], now, config['schedule'])
        if retained:
            if schedule_status.startswith('PL-only'):
                schedule_status = 'No fresh supplemental fixtures; recent listed club kickoffs retained; coverage incomplete'
            else:
                schedule_status += f' · {retained} recent listed club kickoffs retained'
    rows = schedule_data.enrich(rows, fixture_rows, boot['teams'], supplement, config['schedule'])
    schedule = calendar.build(boot['teams'], boot['events'], fixture_rows, previous, source_stamp)
    pairs = []
    paired_index = previous.get('paired_forecast_index',{})
    archive_receipt = None
    if not snapshot:
        # No second live forecast. Keep historical paired archives readable; new
        # snapshots retain the single production prediction and original inputs.
        recorded_at = datetime.now(timezone.utc)
        fresh = not any(f.stale for f in client.feeds.values())
        single_forecasts = single_forecast_archive(fixture_rows, events, ledger_updates, recorded_at, fresh)
        for row in rows:
            record = single_forecasts.get(str(row['fixture_id']))
            if record is not None:
                side = 'home' if row['venue'] == 'H' else 'away'
                record.setdefault('listed_rest', {})[side] = {'days':row.get('rest_days'), 'basis':row.get('rest_basis')}
        receipts = {k:{'as_of_utc':client.feeds[k].as_of_utc,**r} for k,r in archive_feeds(client,recorded_at).items()}
        core_receipt = json.loads((inputs/'core_observation.json').read_text())
        if validate_timing(core_receipt) > observation_time(recorded_at):
            raise ValueError('Core collection observed after forecast information time')
        receipts['core_inputs'] = core_receipt
        evidence = {'schema':forward.REVISION,'season':season,'as_of_utc':recorded_at.isoformat(),
                    'source_as_of_utc':source_stamp,'fingerprint':forward.fingerprint(config),
                    'selected':report['selected'],'eligible_for_scoring':fresh,'pairs':pairs,'single_forecasts':single_forecasts,
                    'official_bootstrap':boot,'official_fixtures':fixture_rows,'availability':available,
                    'market':market,'schedule':supplement,'calibration':calibration,
                    'raw_match_sha256':hashlib.sha256((inputs/'matched_team_history.csv').read_bytes()).hexdigest(),
                    'raw_match_csv':(inputs/'matched_team_history.csv').read_text(), 'training_matches':training,'source_receipts':receipts,
                    'historical_backtest_predictions':evaluated, 'historical_backtest_report':report}
        path,digest=forward.archive_file(cache,season,recorded_at,evidence)
        archive_receipt={'file':path.name,'sha256_uncompressed':digest,'pairs':len(pairs),'single_forecasts':len(single_forecasts),'eligible_for_scoring':fresh}
        if drive:
            archive_parent=drive.folder(drive.folder(drive.root,'FORECAST-EVIDENCE'),season)
            if drive.find(archive_parent,path.name):
                raise RuntimeError('Immutable forecast archive name already exists')
            archive_receipt['drive']=drive.upload(archive_parent,path)
    health={'status':'observed input coverage; not evidence of predictive improvement',
            'archive_matches':len(training),'matches_missing_xg':sum(r['home_xg'] is None or r['away_xg'] is None for r in training),
            'official_clubs':len(teams),'market_fixtures':len(market),'fresh_player_summaries':len(summaries),
            'supplemental_events':len(supplement.get('events',[])),'schedule_status':schedule_status,
            'stale_feeds':[k for k,v in client.feeds.items() if v.stale],
            'forecast_archive':archive_receipt,'player_fpl_validation':'not available',
            'research_only':['predicted XI and replacement quality','goalkeeper post-shot xG','fatigue/travel','cross-league strength','continuous FDR and ablation','player-level FPL points']}
    (output/'data_quality.json').write_text(json.dumps(health,indent=2))
    gameweeks = sorted(events)
    payload = {'season':season, 'model_version':config['model_version'], 'as_of_utc':source_stamp, 'generated_at_utc':generated_at,
               'prediction_as_of_utc':recorded_at.isoformat() if not snapshot else now.isoformat(),
               'execution_mode':'saved-snapshot replay' if snapshot else 'live',
               'preview_gw':min((e['id'] for e in boot['events'] if not e.get('finished') and schedule_data.instant(e['deadline_time']) > (recorded_at if not snapshot else now)), default=None),
               'teams':boot['teams'], 'events':boot['events'], 'gameweeks':gameweeks, 'rows':rows, 'calendar':schedule, 'backtest':report,
               'selected_model':'VORTEX '+report['selected']+ (f" + market ({len(market)} fixtures)" if market else ' / no market odds'),
               'swings':calendar.swings(rows, boot['teams'], gameweeks, config['presentation']['swing_window'], config['presentation']['swing_threshold']),
               'schedule_status':schedule_status, 'supplemental_schedule':supplement,
               'odds_updated_utc':min((r['market_as_of_utc'] for r in rows if r.get('market_as_of_utc')), default=None),
               'market_fixtures_applied':len({r['fixture_id'] for r in rows if r.get('market_weight',0)>0}),
               'stale':any(f.stale for f in client.feeds.values()), 'warnings':warnings+client.errors, 'market_status':market_status}
    if not snapshot:
        from hub_inputs import team_inputs
        payload["hub_inputs"] = team_inputs(boot, fixture_rows)
    from .market_board import build as build_market_board
    from .market_coverage import recover
    # Use the already retrieved raw market response: the incumbent's strict
    # 2.5-line filter is not a coverage contract for the standalone market board.
    feed = client.feeds.get('market_odds') if not snapshot else None
    observed = schedule_data.instant(feed.as_of_utc) if feed is not None else now
    recovered, market_diagnostics = recover(feed,boot['teams'],fixture_rows,observed,
        config['market'],model._vx_norm_team_name)
    market_only = {**recovered, **market}
    # Keep the original valid 2.5-market estimates where available.
    board = build_market_board(boot['teams'],boot['events'],fixture_rows,
        market_only,recorded_at if not snapshot else now,config)
    if not snapshot:
        from .solio import fallback
        market_diagnostics["bookmaker_covered"] = board["covered"]
        board = fallback(board, client, boot, fixture_rows, datetime.now(timezone.utc))
        market_diagnostics["source"] = board.get("source", "bookmakers")
    from .market_comparison import compare as compare_last_market
    board['last_market'] = compare_last_market(
        boot['teams'], boot['events'], fixture_rows, training,
        client.snapshots if not snapshot else None, recorded_at if not snapshot else now,
        config, model._vx_norm_team_name,
        closing=(lambda url: client.request(url, binary=True)) if not snapshot else None)
    payload['market_intelligence'] = board
    missing = [g['fixture_id'] for g in board['matches'] if g['estimate'] is None]
    market_diagnostics.update(gameweek=board['gameweek'],covered=board['covered'],
        scheduled=len(board['matches']),missing_fixture_ids=missing,
        one_x_two_only=board['one_x_two_only'])
    (output/'market_intelligence.json').write_text(json.dumps(board,indent=2))
    (output/'market_coverage.json').write_text(json.dumps(market_diagnostics,indent=2))
    print(f"FPL-FDR: Market GW{board['gameweek']}: {board['covered']}/{len(board['matches'])} fixtures; "
          f"{board['one_x_two_only']} 1X2-only; missing IDs {missing}",flush=True)
    if publish and missing:
        warning = (f"Market GW{board['gameweek']} incomplete: {board['covered']}/{len(board['matches'])}. "
                   "Standalone market image and caption withheld. See market_coverage.json")
        warnings.append(warning)
        print(f"::warning::{warning}", flush=True)
        for error in client.errors:
            if error.startswith("market_odds:"):
                print(error, flush=True)
    (output/'forecasts.json').write_text(json.dumps(payload,indent=2))
    stage('Generate Excel, HTML, images and captions')
    assets = load_assets(client, cache/'assets', boot['teams'], config['presentation'])
    excel_export(payload, output, config['presentation'], assets)
    images = render_export(payload, assets, output, config['presentation'], tomorrow_only=True)
    # Preserve the latest pre-deadline forecast; completed/post-deadline forecasts cannot rewrite it.
    ledger = dict(previous.get('forecast_ledger',{}))
    ledger.update(verified_single)
    deadlines = {e['id']:datetime.fromisoformat(e['deadline_time'].replace('Z','+00:00')) for e in boot['events']}
    if not snapshot:
        ledger.update(single_forecasts)
    new_state = {'season':season, 'model_version':config['model_version'], 'forecast_ledger':ledger, 'paired_forecast_index':paired_index,
                 'recent_competition_listings':schedule_data.remember_listings(supplement, now),
                 'calendar':{r['key']:r for r in schedule}, 'fixtures':{str(f['id']):{k:f.get(k) for k in ('event','kickoff_time','finished')} for f in fixture_rows}}
    (output/'state.json').write_text(json.dumps(new_state,indent=2))
    (output/'config_used.json').write_text(json.dumps(config,indent=2))
    for name in ('fdr_coverage_report.json','fpl_core_refresh_report.json'):
        if (inputs/name).exists():
            (output/name).write_bytes((inputs/name).read_bytes())
    (output/'failure.json').unlink(missing_ok=True)
    write_source_package(output, Path(__file__).parent)
    checksums = {p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(output.iterdir()) if p.is_file() and p.name not in ('manifest.json','run_summary.json','publication.json','drive_receipt.json')}
    (output/'manifest.json').write_text(json.dumps({'model_version':config['model_version'],'season':season,'as_of_utc':source_stamp,'sha256':checksums},indent=2))
    summary_report = {'status':'generated', 'season':season, 'rows_written':len(rows), 'images':len(images), 'html_views':1 if (output/'FPL-FDR.html').is_file() else 0, 'html_tabs':len(STEMS) if (output/'FPL-FDR.html').is_file() else 0,
                      'feeds_stale':[name for name,f in client.feeds.items() if f.stale], 'errors':client.errors, 'warnings':warnings,
                      'selected_model':report['selected'], 'forward_promotion_passed':False, 'archive':archive_receipt, 'backtest_fixtures':len(baseline), 'market_fixtures':len(market), 'market_board_covered':board['covered'], 'market_board_scheduled':len(board['matches']), 'market_board_one_x_two_only':board['one_x_two_only'], 'supplemental_events':len(supplement.get('events',[])), 'schedule_status':schedule_status, 'competition_sources':supplement.get('source_status',{}), 'wall_seconds':round(time.monotonic()-started,2)}
    (output/'run_summary.json').write_text(json.dumps(summary_report,indent=2))
    if drive and not defer_delivery:
        stage('Upload and verify dedicated Google Drive outputs')
        next_events = [e['id'] for e in boot['events'] if deadlines[e['id']] > now]
        gw = min(next_events) if next_events else max(events)
        from .combined import fdr
        fdr(drive, output, season, output/'state.json', summary_report)
    if not snapshot:
        state_path.write_text(json.dumps(new_state,indent=2))
    return summary_report
