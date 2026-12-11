"""Day 3 Topic 1: normalize a verified MY-FPL-DATA edition; no video code."""
import argparse
import base64
from collections import Counter, defaultdict
from datetime import datetime, timezone
import gzip
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

if __package__:
    from .market import market_fields, market_coverage
else:
    from market import market_fields, market_coverage

REPO = 'https://github.com/mukundacity-glitch/MY-FPL-DATA'

def stamp(value):
    result = datetime.fromisoformat(value.replace('Z', '+00:00'))
    if result.utcoffset() is None:
        raise ValueError('Timezone missing')
    return result

def require(ok, message):
    if not ok:
        raise ValueError(message)

def build_payload(doc, receipt, observations, provenance, now, manager, media):
    gw = receipt['start_gameweek']
    require(stamp(receipt['calculated_at']) <= now < stamp(receipt['target_deadline']), 'Forecast not pre-deadline')
    require((now-stamp(receipt['calculated_at'])).total_seconds() <= 12*3600, 'Stale forecast')
    roster = {r['player_id']: r for r in doc['roster']}
    require(len(roster) == len(doc['roster']), 'Duplicate player identity')
    history = Counter()
    for row in doc['player_history']:
        if row['season_label'] == receipt['season'] and row['gameweek'] < gw:
            history[row['player_code']] += row['yellow_cards']
    observed = {r['player_id']:r for r in observations}
    require(len(observed)==len(observations), 'Duplicate observation identity')
    require(set(roster) <= set(observed), 'Market snapshot missing forecast-roster players')
    market_rows = {}
    for pid, player in roster.items():
        obs = observed[pid]
        require(obs['player_code']==player['player_code'], 'Observation player identity mismatch')
        require(obs['team_id']==player['team_id'], 'Observation team identity mismatch')
        market_rows[pid] = market_fields(obs)
    coverage_market = market_coverage(list(market_rows.values()))
    fixtures = defaultdict(list)
    for row in doc['tables']['player_fixture']:
        if row['gameweek'] == gw:
            fixtures[row['player_id']].append(row)
    team_fixtures = {r['fixture_id']:r for r in doc['tables']['team_fixture'] if r['gameweek']==gw}
    teams = {r['id']:r for r in doc['teams']}
    def asset(kind, code):
        require((kind, int(code)) in media, f'Missing required active asset: {kind}:{code}')
        item = media[(kind, int(code))]
        require(item['kind']==kind and item['code']==int(code), 'Asset identity mismatch')
        path = Path(item['file']).resolve()
        require(path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest()==item['sha256'], 'Asset integrity failure')
        return path.relative_to(Path.cwd().resolve()).as_posix()
    # Select the editorial pool independently of asset availability. All selected
    # rows must resolve; only non-selected reserves may be warnings.
    weekly = [r for r in doc['tables']['player_gameweek'] if r['gameweek']==gw]
    eligible = sorted((r for r in weekly if r['coverage']=='complete'),
        key=lambda r:(-r['analytical_xpts'], -r['expected_minutes'], r['player_id']))
    selected = set(manager['squad_player_ids'])
    selected.update(r['player_id'] for r in eligible[:30])
    selected.update(r['player_id'] for r in eligible
        if roster[r['player_id']]['ownership_percent'] < 10 and r['expected_minutes'] >= 45)
    for r in weekly:
        p = roster[r['player_id']]
        if (r['expected_minutes'] is not None and r['expected_minutes'] >= 45
                or p['ownership_percent'] >= 1
                or history.get(p['player_code'],0) >= 4):
            selected.add(r['player_id'])
    candidates = {}
    for row in doc['tables']['player_gameweek']:
        if row['gameweek'] != gw:
            continue
        pid = row['player_id']; p = roster[pid]; obs = observed.get(pid, {})
        if pid not in selected:
            continue
        if obs:
            require(obs['player_code']==p['player_code'], 'Observation player identity mismatch')
        parts = fixtures[pid]; mins = row['expected_minutes']; xp = row['analytical_xpts']
        complete = row['coverage']=='complete'
        rate = (90*sum(f['expected_nonpenalty_goals']+f['expected_assists'] for f in parts)/mins
                if complete and mins and parts else None)
        match_data = []
        for f in parts:
            t = team_fixtures[f['fixture_id']]; side = 'home' if t['home_team_id']==p['team_id'] else 'away'
            other = 'away' if side=='home' else 'home'
            match_data.append(dict(fixture_id=f['fixture_id'], opponent=teams[t[other+'_team_id']]['short_name'],
                opponent_team_id=t[other+'_team_id'], crest=asset('club',teams[t[other+'_team_id']]['code']),
                venue=side, clean_sheet_probability=t[side+'_clean_sheet_probability'], fixture_rating=t['overall_fdr_'+side]))
        yellows = history[p['player_code']] if p['player_code'] in history else None
        candidates[pid] = dict(player_id=pid, player=p['player_name'], team_id=p['team_id'], team=p['team_name'],
            position=p['position'], xPts=xp if complete else None, npxGI_per90=rate,
            ownership_pct=p['ownership_percent'], differential=p['ownership_percent']<10, model_edge_score=None,
            minutes_share_pct=100*mins/(90*len(parts)) if complete and parts else None,
            availability_flag=p['status'], chance_of_playing_pct=p['chance_of_playing_next_round'],
            yellow_cards=yellows, yellow_card_display=f'{yellows}/5' if yellows is not None and gw<=19 else None,
            price_change_momentum=market_rows[pid],
            model_verdict=None, fixtures=match_data, cutout=asset('player',p['player_code']), crest=asset('club',teams[p['team_id']]['code']), player_code=p['player_code'], team_code=teams[p['team_id']]['code'], coverage=row['coverage'])
    require(set(candidates)==selected, 'Incomplete active gameweek roster')
    ranked = sorted((p for p in candidates.values() if p['xPts'] is not None), key=lambda p:(-p['xPts'], -(p['minutes_share_pct'] or 0),p['player_id']))
    require(manager['verified'] is True and manager['gameweek']==gw and manager['season']==receipt['season'], 'Manager target mismatch')
    scope = manager.get('state_scope', 'verified_current_manager_squad')
    picks = sorted(manager['picks'], key=lambda p:p['position'])
    require(len(picks)==15 and len({p['element'] for p in picks})==15, 'Invalid current manager squad')
    def picked(p):
        return dict(candidates[p['element']], C=p['is_captain'], VC=p['is_vice_captain'],
                    selling_price_gbp_m=p['selling_price']/10 if p.get('selling_price') is not None else None, squad_position=p['position'])
    xi=[picked(p) for p in picks if p['position']<=11]
    bench=[dict(picked(p),bench_order=p['position']-11) for p in picks if p['position']>11]
    require(len(xi)==11 and len(bench)==4 and sum(p['C'] for p in xi)==sum(p['VC'] for p in xi)==1, 'Invalid manager XI or captaincy')
    unavailable={'transfer_matrix':'No personalized transfer or roll scenarios', 'model_edge_score':'No published model edge score',
        'model_verdict':'No published PLAY/HOLD/AVOID verdict', 'price_risk':'Price pressure is not a calibrated rise/drop probability'}
    if coverage_market['non_null']['price_pressure_pct'] < coverage_market['players']:
        unavailable['price_pressure_pct']='Upstream price pressure unavailable for some players; consult market coverage'
    return dict(schema_version=1, status='verified_topic3_private_draft', source_repo=provenance,
        meta=dict(gameweek=gw, season=receipt['season'], deadline=receipt['target_deadline'], manager_id=manager['manager_id'], FT=manager['free_transfers'], ITB=manager['bank_gbp_m'], available_chips=manager['available_chips'], active_chip=manager['active_chip']),
        manager_state=manager, players=list(candidates.values()),
        teams=[dict(t,crest=asset('club',t['code'])) for t in teams.values()],
        asset_coverage=dict(players=len(candidates),player_images=len(candidates),teams=len(teams),team_crests=len(teams),missing=0,source_namespace='premierleague25'),
        media_manifest=[dict(item,file=Path(item['file']).resolve().relative_to(Path.cwd().resolve()).as_posix()) for key,item in media.items() if key[0]=='club' or key[1] in {p['player_code'] for p in candidates.values()}],
        active_selection_policy='Squad, top 30 expected-points candidates, differential candidates projected at least 45 minutes, players projected at least 45 minutes or at least 1% ownership, and players with at least four yellow cards',
        model_candidates=ranked, availability_flags=[p for p in candidates.values() if p['availability_flag']!='a' or (p['chance_of_playing_pct'] is not None and p['chance_of_playing_pct']<100)],
        transfer_matrix=dict(status='unavailable', scenarios=[]), bench_order=dict(scope=scope, starting_xi=xi, bench=bench),
        captaincy=dict(ranking=ranked[:10], differentials=[p for p in ranked if p['differential']][:10]),
        final_squad=dict(scope=scope, personalized=True, starting_xi=xi, bench=bench, captain_adjusted_xpts=None, next_gw_chip_notes=None),
        market_coverage=coverage_market, unavailable=unavailable, definitions=dict(npxGI_per90='90 × (forecast non-penalty goals + forecast assists) / forecast minutes', minutes_share_pct='expected minutes / scheduled fixture minutes × 100', yellow_cards='settled season total; /5 only shown before GW20, not a suspension prediction', price_change_momentum='official observed market pressure, not probability', clean_sheet_probability='team model probability, not bookmaker odds'))

