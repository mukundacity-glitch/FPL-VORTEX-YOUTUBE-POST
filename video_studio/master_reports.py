"""Read the existing master observations and decisions without new forecasts."""
from datetime import datetime, timedelta, timezone
import gzip
import hashlib
import json
from math import isfinite
from pathlib import Path
import subprocess

ORIGIN = 'https://github.com/mukundacity-glitch/MY-FPL-DATA'
LIMIT = 32*1024*1024


def timestamp(value):
    result = datetime.fromisoformat(value.replace('Z','+00:00'))
    if result.utcoffset() is None:
        raise ValueError('Unzoned observation timestamp')
    return result


def load_observations(root):
    root = Path(root).resolve()
    paths = ['exports/player_statistics/latest.json.gz',
             'exports/player_statistics/receipt.json',
             'exports/team_statistics/latest.json']
    def git(*args):
        return subprocess.check_output(['git','-C',str(root),*args],
                                       text=True,stderr=subprocess.DEVNULL).strip()
    if Path(git('rev-parse','--show-toplevel')).resolve()!=root or git('remote','get-url','origin').removesuffix('.git')!=ORIGIN:
        raise ValueError('Untrusted observation checkout')
    git('ls-files','--error-unmatch','--',*paths)
    if git('status','--porcelain','--',*paths):
        raise ValueError('Observation files changed')
    commit=git('rev-parse','HEAD')
    compressed=(root/paths[0]).read_bytes()
    receipt=json.loads((root/paths[1]).read_bytes())
    if len(compressed)>LIMIT or hashlib.sha256(compressed).hexdigest()!=receipt['gzip_sha256']:
        raise ValueError('Observation gzip checksum mismatch')
    with gzip.open(root/paths[0],'rb') as stream:
        raw=stream.read(LIMIT+1)
    if len(raw)>LIMIT or hashlib.sha256(raw).hexdigest()!=receipt['bundle_sha256']:
        raise ValueError('Observation JSON checksum mismatch')
    players=json.loads(raw)
    clubs=json.loads((root/paths[2]).read_bytes())
    for key in ('season','generated_at','settled_gameweeks','schema_version'):
        if receipt[key]!=players['metadata'][key]:
            raise ValueError('Observation receipt mismatch')
    return players,clubs,commit


def eligible_number(value):
    return type(value) in (int,float) and isfinite(value)


def complete_metric(item):
    value=item['value']
    return value if item['covered']==item['matches'] and item['matches']>0 and eligible_number(value) else None


def report_rows(rows, field, count=16):
    eligible=[r for r in rows if eligible_number(r.get(field))]
    return sorted(eligible,key=lambda r:(-r[field],r.get('player_id',r.get('team_id',0))))[:count]


def chip_squad_view(data, roster):
    """Read canonical XI and bench, not a new optimizer or a timing recommendation."""
    if not isinstance(data,dict) or not data.get('squad'):
        return None
    squad=data['squad'];xi=data['starting_xi'];bench=data['bench']
    ids=[p['id'] for p in squad]
    ordered=[p['id'] for p in xi+bench]
    if len(ids)!=15 or len(set(ids))!=15 or len(xi)!=11 or len(bench)!=4 or set(ids)!=set(ordered):
        raise ValueError('Canonical chip squad identity or cardinality mismatch')
    captain=data['captain']['id'];vice=data['vice_captain']['id']
    if captain==vice or not {captain,vice}<=set(ordered[:11]):
        raise ValueError('Canonical chip captain identity mismatch')
    rows=[]
    for i,p in enumerate(xi+bench):
        r=roster[p['id']]
        if (p['photo_code'],p['team_id'],p['position'])!=(r['player_code'],r['team_id'],r['position']):
            raise ValueError('Canonical chip player identity mismatch')
        rows.append({'player_id':p['id'],'name':r['player_name'],'team_id':r['team_id'],
                     'position':r['position'],'slot':i+1,'price':p['price'],
                     'xpts':p.get('first_projection',p.get('projected_points')),
                     'captain':p['id']==captain,'vice_captain':p['id']==vice})
    return {'squad':rows,'formation':data['formation'],'cost':data['total_cost'],
            'bank':data['bank'],'captain_adjusted_xpts':data['captain_adjusted_xpts'],
            'analysis_gws':data['analysis_gws']}


