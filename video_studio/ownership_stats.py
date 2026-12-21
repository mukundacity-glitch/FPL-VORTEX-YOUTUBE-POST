"""Official FPL ownership and current transfer-window leaderboard."""
from decimal import Decimal, InvalidOperation


def build_ownership_stats(players, teams):
    """Rank overall ownership; keep outgoing transfers internally for exact net."""
    clubs = {t['id'] for t in teams}
    if not clubs or len(clubs) != len(teams):
        raise ValueError('Invalid official club roster')
    seen, rows = set(), []
    for p in players:
        pid, team, pos, price = (p[k] for k in ('id','team','element_type','now_cost'))
        if type(pid) is not int or pid <= 0 or pid in seen or team not in clubs or pos not in (1,2,3,4):
            raise ValueError('Invalid or duplicate official player identity')
        seen.add(pid)
        if type(price) is not int or price <= 0:
            raise ValueError('Invalid official player price')
        try:
            own = Decimal(str(p['selected_by_percent']))
        except (InvalidOperation, ValueError, TypeError) as exc:
            raise ValueError('Invalid official ownership') from exc
        if not own.is_finite() or not 0 <= own <= 100:
            raise ValueError('Invalid official ownership')
        incoming, outgoing = p['transfers_in_event'], p['transfers_out_event']
        if any(type(n) is not int or n < 0 for n in (incoming,outgoing)):
            raise ValueError('Invalid current transfer-window counts')
        rows.append((own, dict(player_id=pid,name=p['web_name'],team_id=team,position=pos,
                     price=price/10,status=p.get('status'),ownership_pct=float(own),
                     transfers_in=incoming,transfers_out=outgoing,net_transfers=incoming-outgoing)))
    rows.sort(key=lambda item:(-item[0],item[1]['player_id']))
    return {'rows':[dict(row,rank=rank) for rank,(_,row) in enumerate(rows,1)],
            'rank_by':'official overall ownership descending; official player ID tie break',
            'ownership_scope':'overall FPL ownership, not effective ownership',
            'transfer_scope':'official current event transfer counters, not season totals'}
