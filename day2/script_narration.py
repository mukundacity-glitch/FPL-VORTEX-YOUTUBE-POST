"""Roster-derived spoken identities and five-week fixture editorial for script videos."""
import re
from statistics import mean

from vortex.football_identity import full_club_name


def player_name(player):
    """Keep recognisable web names; expand provider initials from the same identity."""
    web = player['web_name'].strip()
    prefix = re.match(r'^(?:(?:[A-ZÀ-ÖØ-Þ]\s*\.\s*)|(?:[A-ZÀ-ÖØ-Þ]\s+))+(\S.*)$', web)
    if prefix:
        return player['first_name'].split()[0] + ' ' + prefix[1]
    if re.search(r'(?<!\w)[A-ZÀ-ÖØ-Þ]\s*\.', web) or re.match(r'^[A-ZÀ-ÖØ-Þ]\s+', web):
        return ' '.join(f"{player['first_name']} {player['second_name']}".split())
    return web


def spoken_club_name(team):
    """Owner prefers the familiar Brighton name rather than the formal long name."""
    if team.get('short_name') == 'BHA':
        return 'Brighton'
    return full_club_name(team, speech=True)


def spoken(text, roster):
    """Replace entire aliases once, avoiding cascades and collisions with normal words."""
    aliases = {}
    for p in roster['elements']:
        name = player_name(p)
        if name != p['web_name']:
            web = p['web_name']
            aliases[web] = name
            aliases[re.sub(r'\.\s*', '. ', web)] = name
            aliases[re.sub(r'\.\s*', ' ', web)] = name
    for t in roster['teams']:
        full = spoken_club_name(t)
        aliases[full_club_name(t, speech=True)] = full
        aliases[full] = full  # Protect an already-expanded name from a shorter prefix alias.
        aliases[full_club_name(t)] = full
        for alias in (t['name'], t['short_name']):
            if alias != full:
                aliases[alias] = full
    if aliases:
        pattern = r'(?<!\w)(?:' + '|'.join(re.escape(k) for k in sorted(aliases, key=len, reverse=True)) + r')(?!\w)'
        # Club codes are case-sensitive: "NEW" must not replace the adjective "new".
        text = re.sub(pattern, lambda m: aliases[m[0]], text)
    return text


def polish(text, index=0):
    """Vary only neutral stock wording; preserve names, evidence and recommendations."""
    variants = {
        'The model projects': ('The model projects', 'The forecast estimates', 'The projection suggests', 'The numbers point to', 'The estimate is'),
        'My calculations put': ('My calculations put', 'The numbers put', 'The forecast puts', 'These estimates put', 'The projections put'),
        'Looking at the fixtures,': ('Looking at the fixtures,', 'Across the upcoming schedule,', 'For the next few matches,', 'Turning to the opponents,', 'On the fixture list,'),
        'When it comes to': ('When it comes to', 'Turning to', 'On'),
    }
    for phrase, options in variants.items():
        text = text.replace(phrase, options[index % len(options)])
    text = re.sub(r'\bHe has (\d+(?:\.\d+)?) (points|goals|assists)\b',
                  lambda m: (f'He has {m[1]} {m[2]}', f'His {m[2]} tally stands at {m[1]}',
                             f"He’s recorded {m[1]} {m[2]}", f'The total is {m[1]} {m[2]}',
                             f'He sits on {m[1]} {m[2]}')[index % 5], text)
    # Remove an exact repeated sentence only within this narration beat.
    parts = re.split(r'(?<=[!?])\s+|(?<=\.)\s+(?=[A-Z])', text)
    seen, out = set(), []
    for part in parts:
        if part.casefold() not in seen:
            out.append(part)
            seen.add(part.casefold())
    return ' '.join(out)


def fixture_ranking(rows, teams):
    """Same attacking FDR as the ticker, five GWs; blanks carry maximum difficulty.

    This ranks schedules, not players or win probabilities. One attacking player
    per club supplies identical team-fixture ratings; xPts never affects the order.
    """
    ranked = []
    for team in teams:
        candidates = [r for r in rows.values() if r['team_id'] == team['id'] and r['position'] >= 3]
        if not candidates:
            raise ValueError('No verified attacking schedule for a club')
        row = min(candidates, key=lambda r: r['player_id'])
        weeks = row['weeks'][:5]
        if len(weeks) != 5 or any(w['status'] not in ('complete', 'blank') for w in weeks):
            raise ValueError('Five resolved Gameweeks required for fixture commentary')
        fx = [f for w in weeks for f in w['fixtures']]
        score = mean(mean(f['fdr'] for f in w['fixtures']) if w['fixtures'] else 5 for w in weeks)
        ranked.append({'team_id': team['id'], 'name': spoken_club_name(team), 'club_code': team['code'],
                       'short': team['short_name'], 'weeks': weeks, 'score': score,
                       'blanks': sum(not w['fixtures'] for w in weeks),
                       'easy': sum(f['band'] == 'green' for f in fx),
                       'hard': sum(f['band'] == 'red' for f in fx),
                       'homes': sum(f['venue'] == 'H' for f in fx), 'matches': len(fx)})
    ranked.sort(key=lambda r: (r['score'], -r['matches'], r['team_id']))
    for i, row in enumerate(ranked, 1):
        row['rank'] = i
    return ranked


def fixture_commentary(ranked, *, compact=False):
    """Distinct evidence-led reasons for the five targets and three hardest runs."""
    targets, avoids = ranked[:5], list(reversed(ranked[-3:]))
    if len(ranked) < 8:
        raise ValueError('Eight distinct clubs required for fixture commentary')
    target_lines, avoid_lines = [], []
    for i, r in enumerate(targets):
        # Each reason uses a different observable property, including tied scores.
        fixtures = [f for w in r['weeks'] for f in w['fixtures']]
        toughest = max((f['fdr'] for f in fixtures), default=5)
        opener = mean(f['fdr'] for f in r['weeks'][0]['fixtures']) if r['weeks'][0]['fixtures'] else 5
        reasons = [f"lowest schedule score, {r['score']:.1f}",
                   f"{r['easy']} favourable matches",
                   f"{r['homes']} home fixtures",
                   f"hardest test rated {toughest:.1f}",
                   f"opening difficulty {opener:.1f}"]
        r['reason'] = reasons[i]
        brief = [f"lowest score {r['score']:.1f}", f"{r['easy']} favourable", f"{r['homes']} at home",
                 f"hardest {toughest:.1f}", f"opens at {opener:.1f}"][i]
        target_lines.append(f"{i + 1}, {r['name']}: {brief}." if compact else
                            f"{i + 1}, {r['name']}: {r['reason']}.")
    for i, r in enumerate(avoids):
        reasons = [f"highest rating, {r['score']:.1f}", f"{r['hard']} tough opponents",
                   f"{r['blanks']} blank weeks" if r['blanks'] else f"only {r['easy']} softer games"]
        r['reason'] = reasons[i]
        brief = [f"highest score {r['score']:.1f}", f"{r['hard']} tough",
                 f"{r['blanks']} blanks" if r['blanks'] else f"{r['easy']} softer"][i]
        avoid_lines.append(f"{i + 1}, {r['name']}: {brief}." if compact else
                           f"{i + 1}, {r['name']}: {r['reason']}.")
    lead = 'Five-week attacking difficulty: lower is easier; blanks score five. Targets: '
    end = ' Avoid these three schedules for new buys: '
    return lead + ' '.join(target_lines), end + ' '.join(avoid_lines)
