"""Manual Studio private input preparation. Never log scripts or manager identity."""
import argparse
import datetime as dt
import json
import os
import re
import urllib.request
from pathlib import Path
from video_studio.scene_routing import route_episode
from video_studio import fixture_status
from video_studio.render_contract import prepare_sections
from video_studio.narration_settings import narration_contract

API = 'https://fantasy.premierleague.com/api/'
# User-approved public FPL entry reference; never include in render metadata.
DEFAULT_MANAGER_ID = '145784'
SECTIONS = ('TEAM_STATS', 'xG', 'DEFCON', 'GAME_STATE', 'OPPONENT_EXPLOIT', 'OWNERSHIP', 'NEXT6_XPTS', 'CHIP_STRATEGY')
REPORT_SCRIPT_FIELDS = ("team_stats","xg","defcon","game_state","opponent_exploit","ownership","next6_xpts","chip_strategy")
SCRIPT_ORDER = ('intro', 'intro_brief', 'review', *REPORT_SCRIPT_FIELDS, 'final')


class NoSectionsError(ValueError):
    pass


def manager_secret(value):
    value = value.strip()
    if not re.fullmatch(r'[1-9][0-9]{0,11}', value):
        raise ValueError('Invalid Studio manager ID.')
    return value


def configured_manager_id(environ):
    """Optional environment override; no secret setup required."""
    return manager_secret(environ.get('STUDIO_FPL_MANAGER_ID', '').strip() or DEFAULT_MANAGER_ID)


def script_text(value, manager_id, *, required=False):
    value = value.strip()
    if required and not value:
        raise ValueError('An intro and hook are required.')
    if any(ord(c) < 32 and c not in '\n\r\t' for c in value):
        raise ValueError('Invalid script text.')
    # Reject accidental disclosure instead of sending it to a voice service.
    compact = re.sub(r'[^0-9]', '', value)
    if manager_id in compact or re.search(r'(?i)(?:fantasy\.premierleague\.com/entry/|/api/entry/)', value):
        raise ValueError('Remove private manager identifiers or links from the script.')
    return value


def prepare_validated_sections(supplied, manager_id, profile):
    """Validate narration and sanitize a configured manager reference in visual cues."""
    manager_id = manager_secret(manager_id)
    scripts = {}
    for key, value in supplied.items():
        value = value.strip()
        if any(ord(c) < 32 and c not in '\n\r\t' for c in value):
            raise ValueError('Invalid script text.')
        if value:
            scripts[key] = value
    if not scripts:
        raise NoSectionsError('Enter at least one section before running Studio.')
    prepared = prepare_sections(scripts, profile, narration_contract())
    pattern = re.compile(r'(?i)\bmanager\s+id\s*[:#]?\s*([0-9]+)\b')
    def configured_reference(match):
        if match.group(1) != manager_id:
            raise ValueError('Visual manager reference does not match Studio manager.')
        return 'configured manager'
    for section in prepared['sections'].values():
        script_text(section['script'], manager_id, required=True)
        for key, value in section['directions'].items():
            script_text(key, manager_id)
            if key in ('animation', 'graphics'):
                value = pattern.sub(configured_reference, value)
            section['directions'][key] = script_text(value, manager_id)
    return prepared


def fetch(path):
    # Only the official FPL endpoint. No raw URL, response or exception in logs.
    request = urllib.request.Request(API + path, headers={'User-Agent': 'FPL-VORTEX-Studio/1.0'})
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return json.load(response)
    except Exception:
        raise RuntimeError('Official FPL data unavailable.') from None


def integer(value, *, nullable=False):
    if value is None and nullable:
        return None
    if type(value) is not int:
        raise ValueError('Invalid official review statistic.')
    return value


