"""Slide 7: next-six-GW player leaderboard from one verified local forecast."""
from collections import defaultdict
from decimal import Decimal, ROUND_HALF_DOWN
from math import fsum, isclose, isfinite

from video_studio.chip_math_core import fixture_calendar

DISPLAY_ROWS = 12
FDR_COLORS = {'green': '#47df81', 'cyan': '#61d9f1', 'grey': '#d8dee9', 'red': '#da265c'}


def fdr_style(value):
    """Exact approved fpl_fdr/render.py + style.css display contract."""
    if type(value) not in (float, int) or not isfinite(value) or not 1 <= value <= 5:
        raise ValueError('Invalid canonical FDR')
    v = Decimal(str(value)).quantize(Decimal('.1'), rounding=ROUND_HALF_DOWN)
    band = 'green' if v <= Decimal('2.6') else 'cyan' if v <= Decimal('3.5') else 'grey' if v <= Decimal('4.0') else 'red'
    return {'fdr': value, 'fdr_text': str(v), 'band': band, 'fill': FDR_COLORS[band],
            'foreground': '#ffffff' if band == 'red' else '#000000'}


def build_next6_xpts(bootstrap, view):
    """The caller supplies a validated local forecast; no network or new predictor."""
    gw = view['start_gameweek']
    tables = view['tables']
    clubs = {t['id']: t for t in bootstrap['teams']}
    calendar = fixture_calendar(gw, clubs, tables['team_fixture'], tables['pending_fixtures'])
    requested = calendar['requested_weeks'][:6]
    weeks = calendar['verified_weeks'][:6]
    if not weeks:
        raise ValueError('No verified next-Gameweek forecast; unresolved fixture schedule')
    weekly = {(r['player_id'], r['gameweek']): r for r in tables['player_gameweek']}
    if len(weekly) != len(tables['player_gameweek']):
        raise ValueError('Duplicate player Gameweek')
    fixture_rows = {r['fixture_id']: r for r in tables['team_fixture']}
    groups = defaultdict(list)
    seen = set()
    for f in tables['player_fixture']:
        key = (f['player_id'], f['fixture_id'])
        if key in seen:
            raise ValueError('Duplicate player fixture')
        seen.add(key)
        groups[f['player_id'], f['gameweek']].append(f)
    rows = []; unranked_rows = []
    for p in bootstrap['elements']:
        pid, pos, club, price = (p[k] for k in ('id', 'element_type', 'team', 'now_cost'))
        if pos not in (1, 2, 3, 4) or club not in clubs or type(price) is not int or price <= 0:
            raise ValueError('Invalid player identity or price')
        slots = []
        for w in weeks:
            week = weekly[pid, w]
            status = week['coverage']
            if status not in ('complete', 'blank') or week['team_id'] != club:
                raise ValueError('Unresolved or mismatched player Gameweek')
            points, minutes = week['analytical_xpts'], week['expected_minutes']
            if any(type(v) not in (int, float) or not isfinite(v) for v in (points, minutes)) or minutes < 0:
                raise ValueError('Missing or invalid weekly forecast')
            tiles = []
            for f in sorted(groups[pid, w], key=lambda r: r['fixture_id']):
                team = fixture_rows[f['fixture_id']]
                if team['gameweek'] != w or club not in (team['home_team_id'], team['away_team_id']):
                    raise ValueError('Mismatched team fixture')
                home = club == team['home_team_id']
                side = 'home' if home else 'away'
                opponent = clubs[team['away_team_id'] if home else team['home_team_id']]['short_name']
                scope = 'defence' if pos in (1, 2) else 'attack'
                xp, xm = f['fixture_expected_points'], f['expected_minutes']
                if any(type(v) not in (int, float) or not isfinite(v) for v in (xp, xm)) or not 0 <= xm <= 90:
                    raise ValueError('Invalid fixture forecast')
                tiles.append(dict(fixture_id=f['fixture_id'], opponent=opponent, venue='H' if home else 'A',
                                  **fdr_style(team[f'{scope}_fdr_{side}']), xpts=xp, xmins=xm))
            if (status == 'blank') != (not tiles) or week['fixture_count'] != len(tiles):
                raise ValueError('Invalid blank or fixture count')
            if not isclose(points, fsum(t['xpts'] for t in tiles), rel_tol=0, abs_tol=1e-8) or not isclose(minutes, fsum(t['xmins'] for t in tiles), rel_tol=0, abs_tol=1e-8):
                raise ValueError('Weekly forecast differs from fixture totals')
            slots.append(dict(gw=w, status=status, xpts=points, xmins=minutes, fixtures=tiles))
        total = fsum(s['xpts'] for s in slots)
        mins = fsum(s['xmins'] for s in slots)
        row=dict(player_id=pid, name=p['web_name'], team_id=club, position=pos,
                 price=price/10, status=p.get('status'), player_code=p['code'],
                 club_code=clubs[club]['code'], total_xpts=total, avg_xpts=total/len(weeks),
                 total_xmins=mins, weeks=slots)
        if total <= 0 and mins <= 0:
            unranked_rows.append(row)
        else:
            rows.append(row)
    rows.sort(key=lambda r: (-r['total_xpts'], -r['total_xmins'], r['player_id']))
    for rank, row in enumerate(rows, 1):
        row['rank'] = rank
    if not rows:
        raise ValueError('No eligible forecast rows')
    return dict(report='NEXT6_XPTS', slide=7, gameweek=gw, requested_weeks=requested, weeks=weeks,
                complete_horizon=weeks == requested, season=view['season'], forecast_sha256=view['forecast_sha256'],
                ranking='total xPts descending; equal-window average equivalent',
                calendar=calendar, rows=rows, unranked_rows=unranked_rows, display_rows=rows[:DISPLAY_ROWS],
                layout={'width':3840, 'height':2160, 'columns':['player_photo','name','club','position','price','avg_xpts','total_xmins','fixtures'],
                        'rows_per_board':DISPLAY_ROWS, 'fixture_lines':['opponent[venue]','fdr_text','xpts'],
                        'header_footer':'locked Studio branding', 'portrait_required':True,
                        'double_fixture_layout':'stacked per-fixture tiles', 'blank_label':'BGW', 'pending_label':'TBC'})


def from_snapshot(directory):
    import json
    from datetime import datetime, timezone
    from pathlib import Path
    from video_studio.snapshot import verify_local
    from video_studio.local_forecast_view import local_forecast_view
    root = Path(directory)
    manifest = verify_local(root)
    if not manifest['forecast']:
        raise ValueError('Slide 7 requires a locally calculated forecast')
    def read(name):
        return json.loads((root/name).read_bytes())
    bootstrap = read('bootstrap.json')
    view = local_forecast_view((root/'forecast.json').read_bytes(), read('receipt.json'), bootstrap,
                               read('fixtures.json'), manifest['forecast']['gameweek'], now=datetime.now(timezone.utc))
    return build_next6_xpts(bootstrap, view)


def main():
    import argparse
    import json
    from pathlib import Path
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--snapshot', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    plan = from_snapshot(args.snapshot)
    with args.output.open('x', encoding='utf-8') as f:
        json.dump(plan, f, ensure_ascii=False, allow_nan=False, indent=2)
    print('Slide 7 report data saved. No rendering or publishing performed.')


if __name__ == '__main__':
    main()
