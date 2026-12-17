"""Historical match reports from the exact master-model provider commit.

Preserves original notebook game-state and positional vulnerability formulae.
The archive is observed evidence, never an alternate forecast. Every included
fixture must match the official date, teams, score and canonical settled scope.
"""
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
import csv
from datetime import datetime, timezone
import hashlib
import io
from math import isfinite
import re
import subprocess
from urllib.parse import quote
from urllib.request import Request, urlopen

from video_studio.game_state_math import _timeline_from_verified_goals
from video_studio.report_observations import reporting_period
from video_studio.opponent_exploit_math import matchup_percentiles, POSITIONS, MIN_MINUTES

BASE='https://raw.githubusercontent.com/olbauday/FPL-Core-Insights/'
POSITION={'DEFENDER':2,'DEF':2,'MIDFIELDER':3,'MID':3,'FORWARD':4,'FWD':4,'GOALKEEPER':1,'GK':1,'GKP':1}
LIMIT=8*1024*1024


def integer(value):
    number=float(value)
    if not isfinite(number) or not number.is_integer() or number<0:raise ValueError('Invalid archive integer')
    return int(number)


def instant(value, *, archive=False):
    t=datetime.fromisoformat(value.replace('Z','+00:00'))
    if t.utcoffset() is None:
        if not archive:raise ValueError('Unzoned official fixture timestamp')
        # Provider stores UTC wall time without a suffix. Admit it only via
        # the exact official UTC kickoff + club codes + final score join.
        t=t.replace(tzinfo=timezone.utc)
    return t.astimezone(timezone.utc)


def truth(value):
    v=str(value).casefold()
    if v not in ('true','false','1','0'):raise ValueError('Invalid archive boolean')
    return v in ('true','1')


def outcome(value):
    return re.sub(r'[-_\s]','',value.casefold())


def read_csv(url):
    if not url.startswith(BASE):raise ValueError('Unapproved match archive source')
    with urlopen(Request(url,headers={'User-Agent':'FPL-VORTEX-Studio/1.0'}),timeout=30) as response:
        if not response.geturl().startswith(BASE):raise ValueError('Unapproved archive redirect')
        raw=response.read(LIMIT+1)
    if len(raw)>LIMIT:raise ValueError('Oversized match archive')
    rows=list(csv.DictReader(io.StringIO(raw.decode('utf-8-sig'))))
    if not rows:raise ValueError('Empty match archive')
    return rows,hashlib.sha256(raw).hexdigest()


def matched_fixtures(official, rows, teams):
    lookup={(instant(f['kickoff_time']),teams[f['team_h']]['code'],teams[f['team_a']]['code']):f for f in official}
    if len(lookup)!=len(official):raise ValueError('Duplicate official fixture')
    matched={}; used=set()
    for row in rows:
        if not truth(row['finished']):continue
        key=(instant(row['kickoff_time'],archive=True),integer(row['home_team']),integer(row['away_team']))
        if key not in lookup:continue
        f=lookup[key];mid=row['match_id']
        if mid in matched or key in used:raise ValueError('Duplicate archive fixture')
        if (integer(row['home_score']),integer(row['away_score']))!=(f['team_h_score'],f['team_a_score']):
            raise ValueError('Archive score differs from official fixture')
        matched[mid]=f;used.add(key)
    if used!=set(lookup):raise ValueError('Archive omits official settled fixtures')
    return matched


