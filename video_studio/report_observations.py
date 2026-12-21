"""Copy verified current FPL observations and compute the four official report tables locally.

This is the notebook's fixture-history aggregation, with explicit inputs instead of
Colab globals. Supplemental CC/penalties, score timelines and shot histories require
separate admitted evidence. This module never obtains forecasts from another repo.
"""
import datetime as dt
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import json
import numpy as np
from video_studio.team_stats import build_team_stats
from video_studio.xg_player_stats import build_xg_player_stats
from video_studio.defcon_player_stats import build_defcon_player_stats
from video_studio.ownership_stats import build_ownership_stats


def fixture_has_ended(fixture: dict) -> bool:
    if not (fixture.get("finished") or fixture.get("finished_provisional")):
        return False
    if fixture.get("team_h_score") is None or fixture.get("team_a_score") is None:
        return False
    kickoff = fixture.get("kickoff_time")
    if not kickoff:
        return False
    kickoff_time = dt.datetime.fromisoformat(kickoff.replace("Z", "+00:00"))
    return kickoff_time <= dt.datetime.now(dt.timezone.utc)

def season_start_year(boot):
    return int(boot["events"][0]["deadline_time"][:4])

def reporting_period(boot: dict, fixtures: list[dict]) -> dict:
    event_lookup = {int(event['id']):event for event in boot['events']}
    included = [f for f in fixtures if f.get('event') in event_lookup and fixture_has_ended(f)]
    latest = max((int(f['event']) for f in included), default=0)
    # An unfinished match never hides another completed fixture, including postponed older rounds.
    outstanding = [f for f in fixtures if f.get('event') in event_lookup and f['event'] <= latest and not fixture_has_ended(f)]
    provisional = bool(outstanding) or any(not event_lookup[f['event']].get('data_checked') or not f.get('finished') for f in included)
    year = season_start_year(boot)
    now = dt.datetime.now(dt.timezone.utc)
    future = sorted((dt.datetime.fromisoformat(e['deadline_time'].replace('Z','+00:00')),int(e['id'])) for e in boot['events'] if e.get('deadline_time') and dt.datetime.fromisoformat(e['deadline_time'].replace('Z','+00:00')) > now)
    return {'gameweek':latest,'target_gameweek':future[0][1] if future else None,
            'range':f'GW1–GW{latest}' if latest else 'No completed fixtures',
            'season':f'{year}–{str(year+1)[2:]}','fixtures':included,'fixture_count':len(included),
            'provisional':provisional,'status':'Provisional: finished fixtures only' if provisional else 'FPL data checked',
            'unfinished_fixture_count':len(outstanding),'unfinished_fixture_ids':[f['id'] for f in outstanding],
            'cutoff_utc':max((f['kickoff_time'] for f in included),default=None),'retrieved_utc':now.isoformat(),
            'unassigned_fixtures':sum(f.get('event') is None for f in fixtures)}

def period_metadata(period: dict) -> dict:
    return {key: value for key, value in period.items() if key != "fixtures"}

def _strict_metric(value, label):
    if isinstance(value, bool) or value is None:
        raise ValueError(f"Missing/invalid {label}")
    try:
        result = float(value)
    except (ValueError, TypeError) as exc:
        raise ValueError(f"Invalid {label}") from exc
    if not np.isfinite(result) or result < 0:
        raise ValueError(f"Invalid {label}")
    return result

