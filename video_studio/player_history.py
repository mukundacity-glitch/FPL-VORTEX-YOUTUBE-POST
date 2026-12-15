"""Official last-six-gameweek FPL points, independent of the projection horizon."""
from video_studio.report_observations import fixture_has_ended


def historical_points(bootstrap,fixtures,target_gameweek,fetch):
    ids={p['id'] for p in bootstrap['elements']}
    if len(ids)!=len(bootstrap['elements']):raise ValueError('Duplicate player identity')
    history={pid:[] for pid in ids}
    for gw in range(max(1,target_gameweek-6),target_gameweek):
        assigned={f['id'] for f in fixtures if f.get('event')==gw}
        completed={f['id'] for f in fixtures if f.get('event')==gw and fixture_has_ended(f)}
        records=fetch(f'event/{gw}/live/')['elements']
        by_id={p['id']:p for p in records}
        if len(by_id)!=len(records):raise ValueError('Duplicate historical event identity')
        for pid in ids:
            row=by_id.get(pid)
            value=None
            if row is not None and assigned==completed and assigned:
                points=row['stats'].get('total_points')
                if type(points) is not int:raise ValueError('Invalid historical FPL points')
                explain=row.get('explain',[])
                seen=set();total=0
                for ex in explain:
                    fid=ex['fixture']
                    if fid not in completed or fid in seen:raise ValueError('Historical points fixture mismatch')
                    seen.add(fid)
                    for stat in ex['stats']:
                        if type(stat.get('points')) is not int:raise ValueError('Invalid historical point explanation')
                        total+=stat['points']
                if total!=points:raise ValueError('Historical FPL points differ from fixture explanation')
                value=points
            history[pid].append({'gw':gw,'points':value})
    return history