def git_env():
    env=os.environ.copy()
    token=env['FPL_DATA_READ_TOKEN']
    # Repository credential scoped to github.com, passed in environment only.
    header=base64.b64encode(('x-access-token:'+token).encode()).decode()
    index=int(env.get('GIT_CONFIG_COUNT','0'))
    env.update({'GIT_CONFIG_COUNT':str(index+1), 'GIT_CONFIG_KEY_'+str(index):'http.https://github.com/.extraheader',
                'GIT_CONFIG_VALUE_'+str(index):'AUTHORIZATION: basic '+header, 'GIT_TERMINAL_PROMPT':'0'})
    return env

def git(root, *args):
    try:
        return subprocess.check_output(['git','-C',str(root),*args], stderr=subprocess.PIPE,env=git_env(),timeout=180)
    except subprocess.CalledProcessError:
        raise ValueError('Read-only source Git operation failed; verify repository token access') from None

def sync(root):
    if not root.exists():
        root.parent.mkdir(parents=True,exist_ok=True)
        git(root.parent,'clone','--no-tags','--depth=1',REPO,str(root.resolve()))
    require(git(root,'remote','get-url','origin').decode().strip().removesuffix('.git')==REPO,'Unexpected source remote')
    require(not git(root,'status','--porcelain','--untracked-files=no').strip(),'Source checkout is dirty')
    return root

