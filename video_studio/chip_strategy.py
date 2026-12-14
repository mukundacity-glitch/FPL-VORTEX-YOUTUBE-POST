"""Build the same chip strategy as the Colab notebook from a verified Studio snapshot."""
import argparse
import json
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
import numpy as np
from scipy.optimize import milp, Bounds, LinearConstraint
from scipy.sparse import coo_matrix
from video_studio.chip_math_core import plan_reference_chips, fixture_calendar
from video_studio.snapshot import verify_local
from video_studio.local_forecast_view import local_forecast_view

QUOTAS={1:2,2:5,3:5,4:3}; START_MINIMUM={1:1,2:3,3:2,4:1}; BUDGET=1000
CHIPS=('bboost','wildcard','freehit','3xc')

def solve(candidates,values,*,time_limit=35,first_week_weight=1.2,bench_weight=.08,roster_priority=None):
    points=np.asarray(values,dtype=float).T; weeks,n=points.shape; size=n*(1+2*weeks)
    weights=np.ones(weeks); weights[0]=first_week_weight; week_value=points*weights[:,None]; roster_value=bench_weight*week_value.sum(axis=0)
    if roster_priority is not None: roster_value=np.asarray(roster_priority,dtype=float); week_value=np.zeros_like(points)
    objective=np.concatenate((roster_value,week_value.ravel(),week_value.ravel()))
    ids=[]; rows=[]; data=[]; lower=[]; upper=[]
    def constraint(cols,lo,hi,coeff=None):
        cols=list(cols); ids.extend(cols); rows.extend([len(lower)]*len(cols)); data.extend([1]*len(cols) if coeff is None else coeff); lower.append(lo); upper.append(hi)
    positions={p:[i for i,r in enumerate(candidates) if r['element_type']==p] for p in QUOTAS}
    for p,q in QUOTAS.items(): constraint(positions[p],q,q)
    for club in sorted({p['team'] for p in candidates}): constraint((i for i,p in enumerate(candidates) if p['team']==club),0,3)
    constraint(range(n),0,BUDGET,[p['now_cost'] for p in candidates])
    for w in range(weeks):
        start=n*(w+1); captain=n*(weeks+w+1); constraint(range(start,start+n),11,11); constraint(range(captain,captain+n),1,1)
        for p,q in START_MINIMUM.items(): constraint((start+i for i in positions[p]),q,1 if p==1 else QUOTAS[p])
        for i in range(n): constraint((start+i,i),-np.inf,0,(1,-1)); constraint((captain+i,start+i),-np.inf,0,(1,-1))
    matrix=coo_matrix((np.asarray(data,dtype=float),(rows,ids)),shape=(len(lower),size)).tocsc()
    result=milp(-objective,integrality=np.ones(size),bounds=Bounds(0,1),constraints=LinearConstraint(matrix,lower,upper),options={'time_limit':time_limit,'mip_rel_gap':.003})
    if result.x is None or result.status not in (0,1): raise ValueError('No legal £100m squad found')
    selected=list(np.flatnonzero(result.x[:n]>.5)); starts=[]; captains=[]
    for w in range(weeks):
        xi=list(np.flatnonzero(result.x[n*(w+1):n*(w+2)]>.5)); cap=list(np.flatnonzero(result.x[n*(weeks+w+1):n*(weeks+w+2)]>.5)); counts=Counter(candidates[i]['element_type'] for i in xi)
        if len(xi)!=11 or len(cap)!=1 or cap[0] not in xi or not set(xi)<=set(selected) or counts[1]!=1 or any(counts[p]<q for p,q in START_MINIMUM.items()): raise ValueError('Illegal XI')
        starts.append(xi); captains.append(cap[0])
    squad=[candidates[i] for i in selected]
    if Counter(p['element_type'] for p in squad)!=QUOTAS or max(Counter(p['team'] for p in squad).values())>3 or sum(p['now_cost'] for p in squad)>BUDGET: raise ValueError('Illegal squad')
    return selected,starts,captains