def cumulative_player_bootstrap(boot: dict, period: dict, fields: tuple[str, ...], cache_dir: Path, *, all_fixtures, fetch) -> dict:
    """Fixture-grain statistics; partial GWs exclude ongoing and upcoming matches.
    Event explanations independently establish positive-minute appearance coverage.
    Full event totals are reconciled only when every fixture in that event is included.
    """
    if not period['fixtures']: raise ValueError('No finished fixtures available')
    event_ids = sorted({int(f['event']) for f in period['fixtures']})
    cache_dir.mkdir(parents=True, exist_ok=True)
    official_ids = {int(p['id']) for p in boot['elements']}
    checked = {int(e['id']) for e in boot['events'] if e.get('data_checked')}
    def fetch_event(w):
        games = [f for f in period['fixtures'] if f['event']==w]
        wanted = {int(f['id']) for f in games}
        assigned = {int(f['id']) for f in all_fixtures if f.get('event')==w}
        full = assigned == wanted
        cache = cache_dir/f'{season_start_year(boot)}_GW{w}.v3.json'
        payload = None
        if w in checked and full and cache.exists():
            try:
                envelope=json.loads(cache.read_text());
                if envelope['fixture_ids']==sorted(wanted): payload=envelope['payload']
            except (OSError,ValueError,KeyError,TypeError): pass
        if payload is None: payload=fetch(f'/event/{w}/live/')
        records=payload.get('elements')
        if not isinstance(records,list) or not records or len({r['id'] for r in records})!=len(records): raise ValueError(f'Invalid event data GW{w}')
        appearances=set()
        for r in records:
            pid=int(r['id'])
            for ex in r.get('explain',[]):
                fid=int(ex['fixture'])
                if fid not in wanted: continue
                if any(x.get('identifier')=='minutes' and float(x.get('value',0))>0 for x in ex.get('stats',[])):
                    if pid not in official_ids: raise ValueError(f'Historical player {pid} absent from official roster')
                    if (pid,fid) in appearances: raise ValueError('Duplicate appearance explanation')
                    appearances.add((pid,fid))
        # A football match has at least eleven starters per side. Guard against a half-loaded response.
        if any(sum(fid==f for _,fid in appearances)<22 for f in wanted): raise ValueError(f'Incomplete published appearances GW{w}')
        totals={}
        if full:
            for r in records:
                st=r.get('stats',{})
                if int(r['id']) in official_ids: totals[int(r['id']),w]={k:_strict_metric(st.get(k),k) for k in fields}
        if full and w in checked:
            try:
                temp=cache.with_suffix('.tmp');temp.write_text(json.dumps({'fixture_ids':sorted(wanted),'payload':payload}));temp.replace(cache)
            except OSError: pass
        return appearances,totals
    appearances=set(); event_totals={}
    with ThreadPoolExecutor(max_workers=4) as pool:
        for a,t in pool.map(fetch_event,event_ids): appearances.update(a);event_totals.update(t)
    limited=dict(boot)
    limited['elements'],limited['historical_player_metrics'],limited['player_comparison']=_attribute_fixture_history(boot,period,fields,appearances,event_totals,fetch=fetch)
    limited['historical_club_attribution']=True;limited['report_period']=period_metadata(period)
    return limited