def export(root, output, manager_id):
    now=datetime.now(timezone.utc); root=sync(root)
    git(root,'fetch','--no-tags','--depth=1','origin','main')
    contract_commit=git(root,'rev-parse','FETCH_HEAD').decode().strip()
    contract=json.loads(git(root,'show',contract_commit+':consumer/consumer.json'))
    require(contract['repository']==REPO.split('github.com/')[1],'Wrong contract repository')
    source_ref=contract['snapshots']['ref']; product=contract['snapshots']['products']['players']
    git(root,'fetch','--no-tags','--depth=1','origin',source_ref)
    obs_commit=git(root,'rev-parse','FETCH_HEAD').decode().strip()
    obs_receipt=json.loads(git(root,'show',obs_commit+':'+product['receipt']))
    raw=git(root,'show',obs_commit+':'+product['file']); decoded=gzip.decompress(raw)
    require(hashlib.sha256(raw).hexdigest()==obs_receipt['gzip_sha256'] and hashlib.sha256(decoded).hexdigest()==obs_receipt['bundle_sha256'],'Observation checksum mismatch')
    require(0 <= (now-stamp(obs_receipt['generated_at'])).total_seconds() <= contract['snapshots']['maximum_age_hours']*3600,'Stale observations')
    snapshot=json.loads(decoded)
    metadata=snapshot['metadata']
    require(metadata['market_as_of']==obs_receipt['market_as_of'], 'Market timestamp mismatch')
    require(0 <= (now-stamp(obs_receipt['market_as_of'])).total_seconds() <= contract['snapshots']['maximum_age_hours']*3600,'Stale market observations')
    observations=snapshot[product['root']]
    require(len(observations)==obs_receipt['player_count'],'Observation count mismatch')
    target=(obs_receipt['season'],obs_receipt['next_gameweek'],stamp(obs_receipt['next_deadline_utc']))
    require(now<target[2],'Observation deadline passed')
    with tempfile.TemporaryDirectory() as temp:
        base=Path(temp); reader=base/'reader'; reader.mkdir()
        for name in ('verify_forecast.py','topic3_inputs.py'):
            (reader/name).write_bytes(git(root,'show',contract_commit+':consumer/'+name))
        sys.path.insert(0,str(reader))
        from verify_forecast import validate
        edition=base/'edition'; edition.mkdir()
        path='exports/topic3_current/'
        (edition/'current-predictions.json').write_bytes(gzip.decompress(git(root,'show',contract_commit+':'+path+'current-predictions.json.gz')))
        (edition/'receipt.json').write_bytes(git(root,'show',contract_commit+':'+path+'receipt.json'))
        receipt=validate(edition,now=now,season=target[0],gameweek=target[1],deadline=target[2])
        doc=json.loads((edition/'current-predictions.json').read_bytes())
        provenance=dict(url=REPO,sync_timestamp=now.isoformat(),branch=contract['live_forecast']['ref'],commit=receipt['engine_commit'],run_id=receipt['run_id'],forecast_sha256=receipt['forecast_sha256'],contract_commit=contract_commit,observation_commit=obs_commit,observations_as_of=obs_receipt['market_as_of'],observation_snapshot_sha256=obs_receipt['bundle_sha256'],source_files_read=['consumer/consumer.json','exports/topic3_current/current-predictions.json.gz','exports/topic3_current/receipt.json','consumer/verify_forecast.py',product['receipt'],product['file'],'current-predictions.json','receipt.json'])
        from topic3_inputs import resolve_inputs
        manager, media = resolve_inputs(doc,receipt,manager_id,output.parent/'topic3-media')
        audit = manager.pop('media_audit')
        payload=build_payload(doc,receipt,observations,provenance,now,manager,media)
        active = {p['player_code'] for p in payload['players']}
        audit['active_player_count'] = len(active)
        audit['active_cutouts_verified'] = len(active)
        audit['active_unresolved'] = []
        audit['outside_payload_unresolved'] = audit['unresolved']
        audit['outside_payload_unresolved_count'] = len(audit['unresolved'])
        audit['active_coverage_complete'] = True
        output.parent.mkdir(parents=True,exist_ok=True)
        (output.parent/'topic3-active-media-audit.json').write_text(json.dumps(audit,indent=2)+'\n',encoding='utf-8')
        print(json.dumps(audit))
    output.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(mode='w',dir=output.parent,delete=False,encoding='utf-8') as f:
        tmp=Path(f.name); json.dump(payload,f,indent=2,allow_nan=False); f.write('\n')
    tmp.replace(output)
    print(f'GW{payload["meta"]["gameweek"]}: {len(payload["model_candidates"])} candidates; {payload["status"]}')

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source',type=Path,default=Path(os.environ.get('FPL_DATA_PATH','.cache/my-fpl-data')))
    p.add_argument('--output',type=Path,default=Path('gw_payload.json'))
    p.add_argument('--manager-id',type=int,default=int(os.environ.get('FPL_MANAGER_ID') or 145784))
    a=p.parse_args(); export(a.source,a.output,a.manager_id)
