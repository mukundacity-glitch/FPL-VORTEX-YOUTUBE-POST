"""Permanent point-in-time evidence, paired live evaluation and promotion guard."""
from __future__ import annotations

import hashlib
import json
import gzip
from datetime import datetime
from pathlib import Path

from .backtest import correlation, metrics, paired_interval
from .probabilities import band
from .schedule import instant

HORIZONS = ((0, 2), (2, 7), (7, 28), (28, 56))
REVISION = 'paired-live-v1'


def fingerprint(config):
    """Only forecast settings determine comparability; graphics edits never reset evidence."""
    keys = ('model_version','source','strength','probability','calibration','availability','market')
    raw = json.dumps({k:config[k] for k in keys}, sort_keys=True, separators=(',',':'))
    return hashlib.sha256((REVISION + raw).encode()).hexdigest()


def horizon(days):
    for lo, hi in HORIZONS:
        if lo < days <= hi:
            return f'{lo}-{hi}d'
    return None


def paired_records(fixtures, boot, incumbent, challenger, now, config):
    """Both actual live forecasts at identical information time, never after deadline."""
    deadlines = {e['id']:instant(e['deadline_time']) for e in boot['events']}
    version = fingerprint(config)
    records = []
    for f in fixtures:
        fid = str(f['id'])
        if f.get('finished') or f.get('started') or not f.get('kickoff_time') or fid not in incumbent or fid not in challenger or f.get('event') not in deadlines:
            continue
        deadline = deadlines[f['event']]
        kickoff = instant(f['kickoff_time'])
        if now >= min(deadline,kickoff):
            continue
        pair = {'fixture_id':f['id'],'gameweek':f['event'],'home_team_id':f['team_h'],'away_team_id':f['team_a'],
                'as_of_utc':now.isoformat(),'deadline_utc':deadline.isoformat(),'kickoff_utc':kickoff.isoformat(),
                'official_home_fdr':f.get('team_h_difficulty'),'official_away_fdr':f.get('team_a_difficulty'),
                'horizon':horizon((deadline-now).total_seconds()/86400),'fingerprint':version}
        for name, ledger in (('base',incumbent),('new',challenger)):
            entry=ledger[fid]
            prediction=dict(entry['prediction'])
            for side in ('home','away'):
                attack=band(prediction[side+'_xg'],config['probability']['attack_thresholds'])
                defence=band(prediction[side+'_cs'],config['probability']['defence_thresholds'])
                prediction[side+'_fdr']=(attack+defence)/2
                # Original continuous Day 3 equation, diagnostic only.
                import math
                clip=lambda x:max(1.,min(5.,x))
                continuous_attack=clip(1+4*(3.2-prediction[side+'_xg'])/2.8)
                continuous_defence=clip(1+4*(math.exp(-.4)-prediction[side+'_cs'])/(math.exp(-.4)-math.exp(-3.2)))
                prediction[side+'_continuous_fdr']=(continuous_attack+continuous_defence)/2
            pair[name]=prediction
            pair[name+'_market_weight']=entry.get('market_weight',0)
        records.append(pair)
    return records


def advance(previous, records):
    """Compact scoring index: latest pre-deadline pair in each fixed horizon.
    Full immutable run evidence lives separately, never overwritten by this index.
    """
    index=dict(previous.get('paired_forecast_index',{}))
    for r in records:
        if not r['horizon']:
            continue
        key=f"{r['fingerprint']}:{r['fixture_id']}:{r['horizon']}"
        old=index.get(key)
        if not old or instant(r['as_of_utc']) > instant(old['as_of_utc']):
            index[key]=r
    return index