def _attribute_fixture_history(boot, period, fields, appearances, event_totals, *, fetch):
    from collections import defaultdict, Counter
    fixtures={int(f['id']):f for f in period['fixtures']}; players={int(p['id']):p for p in boot['elements']}
    active=sorted({pid for pid,_ in appearances}); expected_by_player=defaultdict(set)
    for pid,fid in appearances: expected_by_player[pid].add(fid)
    def fetch_player(pid):
        return pid,fetch(f'/element-summary/{pid}/')['history']
    rows=[]; extra=[]; comparison=[]; goal_totals=Counter()
    season=season_start_year(boot)
    with ThreadPoolExecutor(max_workers=4) as pool:
        for pid,history in pool.map(fetch_player,active):
            p=players[pid]; seen=set(); played=set(); by_event=defaultdict(lambda:defaultdict(float)); by_club={}; combined=defaultdict(float)
            for h in history:
                fid=int(h['fixture'])
                if fid not in fixtures: continue
                f=fixtures[fid]; w=int(f['event'])
                if fid in seen or type(h.get('was_home')) is not bool or int(h['round'])!=w or int(h['element'])!=pid: raise ValueError(f'History identity mismatch: player {pid}, fixture {fid}')
                seen.add(fid)
                club,opp=(f['team_h'],f['team_a']) if h['was_home'] else (f['team_a'],f['team_h'])
                if int(h['opponent_team'])!=opp: raise ValueError(f'Historical opponent mismatch: player {pid}, fixture {fid}')
                values={k:_strict_metric(h.get(k),k) for k in fields}
                mins=values['minutes']
                for k,v in values.items(): by_event[w][k]+=v
                if mins==0:
                    if any(values[k]>0 for k in fields if k!='minutes'): raise ValueError(f'Positive actions without minutes: {pid}/{fid}')
                    continue
                played.add(fid)
                row=by_club.setdefault(club,defaultdict(float))
                for k,v in values.items():row[k]+=v;combined[k]+=v
                points=float(h['total_points'])
                if not np.isfinite(points):raise ValueError('Invalid observed points')
                own=_strict_metric(h.get('own_goals',0),'own_goals');goal_totals[fid,club]+=values.get('goals_scored',0);goal_totals[fid,opp]+=own
                for dest in (row,combined):
                    dest['_appearances']+=1;dest['_points']+=points
                    if 'defensive_contribution' in fields and p['element_type'] in (2,3,4) and season in (2025,2026):
                        dest['_defcon_hits']+=int(values['defensive_contribution'] >= (10 if p['element_type']==2 else 12))
            if played!=expected_by_player[pid]:raise ValueError(f'Finished-match appearance coverage mismatch: player {pid}')
            for (player,w),expected in event_totals.items():
                if player!=pid:continue
                count=sum(fixtures[fid]['event']==w for fid in seen)
                for k,v in expected.items():
                    tol=.005*(count+1)+1e-9 if k.startswith('expected_') else 1e-8
                    if abs(by_event[w][k]-v)>tol:raise ValueError(f'Historical {k} mismatch: player {pid}, GW{w}')
            def metrics(v,club):
                mins=v['minutes'];mp=int(v['_appearances']);dc='defensive_contribution' in fields and p['element_type'] in (2,3,4) and season in (2025,2026)
                hits=int(v['_defcon_hits']) if dc else None
                return {'player_id':pid,'name':p['web_name'],'historical_team_id':club,'current_team_id':p['team'],'position':p['element_type'],'price':p['now_cost']/10,'ownership_pct':float(p['selected_by_percent']),'minutes':mins,'matches_played':mp,'average_minutes':mins/mp if mp else None,'points':v['_points'],'points_per90':90*v['_points']/mins if mins else None,
                        **{k:float(v[k]) for k in fields if k!='minutes'},**{k+'_per90':90*v[k]/mins if mins else None for k in fields if k!='minutes'},
                        'defcon_appearances':mp if dc else None,'defcon_threshold_hits':hits,'defcon_points':2*hits if dc else None,'defcon_threshold_frequency':hits/mp if dc and mp else None}
            for club,v in sorted(by_club.items()):
                m=metrics(v,club);extra.append(m);rows.append({**p,**{k:v[k] for k in fields},'team':club,'report_player_metrics':m})
            comparison.append({**metrics(combined,None), 'appearance_fixture_ids':sorted(played)})
    if 'goals_scored' in fields:
        for fid,f in fixtures.items():
            if goal_totals[fid,f['team_h']]!=f['team_h_score'] or goal_totals[fid,f['team_a']]!=f['team_a_score']:raise ValueError(f'Finished fixture goals mismatch: {fid}')
    if not rows:raise ValueError('No verified player appearances')
    season_metrics={r['player_id']:r for r in comparison}
    # The screenshot uses season-wide player rates, including players who changed clubs.
    # Club sums and contributor selection remain fixture-club specific.
    for row in rows:
        row['report_player_metrics']=season_metrics[row['id']]
    return rows,extra,comparison

def observed_report_tables(bootstrap, fixtures, *, cache_dir, fetch, supplemental=None):
    """Compute one coherent historical edition; all four reports share the same totals."""
    period=reporting_period(bootstrap,fixtures)
    history=cumulative_player_bootstrap(bootstrap,period,
        ('minutes','expected_goals','expected_assists','expected_goal_involvements',
         'goals_scored','defensive_contribution','clean_sheets'),Path(cache_dir),
         all_fixtures=fixtures,fetch=fetch)
    players=bootstrap['elements'];teams=bootstrap['teams']; comparison=history['player_comparison']
    reports={'TEAM_STATS':build_team_stats(teams,period['fixtures'],history['historical_player_metrics'],fixtures,period['target_gameweek']),
             'xG':build_xg_player_stats(players,comparison,supplemental),
             'DEFCON':build_defcon_player_stats(players,comparison),
             'OWNERSHIP':build_ownership_stats(players,teams)}
    return {'period':period_metadata(period),'reports':reports,
            'season_player_observations':comparison,'historical_club_observations':history['historical_player_metrics']}


def main():
    import argparse
    from vortex.day1_preflight import fetch_json
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--cache',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    args=p.parse_args()
    bootstrap=fetch_json('/bootstrap-static/');fixtures=fetch_json('/fixtures/')
    result=observed_report_tables(bootstrap,fixtures,cache_dir=args.cache,fetch=fetch_json)
    args.output.parent.mkdir(parents=True,exist_ok=True)
    with args.output.open('x',encoding='utf-8') as stream:
        json.dump(result,stream,ensure_ascii=False,allow_nan=False,indent=2)

if __name__=='__main__':main()
