"""Day 1 review visual inputs. This layer never generates forecasts or edits branding."""

from base64 import b64encode
from collections.abc import Mapping
from pathlib import Path


def _integer(value):
    return value if type(value) is int else None


def recent_settled_matches(history, fixtures, events, teams, review_gw):
    """Return up to six distinct score-checked PL fixtures, not six GWs.

    Missing/corrupt/conflicting lines are omitted, never treated as zeros.
    A genuine DNP is explicit and remains on the chart.
    """
    finished_events = {
        e['id'] for e in events if e.get('finished') is True
        and e.get('data_checked') is True and _integer(e.get('id')) is not None
        and e['id'] <= review_gw
    }
    by_id = {f['id']: f for f in fixtures if _integer(f.get('id')) is not None
             and f.get('finished') is True and f.get('event') in finished_events}
    matches, conflicts = {}, set()
    for row in history:
        if not isinstance(row, Mapping):
            continue
        fid = _integer(row.get('fixture'))
        f = by_id.get(fid)
        venue = row.get('was_home')
        pts, mins = _integer(row.get('total_points')), _integer(row.get('minutes'))
        if not f or type(venue) is not bool or pts is None or mins is None or not 0 <= mins <= 120:
            continue
        if row.get('round') != f['event'] or (mins == 0 and pts != 0):
            continue
        opponent = f.get('team_a' if venue else 'team_h')
        short = teams.get(opponent, {}).get('short_name')
        kickoff = f.get('kickoff_time')
        if (opponent != row.get('opponent_team') or not isinstance(short, str)
                or not short or not isinstance(kickoff, str) or not kickoff):
            continue
        item = dict(fixture=fid, gw=f['event'], kickoff=kickoff, opponent=short,
                    venue='H' if venue else 'A', points=pts, dnp=mins == 0)
        if fid in matches and matches[fid] != item:
            conflicts.add(fid)
        matches[fid] = item
    return sorted(
        (v for k, v in matches.items() if k not in conflicts),
        key=lambda row: (row['kickoff'], row['fixture']),
    )[-6:]


def broadcast_fonts():
    directory = Path(__file__).parent
    css = ''
    font = b64encode((directory / 'scene3_assets/Inter.ttf').read_bytes()).decode('ascii')
    css = "@font-face{font-family:ReviewInter;font-weight:100 900;src:url(data:font/ttf;base64," + font + ")}" + css
    display = directory.parent / 'day3/assets/fonts/BarlowCondensed-Bold.ttf'
    face = b64encode(display.read_bytes()).decode('ascii')
    css = "@font-face{font-family:ReviewDisplay;font-weight:700;src:url(data:font/ttf;base64," + face + ")}" + css
    return css


def spotlight_markup():
    directory = Path(__file__).parent
    from .day1_hero_card import hero_css, hero_runtime
    css = broadcast_fonts() + (directory / 'day1_spotlight.css').read_text(encoding='utf-8') + hero_css()
    js = hero_runtime() + (directory / 'day1_spotlight.js').read_text(encoding='utf-8')
    return f'<style id="vx-approved-spotlight-css">{css}</style>', f'<script id="vx-approved-spotlight-js">{js}</script>'
