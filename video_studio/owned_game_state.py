"""Verify the owned completed-fixture game-state archive against today's FPL fixtures."""
from collections import defaultdict
from datetime import datetime, timezone, timedelta
import gzip
import hashlib
import json
from pathlib import Path
from video_studio.game_state_math import _timeline_from_verified_goals
from video_studio.report_observations import fixture_has_ended


def load_game_state(directory, bootstrap, fixtures, target_gameweek, *, now=None):
    root=Path(directory)
    now=now or datetime.now(timezone.utc)
    receipt=json.loads((root/'status.json').read_bytes())
    raw=(root/'latest.json.gz').read_bytes()
    if (len(raw)>32*1024*1024 or hashlib.sha256(raw).hexdigest()!=receipt['sha256']
            or receipt.get('complete') is not True or receipt['schema_version']!=1):
        raise ValueError('Owned game-state archive receipt mismatch')
    with gzip.open(root/'latest.json.gz','rb') as stream:
        payload=stream.read(64*1024*1024+1)
    if len(payload)>64*1024*1024:
        raise ValueError('Owned game-state archive too large')
    data=json.loads(payload)
    if data['schema_version']!=1:
        raise ValueError('Owned game-state archive schema mismatch')
    for k in ('generated_at','through_gameweek','next_gameweek','source_commit'):
        if receipt[k]!=data[k]:
            raise ValueError('Owned game-state archive provenance mismatch')
    for k in ('generated_at','source_snapshot_at'):
        t=datetime.fromisoformat(data[k].replace('Z','+00:00'))
        if not timedelta(0)<=now-t<=timedelta(hours=24):
            raise ValueError('Owned game-state archive stale or future-dated')
    if data['through_gameweek']!=target_gameweek-1 or data['next_gameweek']!=target_gameweek:
        raise ValueError('Owned game-state archive cutoff mismatch')
    teams={t['id']:t for t in bootstrap['teams']}
    if len(teams)!=len(bootstrap['teams']):
        raise ValueError('Duplicate live club identity')
    expected={f['id']:f for f in fixtures if type(f.get('event')) is int
              and f['event']<target_gameweek and fixture_has_ended(f)}
    timelines={r['fixture_id']:r for r in data['timelines']}
    if (len(timelines)!=len(data['timelines']) or set(timelines)!=set(expected)
            or receipt['expected_fixtures']!=len(expected) or receipt['verified_fixtures']!=len(expected)):
        raise ValueError('Owned game-state archive lacks exact current completed fixtures')
    totals=defaultdict(lambda:dict(matches=0,winning=0.,drawing=0.,losing=0.))
    for fid,r in timelines.items():
        f=expected[fid]
        if (r['home'],r['away'],r['kickoff'],r['score'])!=(f['team_h'],f['team_a'],
                f['kickoff_time'],[f['team_h_score'],f['team_a_score']]) or not r.get('provenance'):
            raise ValueError('Owned game-state fixture identity or score mismatch')
        mins=_timeline_from_verified_goals(r['goals'],tuple(r['score']))
        for club,swap in ((r['home'],False),(r['away'],True)):
            totals[club]['matches']+=1
            for k in ('winning','drawing','losing'):
                other={'winning':'losing','drawing':'drawing','losing':'winning'}[k] if swap else k
                totals[club][k]+=mins[other]
    if set(totals)!=set(teams):
        raise ValueError('Owned game-state missing clubs')
    stored={r['team_id']:r for r in data['game_state']}
    if set(stored)!=set(teams) or len(stored)!=len(data['game_state']):
        raise ValueError('Owned game-state table identity mismatch')
    rows=[]
    for club,tot in totals.items():
        m=tot['matches']; row=dict(team_id=club,name=teams[club]['name'],matches=m,
              **{k:100*tot[k]/(90*m) for k in ('winning','drawing','losing')})
        if stored[club]['matches']!=m or any(abs(row[k]-stored[club][k])>1e-8 for k in ('winning','drawing','losing')):
            raise ValueError('Owned game-state table differs from verified timelines')
        rows.append(row)
    rows.sort(key=lambda r:(-r['winning'],-r['drawing'],r['losing'],r['team_id']))
    return dict(rows=rows,all_rows=rows,observed_period={'gameweek':target_gameweek-1,
        'provisional':bool(data['period']['provisional'])},archive_sha256=receipt['sha256'],
        provider_counts=receipt['provider_counts'],verified_fixture_count=len(expected))