def build_archive_reports(document,bootstrap,fixtures,batches,*,source_sha256=None,observed_period=None):
    meta=document['metadata'];history=meta['settled_history_gameweeks'];gw=meta['start_gameweek']
    if observed_period is not None:
        if observed_period['target_gameweek']!=gw or observed_period['gameweek']!=gw-1:
            raise ValueError('Positional archive observation cutoff mismatch')
        history=sorted({f['event'] for f in observed_period['fixtures']})
    teams={t['id']:t for t in bootstrap['teams']}
    official_codes={p['id']:p['code'] for p in bootstrap['elements']}
    roster={}
    for row in batches['players']:
        pid=integer(row['player_id']);code=integer(row['player_code']);pos=POSITION.get(row['position'].strip().upper())
        if pid in roster or pos is None:raise ValueError('Invalid archive player identity')
        if pid in official_codes and official_codes[pid]!=code:raise ValueError('Archive stable player code mismatch')
        roster[pid]=(code,pos)
    counts=Counter();conceded=defaultdict(float);minutes=Counter();npxg=defaultdict(float)
    state=defaultdict(Counter);state_invalid=False;total_xg=linked_xg=0.;fixture_count=0
    shot_bins=defaultdict(Counter);shot_counts=Counter()
    for w in history:
        if observed_period is None:
            expected=[f for f in fixtures if f['event']==w and f.get('finished') is True]
            # A settled model round may not be silently reduced to a partial one.
            if not expected or len(expected)!=sum(f['event']==w for f in fixtures):raise ValueError('Canonical settled round conflicts with official fixtures')
        else:
            expected=[f for f in observed_period['fixtures'] if f['event']==w]
            if not expected:raise ValueError('Empty observed round')
        group=batches[w];matched=matched_fixtures(expected,group['matches'],teams);fixture_count+=len(matched)
        goals=defaultdict(list);covered_shots=set();covered_minutes=set();appearances=set();seen_shots=set()
        for mid,f in matched.items():
            counts[f['team_h'],'H']+=1;counts[f['team_a'],'A']+=1
        for row in group['appearances']:
            mid=row['match_id']
            if mid not in matched:continue
            played=float(row['minutes_played'] or 0)
            if not isfinite(played) or not 0<=played<=130:raise ValueError('Invalid archive appearance minutes')
            if not played:continue
            pid=integer(row['player_id'])
            if (mid,pid) in appearances:raise ValueError('Duplicate archive appearance')
            appearances.add((mid,pid));covered_minutes.add(mid)
            if pid in roster:minutes[roster[pid][0]]+=played
        for row in group['shots']:
            mid=row['match_id']
            if mid not in matched:continue
            key=(mid,row['shot_index'])
            if key in seen_shots or not row['situation'].strip():raise ValueError('Invalid shot identity')
            seen_shots.add(key);covered_shots.add(mid)
            side=truth(row['is_home']);result=outcome(row['outcome'])
            if result in ('goal','owngoal'):
                minute=float(row['minute'])
                if not isfinite(minute) or minute<0:raise ValueError('Invalid scoring minute')
                # Regulation only, as in the original notebook.
                goals[mid].append({'minute':min(90.,minute),'side':'h' if side!=(result=='owngoal') else 'a'})
            if result=='owngoal' or row['situation'].strip().casefold()=='penalty':continue
            value=float(row['xg'])
            if not isfinite(value) or not 0<=value<=1:raise ValueError('Invalid non-penalty shot xG')
            total_xg+=value
            if not row['player_id'].strip():continue
            pid=integer(row['player_id'])
            if pid not in roster or (mid,pid) not in appearances:continue
            code,pos=roster[pid];linked_xg+=value;npxg[code]+=value
            f=matched[mid];club,venue=(f['team_a'],'A') if side else (f['team_h'],'H')
            if pos in POSITIONS:conceded[club,venue,pos]+=value
            if row.get('start_x') not in (None,'') and row.get('start_y') not in (None,''):
                x,y=float(row['start_x']),float(row['start_y'])
                if isfinite(x) and isfinite(y) and 0<=x<=100 and 0<=y<=100:
                    shot_bins[code][min(9,int(x/10)),min(6,int(y*7/100))]+=1
                    shot_counts[code]+=1
        if covered_shots!=set(matched) or covered_minutes!=set(matched):raise ValueError('Incomplete verified shot or appearance coverage')
        for mid,f in matched.items():
            try:
                sums=_timeline_from_verified_goals(sorted(goals[mid],key=lambda g:g['minute']),(f['team_h_score'],f['team_a_score']))
            except ValueError:
                state_invalid=True;continue
            for club,swap in ((f['team_h'],False),(f['team_a'],True)):
                state[club]['matches']+=1
                for name in ('winning','drawing','losing'):
                    key={'winning':'losing','drawing':'drawing','losing':'winning'}[name] if swap else name
                    state[club][name]+=sums[key]
    if not fixture_count:raise ValueError('Empty canonical match history')
    provenance={'provider_commit':meta['provider_commit'],'settled_gameweeks':history,
                'verified_fixture_count':fixture_count,'source_sha256':source_sha256 or {}}
    if observed_period is not None:
        provenance['observed_period']={k:v for k,v in observed_period.items() if k!='fixtures'}
        provenance.pop('settled_gameweeks',None)
    reports={};blocked={}
    if state_invalid or set(state)!=set(teams):
        blocked['GAME_STATE']='At least one scoring timeline does not reproduce the official match score'
    else:
        rows=[]
        for club,row in state.items():
            m=row['matches']
            rows.append(dict(team_id=club,name=teams[club]['name'],matches=m,
                **{k:100*row[k]/(90*m) for k in ('winning','drawing','losing')}))
        rows.sort(key=lambda r:(-r['winning'],-r['drawing'],r['losing'],r['team_id']))
        reports['GAME_STATE']=dict(rows=rows[:16],all_rows=rows,**provenance,scope='regulation 90 minutes; official score reconciliation')
    if total_xg<=0 or linked_xg/total_xg<.8:
        blocked['OPPONENT_EXPLOIT']='Verified linked non-penalty xG below original 80% threshold'
    else:
        ratings=matchup_percentiles(counts,conceded,teams)
        candidates=[]
        for p in bootstrap['elements']:
            code,club,pos=p['code'],p['team'],p['element_type']
            if pos not in POSITIONS or minutes[code]<MIN_MINUTES or p.get('status')!='a' or p.get('chance_of_playing_next_round') not in (None,100):continue
            pairs=[(f['team_a'],'A') if club==f['team_h'] else (f['team_h'],'H') for f in fixtures
                   if f.get('event')==gw and not f.get('finished') and club in (f['team_h'],f['team_a'])]
            if not pairs or any((opp,v,pos) not in ratings for opp,v in pairs):continue
            rate=90*npxg[code]/minutes[code];rating=sum(ratings[opp,v,pos] for opp,v in pairs)/len(pairs)
            candidates.append(dict(player_id=p['id'],name=p['web_name'],team_id=club,position=POSITIONS[pos],npxg_per90=rate,
                vulnerability_pct=rating,opportunity_score=rate*(.5+rating/100)))
        candidates.sort(key=lambda r:(-r['opportunity_score'],-r['npxg_per90'],r['name'],r['player_id']))
        if len(candidates)<6:
            blocked['OPPONENT_EXPLOIT']='Too few eligible linked players for original matchup model'
        else:
            reports['OPPONENT_EXPLOIT']=dict(rows=candidates[:16],all_rows=candidates,
                linked_xg_coverage=linked_xg/total_xg,**provenance,
                scope='original position- and venue-adjusted npxG vulnerability')
    maps={pid:{'scope':'linked non-penalty shot locations, not player touch or movement heatmap',
               'count':shot_counts[code],'bins':[[x,y,n] for (x,y),n in sorted(shot_bins[code].items())]}
          for pid,code in official_codes.items() if shot_counts[code]>0}
    return reports,blocked,maps