def build_reports(document, players=None, clubs=None, *, observation_commit=None, now=None):
    """Keep observed, market and forecast periods separate and explicit."""
    metadata=document['metadata']
    now=now or datetime.now(timezone.utc)
    history=list(metadata['settled_history_gameweeks'])
    roster={r['player_id']:r for r in document['roster']}
    if len(roster)!=len(document['roster']):
        raise ValueError('Duplicate canonical player')
    market=[]
    for r in roster.values():
        own=r['ownership_percent']
        if not eligible_number(own) or not 0<=own<=100:
            raise ValueError('Invalid canonical ownership')
        market.append(dict(player_id=r['player_id'],name=r['player_name'],team_id=r['team_id'],
                           position=r['position'],price=r['price'],ownership_pct=own))
    reports={'OWNERSHIP':dict(rows=report_rows(market,'ownership_pct'),all_rows=market,
                   scope='overall FPL ownership, not effective ownership',
                   calculated_at=metadata['calculated_at'],gameweek=metadata['start_gameweek'],
                   transfer_counters_available=False)}
    decisions=document['decisions']
    wildcard=decisions['generic_wildcard_draft'];free_hit=decisions['generic_free_hit_draft']
    reports['CHIP_STRATEGY']={'scope':'generic canonical model squads, not personal chip timing',
        'wildcard':wildcard,'free_hit':free_hit,
        'wildcard_view':chip_squad_view(wildcard.get('result'),roster),
        'free_hit_view':chip_squad_view(free_hit,roster),
        'gameweek':metadata['start_gameweek']}
    blocked={'GAME_STATE':'Verified score-state event timelines not supplied',
             'OPPONENT_EXPLOIT':'Verified positional concession evidence not supplied'}
    observations={}
    reason='Current master observation export unavailable'
    if players is not None and clubs is not None:
        pm,cm=players['metadata'],clubs['metadata']
        generated=timestamp(pm['generated_at'])
        if (pm['schema_version']!=1 or cm['schema_version']!='content-team-statistics-v1'
            or pm['season']!=metadata['season'] or cm['season']!=metadata['season']
            or pm['next_gameweek']!=metadata['start_gameweek']
            or cm['generated_at']!=pm['generated_at']
            or generated>now or now-generated>timedelta(hours=30)):
            reason='Observation edition stale or mismatched'
        elif pm['settled_gameweeks']!=history or cm['settled_gameweeks']!=history:
            reason='Observation cutoff differs from canonical settled history'
        else:
            observed_rows=players['players']
            if len({p['player_id'] for p in observed_rows})!=len(observed_rows):
                raise ValueError('Duplicate observed player')
            if set(roster)!={p['player_id'] for p in observed_rows}:
                raise ValueError('Observation roster differs from forecast')
            xg=[];dc=[];current_market=[]
            for p in observed_rows:
                pid=p['player_id'];r=roster[pid]
                if (p['player_code'],p['team_id'],p['position'])!=(r['player_code'],r['team_id'],r['position']):
                    raise ValueError('Observed identity mismatch')
                totals=p['totals']; rates=p['per90']; apps=totals['appearances']
                row=dict(player_id=pid,name=r['player_name'],team_id=r['team_id'],position=r['position'],
                         matches_played=apps,average_minutes=p['minutes_per_appearance'],
                         expected_goals_per90=rates.get('expected_goals'),
                         defensive_contribution_per90=rates.get('defensive_contribution'),
                         saves_per90=rates.get('saves'),defcon_hit_pct=p['defcon_hit_pct'])
                observations[pid]=row
                market_fields=('ownership_pct','price_gbp_m','transfers_in_event','transfers_out_event','net_transfers_event')
                if all(eligible_number(p.get(key)) for key in market_fields):
                    if not 0<=p['ownership_pct']<=100 or p['price_gbp_m']<=0 or p['transfers_in_event']<0 or p['transfers_out_event']<0 or p['net_transfers_event']!=p['transfers_in_event']-p['transfers_out_event']:
                        raise ValueError('Invalid canonical market counters')
                    current_market.append(dict(player_id=pid,name=r['player_name'],team_id=r['team_id'],
                        position=r['position'],price=p['price_gbp_m'],ownership_pct=p['ownership_pct'],
                        transfers_in=p['transfers_in_event'],transfers_out=p['transfers_out_event'],
                        net_transfers=p['net_transfers_event'],price_change=p.get('event_price_delta_gbp_m')))
                if apps>=5 and r['position']!='GK':
                    if eligible_number(row['average_minutes']) and row['average_minutes']>=75:
                        xg.append(row)
                    dc.append(row)
            teams=[]
            for t in clubs['teams']:
                values=t['views']['all']['per_match']
                teams.append(dict(team_id=t['team_id'],name=t['name'],
                    fpl_points_per_match=complete_metric(values['fpl_points']),
                    goals_per_match=complete_metric(values['goals']),
                    xg_per_match=complete_metric(values['observed_xg']),
                    clean_sheet_pct=complete_metric(values['clean_sheets']),
                    defcon_hits_per_match=complete_metric(values['defcon_hits'])))
            if len({t['team_id'] for t in teams})!=len(teams):
                raise ValueError('Duplicate observed club')
            provenance=dict(settled_gameweeks=history,generated_at=pm['generated_at'],
                            observation_commit=observation_commit)
            reports['TEAM_STATS']=dict(rows=report_rows(teams,'fpl_points_per_match'),all_rows=teams,**provenance)
            reports['xG']=dict(rows=report_rows(xg,'expected_goals_per90'),all_rows=xg,**provenance)
            reports['DEFCON']=dict(rows=report_rows(dc,'defcon_hit_pct'),all_rows=dc,**provenance)
            # Use a separately timestamped complete master observation market
            # snapshot, never combine counts with a different ownership edition.
            if len(current_market)==len(roster) and pm.get('market_as_of'):
                market_at=timestamp(pm['market_as_of'])
                if market_at<=generated and now-market_at<=timedelta(hours=30):
                    reports['OWNERSHIP']=dict(rows=report_rows(current_market,'ownership_pct'),all_rows=current_market,
                        transfer_in_rows=report_rows(current_market,'transfers_in',8),
                        transfer_out_rows=report_rows(current_market,'transfers_out',8),
                        scope='overall FPL ownership and event transfer counts, not effective ownership',
                        calculated_at=pm['market_as_of'],gameweek=metadata['start_gameweek'],
                        transfer_counters_available=True,observation_commit=observation_commit)
    for key in ('TEAM_STATS','xG','DEFCON'):
        if key not in reports:
            blocked[key]=reason
    return reports,blocked,observations
