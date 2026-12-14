"""Historical DEFCON player rankings from official completed fixture observations."""
from fractions import Fraction
from math import isfinite

DEFCON_MIN_APPEARANCES = 5


def build_defcon_player_stats(players, history, *, min_appearances=DEFCON_MIN_APPEARANCES):
    """Rank exact threshold hits/appearances, never actions/90 or rounded percentages."""
    if type(min_appearances) is not int or min_appearances < 1:
        raise ValueError('Invalid DEFCON appearance filter')
    roster = {p['id']: p for p in players}
    if len(roster) != len(players):
        raise ValueError('Duplicate official player identity')
    seen, result = set(), []
    for row in history:
        pid = row['player_id']
        if pid in seen or pid not in roster:
            raise ValueError('Duplicate or unknown season player history')
        seen.add(pid)
        p = roster[pid]; pos = p['element_type']
        if row.get('historical_team_id') is not None or row['current_team_id'] != p['team'] or row['position'] != pos or pos not in (1,2,3,4):
            raise ValueError('Invalid season player identity')
        if pos == 1:
            continue
        mp = row['matches_played']; hits = row['defcon_threshold_hits']
        mins, pts, dc, cs = (float(row[k]) for k in ('minutes','points','defensive_contribution','clean_sheets'))
        if type(mp) is not int or mp < 1 or not all(isfinite(v) for v in (mins,pts,dc,cs)) or not 0 < mins <= 90*mp or dc < 0 or not dc.is_integer() or not cs.is_integer() or not 0 <= cs <= mp:
            raise ValueError('Invalid completed DEFCON totals')
        if type(hits) is not int or not 0 <= hits <= mp or row['defcon_appearances'] != mp or hits*(10 if pos==2 else 12)>dc:
            raise ValueError('Invalid DEFCON threshold observations')
        ids = row.get('appearance_fixture_ids')
        if not isinstance(ids,list) or any(type(f) is not int or f<=0 for f in ids) or len(ids)!=mp or len(set(ids))!=mp:
            raise ValueError('Incomplete DEFCON fixture identities')
        price = p['now_cost']
        if type(price) is not int or price<=0:
            raise ValueError('Invalid official player price')
        result.append(dict(player_id=pid,name=p['web_name'],team_id=p['team'],position=pos,price=price/10,
                           status=p.get('status'),matches_played=mp,minutes=mins,average_minutes=mins/mp,
                           points_per90=90*pts/mins,defcon_threshold_hits=hits,defcon_threshold_frequency=hits/mp,
                           defcon_hit_rate_pct=100*hits/mp,defcon_points=2*hits,defensive_contribution_per90=90*dc/mins,
                           clean_sheets=int(cs),eligible=mp>=min_appearances,rank=None))
    eligible=sorted((r for r in result if r['eligible']),key=lambda r:(-Fraction(r['defcon_threshold_hits'],r['matches_played']),-r['matches_played'],-r['minutes'],r['player_id']))
    for rank,row in enumerate(eligible,1): row['rank']=rank
    return dict(rows=eligible,all_players=eligible+sorted((r for r in result if not r['eligible']),key=lambda r:r['player_id']),
                min_appearances=min_appearances,rank_by='exact DEFCON hit fraction descending; appearances, minutes, ID tie breaks',
                source='official FPL completed fixture history',clean_sheets_scope='official player clean-sheet credits',
                thresholds={'DEF':10,'MID':12,'FWD':12})