def build_xg_supplement(bootstrap, period, batches, observation_rows):
    """Original Colab CC/PENS admission rules over the same pinned archive.

    Positive-minute appearances must match the official player/fixture set.
    Null provider fields stay null, including a missing recorded penalty count.
    """
    archive_codes={};codes=set()
    for p in batches['players']:
        if not p.get('player_id') or not p.get('player_code'):continue
        pid,code=integer(p['player_id']),integer(p['player_code'])
        if pid in archive_codes or code in codes:raise ValueError('Duplicate supplemental archive identity')
        archive_codes[pid]=code;codes.add(code)
    official_codes={int(p['code']):int(p['id']) for p in bootstrap['elements']}
    if len(official_codes)!=len(bootstrap['elements']):raise ValueError('Duplicate official player code')
    expected={r['player_id']:set(r['appearance_fixture_ids']) for r in observation_rows}
    teams={t['id']:t for t in bootstrap['teams']}
    groups=defaultdict(list)
    for f in period['fixtures']:groups[f['event']].append(f)
    data=defaultdict(list)
    for w,fs in sorted(groups.items()):
        group=batches[w]
        matched=matched_fixtures(fs,group['matches'],teams)
        processed={r['match_id'] for r in group['matches']
                   if str(r.get('player_stats_processed','')).casefold() in ('true','1')}
        used=set()
        for row in group['appearances']:
            mid=row['match_id']
            if mid not in matched or mid not in processed or float(row.get('minutes_played') or 0)<=0:continue
            fid=matched[mid]['id'];pid=official_codes.get(archive_codes.get(integer(row['player_id'])))
            if pid not in expected or fid not in expected[pid]:continue
            if (pid,fid) in used:raise ValueError('Duplicate supplemental player appearance')
            used.add((pid,fid))
            def metric(key):
                value=row.get(key)
                return None if value is None or not str(value).strip() else integer(value)
            data[pid].append((fid,metric('chances_created'),metric('penalties_scored')))
    result={}
    for pid,rows in data.items():
        ids=[r[0] for r in rows]
        if len(ids)!=len(set(ids)) or set(ids)!=expected[pid]:continue
        result[pid]={'fixture_ids':sorted(ids),
                     'chances_created':sum(r[1] for r in rows) if all(r[1] is not None for r in rows) else None,
                     'penalties_scored':sum(r[2] for r in rows) if all(r[2] is not None for r in rows) else None}
    return result