def evaluate(index, fixtures, boot, config):
    """Evaluate matched, actual pre-deadline pairs, never reconstructed forecasts."""
    events={e['id']:instant(e['deadline_time']) for e in boot['events']}
    games={f['id']:f for f in fixtures if f.get('finished') and f.get('kickoff_time') and f.get('event') in events}
    version=fingerprint(config)
    grouped={f'{lo}-{hi}d':[] for lo,hi in HORIZONS}
    excluded=0
    for p in index.values():
        f=games.get(p['fixture_id'])
        if not f or p['fingerprint']!=version:
            continue
        cutoff=events[f['event']]
        # Rescheduling changes the original horizon; don't silently reclassify it.
        if (p['gameweek']!=f['event'] or p['home_team_id']!=f['team_h'] or p['away_team_id']!=f['team_a']
            or instant(p['deadline_utc'])!=cutoff or instant(p['kickoff_utc'])!=instant(f['kickoff_time'])
            or instant(p['as_of_utc'])>=min(cutoff,instant(f['kickoff_time']))):
            excluded+=1
            continue
        if p.get('horizon') not in grouped:
            continue
        row={'fixture_id':f['id'],'gameweek':f['event'],'home_goals':f['team_h_score'],'away_goals':f['team_a_score']}
        row.update(official_home_fdr=p.get('official_home_fdr'),official_away_fdr=p.get('official_away_fdr'))
        for name in ('base','new'):
            row.update({name+'_'+k:v for k,v in p[name].items()})
        grouped[p['horizon']].append(row)
    results={}
    for name,rows in grouped.items():
        out={'fixtures':len(rows),'gameweeks':len({r['gameweek'] for r in rows}),'passed':False}
        if rows:
            base=metrics(rows,'base_',config)
            new=metrics(rows,'new_',config)
            interval=paired_interval(rows,config)
            gain=(base['cs_log_loss']-new['cs_log_loss'])/max(base['cs_log_loss'],1e-12)
            common=[]
            for r in rows:
                for side,other in (('home','away'),('away','home')):
                    actual=3 if r[side+'_goals']>r[other+'_goals'] else 1 if r[side+'_goals']==r[other+'_goals'] else 0
                    official=r['official_'+side+'_fdr']
                    if official is not None:
                        common.append((actual,official,r['base_'+side+'_fdr'],r['base_'+side+'_continuous_fdr'],r['new_'+side+'_fdr']))
            if common:
                actual=[r[0] for r in common]
                out['fdr_rank_benchmark']={'team_observations':len(common),'target':'actual league points; lower FDR should correlate negatively', **{label:correlation([r[i] for r in common],actual) for i,label in enumerate(('official','baseline_band','baseline_continuous','challenger_band'),1)}}
            gate=config['backtest']
            out.update(baseline=base,challenger=new,relative_gain=gain,interval=interval,
                       passed=(len(rows)>=gate['selection_min_fixtures'] and out['gameweeks']>=10
                                and gain>=gate['selection_min_relative_gain'] and interval['lower']>0
                                and new['goals_rmse']<=base['goals_rmse']+gate['goal_rmse_tolerance']
                                and new['cs_brier']<=base['cs_brier']))
        results[name]=out
    # Require independently adequate near-deadline and weekly evidence before a
    # challenger may affect the live tables. Longer horizons remain diagnostics.
    passed=results['0-2d']['passed'] and results['2-7d']['passed']
    return {'status':'actual paired pre-deadline forecasts only','fingerprint':version,
            'horizons':results,'excluded_rescheduled_or_invalid':excluded,'promotion_passed':passed,
            'player_fpl_validation':'not yet available; team league points are not FPL points'}


def archive_file(root, season, now, evidence):
    """A deterministic compressed, content-addressed immutable run snapshot."""
    raw=json.dumps(evidence,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
    digest=hashlib.sha256(raw).hexdigest()
    folder=root/'evidence-archive'
    folder.mkdir(parents=True,exist_ok=True)
    path=folder/f'{season}-{now:%Y%m%dT%H%M%S}-{digest[:20]}.json.gz'
    path.write_bytes(gzip.compress(raw,mtime=0))
    return path, digest
