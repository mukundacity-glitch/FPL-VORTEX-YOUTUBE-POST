"""Historical player xG leaderboard, independent of rendering and forecasts."""
from math import isfinite

MIN_AVERAGE_MINUTES = 75
MIN_APPEARANCES = 5


def build_xg_player_stats(players, history, supplemental=None, *, min_avg_minutes=MIN_AVERAGE_MINUTES, min_appearances=MIN_APPEARANCES):
    """Rank season-wide official xG/90 using completed player-fixture appearances.

    Supplemental CC and scored penalties require exactly the same appearance IDs.
    Missing supplemental data stays null. Never derive it from FPL creativity/xG.
    """
    if not 0 <= min_avg_minutes <= 90 or type(min_appearances) is not int or min_appearances < 1:
        raise ValueError('Invalid minutes eligibility')
    roster = {p['id']: p for p in players}
    if len(roster) != len(players):
        raise ValueError('Duplicate official player identity')
    supplemental = supplemental or {}
    result, seen = [], set()
    for row in history:
        pid = row['player_id']
        if pid in seen or pid not in roster:
            raise ValueError('Duplicate or unknown season player history')
        seen.add(pid)
        p = roster[pid]
        pos = p['element_type']
        if row.get('historical_team_id') is not None or row['current_team_id'] != p['team'] or row['position'] != pos:
            raise ValueError('Season player identity or aggregation mismatch')
        if pos not in (1, 2, 3, 4):
            raise ValueError('Invalid position')
        mins = float(row['minutes']); mp = row['matches_played']
        pts, goals, xg, xa = (float(row[k]) for k in ('points','goals_scored','expected_goals','expected_assists'))
        if type(mp) is not int or mp < 1 or not all(isfinite(v) for v in (mins,pts,goals,xg,xa)) or not 0 < mins <= 90*mp or min(goals,xg,xa)<0:
            raise ValueError('Invalid completed player totals')
        ids = row.get('appearance_fixture_ids')
        if not isinstance(ids,list) or any(type(f) is not int or f<=0 for f in ids) or len(set(ids))!=mp or len(ids)!=mp:
            raise ValueError('Incomplete player appearance identities')
        price = p['now_cost']
        if type(price) is not int or price<=0:
            raise ValueError('Invalid official player price')
        cc = pens = None
        ext = supplemental.get(pid)
        if ext is not None and set(ext['fixture_ids'])==set(ids) and len(ext['fixture_ids'])==mp:
            cc_total, pens_total = ext.get('chances_created'), ext.get('penalties_scored')
            if cc_total is not None:
                if type(cc_total) is not int or cc_total<0: raise ValueError('Invalid chances created')
                cc = 90*cc_total/mins
            if pens_total is not None:
                if type(pens_total) is not int or not 0<=pens_total<=goals: raise ValueError('Invalid penalties scored')
                pens = pens_total
        avg=mins/mp
        result.append(dict(player_id=pid, name=p['web_name'], team_id=p['team'], position=pos,
                           price=price/10, status=p.get('status'), matches_played=mp, minutes=mins,
                           average_minutes=avg, points_per90=90*pts/mins, goals_per90=90*goals/mins,
                           expected_goals_per90=90*xg/mins, expected_assists_per90=90*xa/mins,
                           chances_created_per90=cc, penalties_scored=pens,
                           eligible=pos in (2,3,4) and avg>=min_avg_minutes and mp>=min_appearances,
                           rank=None))
    eligible=sorted((r for r in result if r['eligible']),key=lambda r:(-r['expected_goals_per90'],-r['minutes'],r['player_id']))
    for rank,row in enumerate(eligible,1): row['rank']=rank
    others=sorted((r for r in result if not r['eligible']),key=lambda r:r['player_id'])
    return dict(rows=eligible, all_players=eligible+others, min_average_minutes=min_avg_minutes,
                min_appearances=min_appearances, rank_by='historical xG per 90, unrounded descending',
                minutes_scope='completed appearances only; historical average, not guaranteed future minutes',
                source='official FPL fixture history; optional fixture-verified chances created and penalties scored')
