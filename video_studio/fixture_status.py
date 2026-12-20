"""Fixture-aware Gameweek status for the manager review. Official FPL data only.

A Gameweek is often only partly played. This module records, for every picked
player, whether the team's fixture is finished, live or still to come; keeps
unplayed players at "no points yet" (never a fake zero); rebuilds the total from
official live points to catch mismatches; and writes one clear, automatic
narration sentence for the games that are still to be played.

The user's own script is never rewritten. The generated sentence is inserted as
a separate line and returned so it can be audited.
"""
import datetime as dt
from zoneinfo import ZoneInfo

from vortex.football_identity import full_club_name
from video_studio.scene_routing import resolve_players

UK = ZoneInfo('Europe/London')
FINISHED, LIVE, UPCOMING, UNSCHEDULED = 'finished', 'live', 'upcoming', 'unscheduled'
WEEKDAYS = ('Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday')
MONTHS = ('January', 'February', 'March', 'April', 'May', 'June', 'July', 'August',
          'September', 'October', 'November', 'December')
NUMBER_WORDS = {1: 'one', 2: 'two', 3: 'three', 4: 'four', 5: 'five', 6: 'six', 7: 'seven',
                8: 'eight', 9: 'nine', 10: 'ten'}


def fixture_state(fixture):
    """Official fixture flags only; a missing kickoff means the date is not confirmed."""
    if fixture.get('finished') or fixture.get('finished_provisional'):
        return FINISHED
    if fixture.get('started'):
        return LIVE
    if not fixture.get('kickoff_time'):
        return UNSCHEDULED
    return UPCOMING


def player_state(states):
    """One status per player, correct for double Gameweeks and blanks."""
    if not states:
        return 'no_fixture'
    if LIVE in states:
        return 'live'
    if all(s == FINISHED for s in states):
        return 'played'
    if any(s == FINISHED for s in states):
        return 'partial'
    return 'pending'


def parse_kickoff(value):
    return dt.datetime.fromisoformat(value.replace('Z', '+00:00')) if value else None


def clock_label(local):
    hour = local.hour % 12 or 12
    return f"{hour}:{local.minute:02d} {'am' if local.hour < 12 else 'pm'}"


def when_phrase(kickoff, now):
    """Words that stay true even if the video is uploaded a little later."""
    if kickoff is None:
        return 'on a date still to be confirmed'
    local = kickoff.astimezone(UK)
    days = (local.date() - now.astimezone(UK).date()).days
    if days <= 0:
        return f'later today at {clock_label(local)}'
    if days == 1:
        return f'tomorrow, {WEEKDAYS[local.weekday()]}'
    if days < 7:
        return f'on {WEEKDAYS[local.weekday()]}'
    return f'on {local.day} {MONTHS[local.month - 1]}'


def short_label(kickoff):
    if kickoff is None:
        return 'TBC'
    local = kickoff.astimezone(UK)
    return f"{WEEKDAYS[local.weekday()][:3].upper()} {local.hour:02d}:{local.minute:02d}"


def club_speech(team):
    return full_club_name({'id': team['id'], 'code': team.get('code'), 'name': team['name'],
                           'short': team.get('short_name')}, speech=True)


def fixture_report(fixtures, teams, now):
    rows = []
    for f in fixtures:
        home, away = teams[f['team_h']], teams[f['team_a']]
        kickoff = parse_kickoff(f.get('kickoff_time'))
        rows.append({'id': f['id'], 'team_h': f['team_h'], 'team_a': f['team_a'],
                     'home': home['name'], 'away': away['name'],
                     'home_speech': club_speech(home), 'away_speech': club_speech(away),
                     'state': fixture_state(f), 'kickoff_utc': f.get('kickoff_time'),
                     'when': when_phrase(kickoff, now), 'label': short_label(kickoff)})
    rows.sort(key=lambda r: (r['kickoff_utc'] or '9999', r['id']))
    counts = {s: sum(r['state'] == s for r in rows) for s in (FINISHED, LIVE, UPCOMING, UNSCHEDULED)}
    return {'fixtures': rows, 'total': len(rows), 'finished': counts[FINISHED], 'live': counts[LIVE],
            'to_play': counts[UPCOMING] + counts[UNSCHEDULED],
            'complete': bool(rows) and counts[FINISHED] == len(rows)}


