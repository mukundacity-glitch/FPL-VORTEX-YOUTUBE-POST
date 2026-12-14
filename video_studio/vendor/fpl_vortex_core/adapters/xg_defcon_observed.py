"""09G: observed xG and DEFCON report math (not a forecast model).

Numerical reference: FPL-SHORTS-1, shorts/weekly_reports/analytics.py,
git blob cc0eb2a85e988caa5d064fcf0dfdb2137494caaa, functions
mix_fpl_position and defcon_team_data. No live IO, notebooks or publishing.
Source-identical on complete numerical inputs; incomplete fields fail closed
instead of treating missing data as zero. Tied xG leaders are all reported.
Input is one official bootstrap edition, not a cross-season or as-of join.
"""
from decimal import Decimal, InvalidOperation

POSITIONS = {1: 'GKP', 2: 'DEF', 3: 'MID', 4: 'FWD'}


def _num(row, field, integer=False):
    try:
        n = Decimal(str(row[field]))
    except (InvalidOperation, KeyError, TypeError, ValueError) as exc:
        raise ValueError(f'missing or invalid {field}') from exc
    if not n.is_finite() or n < 0 or (integer and n != n.to_integral_value()):
        raise ValueError(f'invalid {field}')
    return int(n) if integer else n


def observed_report(bootstrap):
    """Aggregate official cumulative player observations by current club.

    Transfer attribution follows source bootstrap clubs, not historical match
    clubs. Actions/90 denominator is pooled outfield player minutes. Neither
    this rate nor a season action total determines fixture-awarded FPL points.
    xA totals are a separately labelled additive statistic, not predictions.
    """
    clubs = {}
    for club in bootstrap['teams']:
        key = _num(club, 'id', True)
        if not key or key in clubs:
            raise ValueError('duplicate or zero team ID')
        clubs[key] = []
    seen = set()
    for el in bootstrap['elements']:
        pid, tid, pos = (_num(el, k, True) for k in ('id', 'team', 'element_type'))
        if not pid or pid in seen or tid not in clubs or pos not in POSITIONS:
            raise ValueError('duplicate or invalid player, club or position')
        seen.add(pid)
        clubs[tid].append((el, pid, pos))
    if not clubs or any(not v for v in clubs.values()):
        raise ValueError('incomplete club roster')
    explicit = any(p != 1 and el.get('defensive_contribution') is not None
                   for members in clubs.values() for el, _, p in members)
    result = []
    for tid, members in sorted(clubs.items()):
        goals = mins = 0
        xg = dict.fromkeys(POSITIONS.values(), Decimal(0))
        xa = Decimal(0)
        actions = dict.fromkeys(('DEF', 'MID', 'FWD'), 0)
        attack, defence = [], []
        for el, pid, pos in members:
            g = _num(el, 'expected_goals')
            xg[POSITIONS[pos]] += g
            xa += _num(el, 'expected_assists')
            goals += _num(el, 'goals_scored', True)
            attack.append((g, pid))
            if pos == 1:
                continue
            if explicit:
                a = _num(el, 'defensive_contribution', True)
            else:
                a = _num(el, 'clearances_blocks_interceptions', True) + _num(el, 'tackles', True)
                if pos in (3, 4):
                    a += _num(el, 'recoveries', True)
            mins += _num(el, 'minutes', True)
            actions[POSITIONS[pos]] += a
            defence.append((a, pid))
        if not defence:
            raise ValueError('missing outfield roster')
        total = sum(xg.values())
        top = max(g for g, _ in attack)
        result.append(dict(team_id=tid, xg_by_position={p:float(v) for p,v in xg.items()},
            xg_total=float(total), xa_total=float(xa), goals=goals,
            top_xg_ids=sorted(pid for g,pid in attack if g == top),
            top_share=float(100*top/total) if total else 0.,
            actions_by_position=actions, actions=sum(actions.values()), outfield_minutes=mins,
            actions_per90=(sum(actions.values())*90/mins) if mins else None,
            top_actions_ids=[pid for _,pid in sorted(defence,key=lambda i:(-i[0],i[1]))[:3]]))
    return {'kind':'observed_bootstrap_report_v1', 'defcon_source':
            'defensive_contribution' if explicit else 'CBIT + recoveries for MID/FWD', 'teams':result}