def load_archive_reports(document,bootstrap,fixtures,*,get=read_csv,observed_period=None,observation_rows=None,supplement_out=None):
    meta=document['metadata'];commit=meta['provider_commit'];season=meta['season']
    if not re.fullmatch(r'[0-9a-f]{40}',commit) or not re.fullmatch(r'20\d{2}-\d{2}',season):raise ValueError('Invalid pinned provider identity')
    year=int(season[:4]);prefix=f'{BASE}{commit}/data/{year}-{year+1}/'
    names={'matches':'matches.csv','shots':'shots.csv','appearances':'playermatchstats.csv'}
    paths={('players',None):'players.csv'}
    history=meta['settled_history_gameweeks'] if observed_period is None else sorted({f['event'] for f in observed_period['fixtures']})
    for w in history:
        if type(w) is not int or not 1<=w<meta['start_gameweek']:raise ValueError('Invalid settled round')
        for key,name in names.items():paths[(w,key)]=f'By Tournament/Premier League/GW{w}/{name}'
    def load(item):
        key,path=item;rows,digest=get(prefix+quote(path,safe='/'));return key,path,rows,digest
    batches={};hashes={}
    with ThreadPoolExecutor(max_workers=4) as pool:
        for key,path,rows,digest in pool.map(load,paths.items()):
            hashes[path]=digest
            if key[0]=='players':batches['players']=rows
            else:batches.setdefault(key[0],{})[key[1]]=rows
    result=build_archive_reports(document,bootstrap,fixtures,batches,source_sha256=hashes,observed_period=observed_period)
    if observation_rows is not None and supplement_out is not None:
        try:
            supplement_out.update(build_xg_supplement(bootstrap,observed_period,batches,observation_rows))
        except (ValueError,KeyError,TypeError):
            print('Optional Colab CC/PENS evidence unavailable; missing values remain unknown.')
    return result


def load_current_observed_reports(document,bootstrap,fixtures,*,get=read_csv,resolve=None,observation_rows=None,supplement_out=None):
    """Pin the newest observational archive independently of the forecast commit."""
    period=reporting_period(bootstrap,fixtures)
    if period['target_gameweek']!=document['metadata']['start_gameweek'] or period['gameweek']!=period['target_gameweek']-1:
        raise ValueError('Previous Gameweek observations unavailable')
    if resolve is None:
        resolve=lambda:subprocess.check_output(['git','ls-remote','--exit-code',
            'https://github.com/olbauday/FPL-Core-Insights.git','refs/heads/main'],
            text=True,timeout=30,stderr=subprocess.DEVNULL).split()[0]
    revision=resolve()
    if not re.fullmatch(r'[0-9a-f]{40}',revision):raise ValueError('Invalid observational source revision')
    observed_doc={**document,'metadata':{**document['metadata'],'provider_commit':revision}}
    return load_archive_reports(observed_doc,bootstrap,fixtures,get=get,observed_period=period,
        observation_rows=observation_rows,supplement_out=supplement_out)