def active_multipliers(squad, automatic_subs):
    """Official multiplier, adjusted for automatic substitutions already made."""
    result = {p['player_id']: p['multiplier'] for p in squad}
    for sub in automatic_subs or []:
        if sub.get('element_out') in result:
            result[sub['element_out']] = 0
        if sub.get('element_in') in result and result[sub['element_in']] == 0:
            result[sub['element_in']] = 1
    return result


def annotate_squad(squad, elements, fixtures, live_elements, automatic_subs):
    """Add status and observed points. Pending players keep points=None, never zero."""
    club = {int(e['id']): e['team'] for e in elements}
    live = {int(e['id']): e.get('stats', {}) for e in live_elements}
    multipliers = active_multipliers(squad, automatic_subs)
    for p in squad:
        states = [fixture_state(f) for f in fixtures
                  if club[p['player_id']] in (f['team_h'], f['team_a'])]
        p['status'] = player_state(states)
        stats = live.get(p['player_id'], {})
        observed = p['status'] in ('played', 'live', 'partial') and 'total_points' in stats
        p['gw_points'] = stats['total_points'] if observed else None
        p['gw_minutes'] = stats.get('minutes') if observed else None
        p['active_multiplier'] = multipliers[p['player_id']]
    return squad


def reconcile(squad, official_points, transfer_cost):
    """Rebuild the total from official live points. Advisory: flags, never edits."""
    gross = sum(p['gw_points'] * p['active_multiplier'] for p in squad if p['gw_points'] is not None)
    net = gross - (transfer_cost or 0)
    return {'computed_gross': gross, 'computed_net': net, 'official_points': official_points,
            'matches': official_points in (gross, net),
            'active_players_still_to_score': sum(p['gw_points'] is None and p['active_multiplier'] > 0
                                                 for p in squad)}


def status_notice(report, now):
    """One plain sentence for live and unplayed fixtures; empty when everything is done."""
    live = [r for r in report['fixtures'] if r['state'] == LIVE]
    later = [r for r in report['fixtures'] if r['state'] in (UPCOMING, UNSCHEDULED)]
    parts = []
    if live:
        games = ' and '.join(f"{r['home_speech']} against {r['away_speech']}" for r in live)
        parts.append(f"{games} {'is' if len(live) == 1 else 'are'} still in play.")
    if later:
        n = len(later)
        count = NUMBER_WORDS.get(n, str(n))
        parts.append(f"There {'is' if n == 1 else 'are'} still {count} "
                     f"fixture{'' if n == 1 else 's'} to play this gameweek.")
        clauses = [f"{r['home_speech']} face {r['away_speech']} {r['when']}" for r in later]
        joined = clauses[0] if n == 1 else ', '.join(clauses[:-1]) + ', and ' + clauses[-1]
        parts.append(joined + '.')
    return ' '.join(parts)


def insert_notice(script, notice, pending_ids, roster):
    """Place the notice after the first line that names a pending player; else at the end."""
    if not notice:
        return script
    lines = script.split('\n')
    for i, line in enumerate(lines):
        ids, _ = resolve_players(line, roster)
        if pending_ids.intersection(ids):
            return '\n'.join(lines[:i + 1] + [notice] + lines[i + 1:])
    return script.rstrip('\n') + '\n' + notice


def review_status(squad, picks_data, bootstrap, fixtures, live, official_points, transfer_cost, now):
    teams = {t['id']: t for t in bootstrap['teams']}
    annotate_squad(squad, bootstrap['elements'], fixtures, live['elements'], picks_data.get('automatic_subs'))
    report = fixture_report(fixtures, teams, now)
    notice = status_notice(report, now)
    pending = {p['player_id'] for p in squad if p['status'] in ('pending', 'partial')}
    return {'fixture_status': report, 'points_check': reconcile(squad, official_points, transfer_cost),
            'status_notice': notice, 'pending_player_ids': sorted(pending)}