def build_episode(manager_id, intro='', review='', final='', *, intro_brief='', report_scripts=None, profile='draft', get=fetch, now=None):
    manager_id = manager_secret(manager_id)
    report_scripts = {} if report_scripts is None else report_scripts
    if set(report_scripts) - set(REPORT_SCRIPT_FIELDS):
        raise ValueError('Unknown report script field.')
    supplied = {'intro': intro, 'intro_brief': intro_brief, 'review': review, 'final': final, **report_scripts}
    prepared = prepare_validated_sections({k: supplied.get(k, "") for k in SCRIPT_ORDER}, manager_id, profile)
    scripts = prepared['scripts']
    cues = {k: '\n'.join(v['directions'].get(n, '') for n in ('animation', 'graphics')) for k, v in prepared['sections'].items()}
    now = now or dt.datetime.now(dt.timezone.utc)
    bootstrap = get('bootstrap-static/')
    routing = route_episode(scripts, dict(zip(REPORT_SCRIPT_FIELDS, SECTIONS)), bootstrap['elements'], cues)
    if tuple(scripts)==SCRIPT_ORDER:
        # Keep locked chapter sources and explicit visual cues; ignore incidental
        # spoken keywords. Intro and closing retain heroes.
        defaults=dict(zip(REPORT_SCRIPT_FIELDS,SECTIONS));defaults['review']='MANAGER_REVIEW'
        for route in routing['scene_routes']:
            section=route['section']
            locked = [defaults[section]] if section in defaults else []
            route['data_sources'] = list(dict.fromkeys(locked + route['cue_data_sources']))
            route['routing_basis'] = 'locked_full_episode_with_cues' if route['cue_data_sources'] else 'locked_full_episode'
        routing['report_order']=list(SECTIONS)
        routing['report_script_sections']={s:[k] for k,s in zip(REPORT_SCRIPT_FIELDS,SECTIONS)}
        routing['needs_manager_review']=True
    # Keep the legacy per-report lookup; scene_routes retains every occurrence.
    report_scripts = {source: scripts[sections[0]] for source, sections in routing['report_script_sections'].items()}
    events = bootstrap['events']
    def deadline(e):
        return dt.datetime.fromisoformat(e['deadline_time'].replace('Z', '+00:00'))
    future = sorted((e for e in events if deadline(e) > now), key=deadline)
    if not future:
        raise ValueError('No upcoming FPL deadline.')
    gw = integer(future[0]['id'])
    review_data = None
    if routing['needs_manager_review']:
        history = get(f'entry/{manager_id}/history/')['current']
        history = sorted((h for h in history if type(h.get('event')) is int and h['event'] < gw), key=lambda h: h['event'])
        if not history or len({h['event'] for h in history}) != len(history):
            raise ValueError('No unique official manager Gameweek history.')
        current = history[-1]
        w = current['event']
        event = next(e for e in events if e['id'] == w)
        data = get(f'entry/{manager_id}/event/{w}/picks/')
        picks = data['picks']
        roster = {p['id']: p for p in bootstrap['elements']}
        if (len(picks) != 15 or len({p['element'] for p in picks}) != 15
                or sorted(p['position'] for p in picks) != list(range(1, 16))
                or sum(p.get('is_captain') is True for p in picks) != 1
                or sum(p.get('is_vice_captain') is True for p in picks) != 1):
            raise ValueError('Invalid official squad data.')
        players = []
        for p in sorted(picks, key=lambda p: p['position']):
            name = script_text(roster[p['element']]['web_name'], manager_id, required=True)
            players.append({'name': name, 'player_id': integer(p['element']),
                            'position': roster[p['element']].get('element_type'), 'slot': integer(p['position']),
                            'multiplier': integer(p['multiplier']),
                            'captain': p['is_captain'] is True, 'vice_captain': p['is_vice_captain'] is True})
        previous = history[-2] if len(history) > 1 else {}
        rank = integer(current.get('overall_rank'), nullable=True)
        previous_rank = integer(previous.get('overall_rank'), nullable=True)
        review_data = {'gameweek': w, 'provisional': not bool(event.get('data_checked')),
                       'points': integer(current['points']), 'total_points': integer(current['total_points']),
                       'overall_rank': rank, 'rank_movement': previous_rank-rank if rank is not None and previous_rank is not None else None,
                       'bench_points': integer(current.get('points_on_bench'), nullable=True),
                       'transfer_cost': integer(current.get('event_transfers_cost'), nullable=True), 'squad': players}
        # Which games are finished, live or still to come; unplayed players keep no points.
        review_data.update(fixture_status.review_status(
            players, data, bootstrap, get(f'fixtures/?event={w}'), get(f'event/{w}/live/'),
            review_data['points'], review_data['transfer_cost'], now))
        review_data['fixtures_complete'] = review_data['fixture_status']['complete']
    # Preserve supplied narration; fixture status remains available to graphics.
    auto_narration = None
    # No entry ID, manager name, team name, profile URL, raw payload or token survives.
    return {'schema': 'studio-episode-input-v1', 'target_gameweek': gw, 'scripts': scripts,
            'review': review_data, 'auto_narration': auto_narration, **routing,
            'render_profile': prepared['render_profile'], 'sections': prepared['sections'],
            'unresolved_sections': prepared['unresolved_sections'],
            'script_order': list(scripts), 'report_scripts': report_scripts,
            'commentary_mode': 'manual', 'voice': 'en-GB-RyanNeural',
            'status': 'inputs_prepared_not_rendered'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    try:
        plan = build_episode(configured_manager_id(os.environ),
                             os.environ.get('STUDIO_INTRO', ''),
                             os.environ.get('STUDIO_REVIEW', ''),
                             os.environ.get('STUDIO_FINAL', ''),
                             intro_brief=os.environ.get('STUDIO_INTRO_BRIEF', ''),
                             profile=os.environ.get('STUDIO_RENDER_PROFILE', 'draft'),
                             report_scripts={k: os.environ.get('STUDIO_' + k.upper(), '')
                                             for k in REPORT_SCRIPT_FIELDS})
        # Create with mode 0600, never overwrite or upload.
        fd = os.open(args.output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, 'w', encoding='utf-8') as stream:
            json.dump(plan, stream, ensure_ascii=False, allow_nan=False, indent=2)
    except NoSectionsError:
        raise SystemExit('Enter at least one section before running Studio.') from None
    except Exception:
        # Do not expose exception strings; HTTP errors often contain the entry URL.
        raise SystemExit('Studio input preparation failed. Check script, manager configuration and FPL availability.') from None
    print('Studio inputs prepared for '+plan['render_profile']['name']+'. No video rendered or uploaded.')
    review = plan['review'] or {}
    if review and not review['fixtures_complete']:
        status = review['fixture_status']
        print(f"::notice::Gameweek in progress: {status['finished']} of {status['total']} fixtures finished; "
              "unplayed players show no points and the narrator states the remaining fixtures.")
    if review and not review['points_check']['matches']:
        print('::warning::Studio review: points rebuilt from official live data differ from the FPL-reported total. Check before release.')
    if plan['unresolved_sections']:
        print('Some animation/timing/graphics directions still require renderer support; they are not spoken text.')


if __name__ == '__main__':
    main()
