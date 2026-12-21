"""Team Statistics: verified fixture-club observations, no independent forecasts."""
from collections import defaultdict
from math import isfinite


def build_team_stats(teams, finished, historical, schedule, target_gw):
    """Historical rows are one player/club aggregate, verified against finished fixtures."""
    clubs = {int(t['id']): t for t in teams}
    if len(clubs) != len(teams) or not clubs:
        raise ValueError('Invalid club roster')
    if target_gw is not None and (type(target_gw) is not int or not 1 <= target_gw <= 38):
        raise ValueError('Invalid target Gameweek')
    weeks = list(range(target_gw, min(target_gw+5, 39))) if target_gw is not None else []
    sums = {c: dict(mp=0, goals=0, cs=0, points=0., xg=0., hits=0) for c in clubs}
    seen = set()
    for f in finished:
        fid, h, a = f['id'], f['team_h'], f['team_a']
        hg, ag = f['team_h_score'], f['team_a_score']
        if fid in seen or h == a or not {h,a} <= clubs.keys() or not (f.get('finished') or f.get('finished_provisional')) or any(type(v) is not int or v < 0 for v in (hg,ag)):
            raise ValueError('Invalid completed fixture')
        seen.add(fid)
        for c,g,against in ((h,hg,ag),(a,ag,hg)):
            sums[c]['mp'] += 1; sums[c]['goals'] += g; sums[c]['cs'] += int(against == 0)
    seen_players = set(); coverage = defaultdict(float)
    for row in historical:
        c = row['historical_team_id']; key = (row['player_id'],c)
        if c not in clubs or key in seen_players: raise ValueError('Duplicate or invalid historical player-club')
        seen_players.add(key)
        pts, xg, mins = (float(row[k]) for k in ('points','expected_goals','minutes'))
        if not all(isfinite(v) for v in (pts,xg,mins)) or min(xg,mins)<0: raise ValueError('Invalid historical team metrics')
        hits = row['defcon_threshold_hits']
        if row['position'] == 1:
            if hits not in (None,0): raise ValueError('Invalid goalkeeper DEFCON hits')
            hits = 0
        elif type(hits) is not int or not 0 <= hits <= row['matches_played']:
            raise ValueError('Missing or invalid DEFCON hits')
        sums[c]['points'] += pts; sums[c]['xg'] += xg; sums[c]['hits'] += hits; coverage[c] += mins
    upcoming = defaultdict(list); pending = set(); fixture_ids = set()
    for f in schedule:
        fid,h,a,w = (f[k] for k in ('id','team_h','team_a','event'))
        if fid in fixture_ids or h == a or not {h,a} <= clubs.keys(): raise ValueError('Invalid official fixture identity')
        fixture_ids.add(fid)
        if f.get('finished') or f.get('finished_provisional'): continue
        if w is None or (w in weeks and not f.get('kickoff_time')):
            for g in weeks if w is None else [w]: pending.update(((h,g),(a,g)))
            continue
        if w not in weeks: continue
        for c,opp,venue,field in ((h,a,'H','team_h_difficulty'),(a,h,'A','team_a_difficulty')):
            fdr=f.get(field)
            if type(fdr) is not int or not 1<=fdr<=5: raise ValueError('Missing official fixture difficulty')
            upcoming[c,w].append(dict(fixture_id=fid,opponent=clubs[opp]['short_name'],venue=venue,fdr=fdr,kickoff=f['kickoff_time']))
    rows=[]
    for c,t in clubs.items():
        s=sums[c]; mp=s['mp']
        if mp and coverage[c]<=0: raise ValueError('Missing finished-match player data')
        if not mp and coverage[c]>0: raise ValueError('Player data without finished club fixture')
        fixtures=[]
        for w in weeks:
            fs=sorted(upcoming[c,w],key=lambda f:(f['kickoff'],f['fixture_id']))
            status='TBC' if (c,w) in pending else 'BGW' if not fs else 'DGW' if len(fs)==2 else 'MGW' if len(fs)>2 else 'SGW'
            fixtures.append(dict(gw=w,status=status,fixtures=fs))
        rows.append(dict(team_id=c,team=t['name'],short_name=t['short_name'],mp=mp,pts_per_game=s['points']/mp if mp else None,goals_per_game=s['goals']/mp if mp else None,xg_per_game=s['xg']/mp if mp else None,cs=s['cs'],cs_pct=100*s['cs']/mp if mp else None,dc_hits_per_game=s['hits']/mp if mp else None,fixtures=fixtures))
    rows.sort(key=lambda r:(r['pts_per_game'] is None,-(r['pts_per_game'] or 0),r['team_id']))
    return {'target_gameweek':target_gw,'fixture_gameweeks':weeks,'rows':rows,'points_scope':'sum of official player FPL points per completed club match','fixture_difficulty_source':'official FPL fixture difficulty'}