def chip_windows(chips):
    result={c:[] for c in CHIPS}
    for row in chips:
        if not isinstance(row,dict) or row.get('name') not in result: continue
        a,b=row.get('start_event'),row.get('stop_event')
        if type(a) is int and type(b) is int and 1<=a<=b<=38: result[row['name']].append((a,b))
    for windows in result.values():
        windows.sort()
        if not windows or any(a[1]>=b[0] for a,b in zip(windows,windows[1:])): raise ValueError('Official chip windows unavailable')
    return result


def build_chip_plan(bootstrap, view, *, draws=1024, seed=417, beam_width=24):
    gw=view['start_gameweek']
    calendar=fixture_calendar(gw,[t['id'] for t in bootstrap['teams']],view['tables']['team_fixture'],view['tables']['pending_fixtures'])
    weeks=calendar['verified_weeks']
    if not weeks: raise ValueError('Chip plan unavailable: unresolved fixtures affect the next Gameweek; refresh after official assignments and canonical forecast publication')
    weekly={(r['player_id'],r['gameweek']):r for r in view['tables']['player_gameweek']}
    groups=defaultdict(list)
    for row in view['tables']['player_fixture']:
        groups[row['player_id'],row['gameweek']].append(row)
    clubs={t['id'] for t in bootstrap['teams']}
    players=[]; fixtures=[]; values=[]
    for p in bootstrap['elements']:
        team,pos,price=(p.get(k) for k in ('team','element_type','now_cost'))
        if team not in clubs or pos not in QUOTAS or type(price) is not int or price<=0: continue
        fs=[]; points=[]
        for w in weeks:
            row=weekly[p['id'],w]
            if row['coverage'] not in ('complete','blank'): raise ValueError('Unresolved chip horizon fixture')
            points.append(row['analytical_xpts'])
            for f in groups[p['id'],w]:
                fs.append(dict(gw=w,fixture_id=f['fixture_id'],estimated_xpts=f['fixture_expected_points'],appearance_probability=f['appearance_probability']))
        players.append(p); fixtures.append(fs); values.append(points)
    def ownership(p):
        v=float(p.get('selected_by_percent') or 0)
        if not np.isfinite(v) or not 0<=v<=100: raise ValueError('Invalid ownership')
        return v
    reference,_,_=solve(players,[[0.] for _ in players],time_limit=10,roster_priority=[ownership(p) for p in players])
    active=[i for i,p in enumerate(players) if p.get('status') in ('a','d') and any(f['appearance_probability']>0 for f in fixtures[i])]
    if len(active)<15: raise ValueError('Insufficient active players')
    plan=plan_reference_chips(players,fixtures,values,weeks,chip_windows(bootstrap.get('chips') or ()),solve,reference,active,budget=BUDGET,draws=draws,seed=seed,beam_width=beam_width)
    for rows in plan['rows'].values():
        rows.extend({'gw':w,'xpts':None,'pending':True} for w in calendar['requested_weeks'][:5] if w not in weeks)
    return dict(plan,fixture_calendar=calendar,planning_through=weeks[-1],gameweek=gw,season=view['season'],forecast_sha256=view['forecast_sha256'],reference_player_ids=[int(players[i]['id']) for i in reference])


def from_snapshot(directory, **options):
    root=Path(directory); manifest=verify_local(root)
    if not manifest['forecast']: raise ValueError('Chip planning requires a verified forecast')
    def read(name):return json.loads((root/name).read_bytes())
    bootstrap=read('bootstrap.json')
    view=local_forecast_view((root/'forecast.json').read_bytes(),read('receipt.json'),bootstrap,read('fixtures.json'),manifest['forecast']['gameweek'],now=datetime.now(timezone.utc))
    return build_chip_plan(bootstrap,view,**options)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--snapshot',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    plan=from_snapshot(args.snapshot)
    with args.output.open('x',encoding='utf-8') as f:
        json.dump(plan,f,ensure_ascii=False,allow_nan=False,indent=2)
    print('Verified-data chip planning artifact saved; no video or upload performed.')

if __name__=='__main__':main()
