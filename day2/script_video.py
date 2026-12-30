"""One-box script (names + 9 tagged sections) to narrated video. Data: official FPL + verified MY-FPL-DATA."""
import argparse, asyncio, base64, gzip, html, json, os, re, subprocess, sys, unicodedata
from concurrent.futures import ThreadPoolExecutor
from difflib import SequenceMatcher
from math import ceil
from pathlib import Path

from day2.script_narration import fixture_ranking, fixture_commentary, player_name, polish, spoken
from day2.script_presentation import page, branding, player_panel, brand_card, check_layout

GROUPS = {3: 'BUY', 5: 'SELL', 7: 'HOLD'}
CHAPTERS = {1:'intro',2:'buy',3:'buy',4:'sell',5:'sell',6:'hold',7:'hold',8:'closing',9:'closing'}
TAGS = {'deadline', 'agenda', 'fdr', 'section', 'card', 'stats', 'chart', 'fixtures', 'xgdc',
        'xpts', 'forecast', 'verdict', 'board', 'subscribe'}
PLAYER_KEYS = {'rank', 'name', 'position', 'price', 'total_points', 'ownership', 'form', 'last5_starts',
               'last5_ga', 'last5_xgi', 'fixtures', 'avg_fdr', 'xg', 'xa', 'defcon90',
               'next_mins', 'next_xpts', 'next5_xpts', 'next6_xpts'}
POSITIONS = {1: 'goalkeeper', 2: 'defender', 3: 'midfielder', 4: 'forward'}


class Bad(Exception):
    pass


def parse(text):
    """GitHub's input box removes newlines, so split on markers only."""
    text = text.replace('```', ' ')
    heads = list(re.finditer(r'##\s*([1-9])(?!\d)[.)]?', text))
    numbers = [int(m[1]) for m in heads]
    if numbers != list(range(1, 10)):
        found = ', '.join(map(str, numbers)) or 'none'
        raise Bad('Script needs headings ## 1 through ## 9 once each, in order; punctuation after the number is optional. '
                  f'Found: {found}. Nothing rendered or uploaded.')
    top, names = text[:heads[0].start()], {}
    parts = re.split(r'(BUY|SELL|HOLD)\s*:', top, flags=re.IGNORECASE)
    for key, value in zip(parts[1::2], parts[2::2]):
        names[key.upper()] = [n.strip().strip('•* \t') for n in re.split(r'[,;|\n\r]+', value)
                              if n.strip().strip('•* \t')]
    for key in ('BUY', 'SELL', 'HOLD'):
        if not 1 <= len(names.get(key, [])) <= 5 or 'name' in [n.lower() for n in names[key]]:
            raise Bad(f'Put 1 to 5 real names on the {key}: line, above ## 1.')

    def lines(body):
        found = re.split(r'(IF DOUBT\s*:\s*)?\[show\s+([a-z0-9]+)\]', body)
        out = []
        for doubt, tag, said in zip(found[1::3], found[2::3], found[3::3]):
            said = ' '.join(said.split())
            if tag not in TAGS or not said or '<' in said:
                raise Bad(f'Bad, empty or unfilled line: [show {tag}]')
            out.append({'tag': tag, 'say': said, 'doubt': bool(doubt)})
        return out

    sections = []
    for i, head in enumerate(heads, 1):
        body = text[head.end():heads[i].start() if i < 9 else len(text)]
        if i in GROUPS:
            key = GROUPS[i]
            versions = re.split(r'VERSION\s*([1-5])', body)
            numbers = [int(v) for v in versions[1::2]]
            if numbers != list(range(1, len(names[key]) + 1)):
                raise Bad(f'Section {i} needs one VERSION per {key} name ({len(names[key])}).')
            blocks = [lines(v) for v in versions[2::2]]
        else:
            blocks = [lines(body)]
        if not all(blocks):
            raise Bad(f'Section {i} has no [show ...] lines.')
        sections.append({'number': i, 'blocks': blocks})
    return names, sections


def fill(said, values):
    def swap(m):
        if m[1] not in values:
            raise Bad(f'Unknown or unavailable placeholder: {{{m[1]}}}')
        return str(values[m[1]])
    out = re.sub(r'\{(\w+)\}', swap, said)
    if '{' in out or '}' in out:
        raise Bad('Broken curly bracket in script.')
    return out


def plain(s):
    s = s.casefold().translate(str.maketrans({'ø': 'o', 'ł': 'l', 'đ': 'd', 'æ': 'ae', 'œ': 'oe', 'ı': 'i', 'ð': 'd', 'þ': 'th'}))
    s = unicodedata.normalize('NFKD', s).encode('ascii', 'ignore').decode().lower()
    return ' '.join(re.sub(r'[^a-z0-9]+', ' ', s).split())


def squash(s):
    return plain(s).replace(' ', '')


def alike(a, b):
    return SequenceMatcher(None, a, b).ratio()


NICKNAMES = {'manu': 'Man Utd', 'manunited': 'Man Utd', 'manchesterunited': 'Man Utd', 'mancity': 'Man City',
             'manchestercity': 'Man City', 'tottenham': 'Spurs', 'villa': 'Aston Villa', 'forest': "Nott'm Forest",
             'nottingham': "Nott'm Forest"}


def split_club(typed, teams):
    """'RogersCjelsea' or 'Isak-Liverpool' -> (player text, club id or None)."""
    clubs = {squash(t[k]): t['id'] for t in teams for k in ('name', 'short_name')}
    by_name = {squash(t['name']): t['id'] for t in teams}
    clubs.update({nick: by_name[squash(n)] for nick, n in NICKNAMES.items() if squash(n) in by_name})
    # Prefer whole club labels, at either end, before trying joined/typo suffixes.
    chunks = list(re.finditer(r'[^\W_]+', typed, flags=re.UNICODE))
    for start in range(1, len(chunks)):
        tail = typed[chunks[start].start():]
        if squash(tail) in clubs:
            return typed[:chunks[start].start()].strip(' -_.,:()[]/–—'), clubs[squash(tail)]
    for end in range(len(chunks) - 1, 0, -1):
        prefix = typed[:chunks[end].start()]
        if squash(prefix) in clubs:
            return typed[chunks[end].start():].strip(' -_.,:()[]/–—'), clubs[squash(prefix)]
    text, best = squash(typed), None
    for i in range(3, len(text) - 2):
        tail = text[i:]
        for alias, club in clubs.items():
            score = alike(tail, alias)
            if score >= (.8 if len(tail) > 3 else 1) and (not best or (score, len(tail)) > best[:2]):
                best = (score, len(tail), club)
    if not best:
        return typed, None
    # Normalisation can expand one character into several letters (e.g. æ).
    letters = [i for i, c in enumerate(typed) for _ in squash(c)]
    return typed[:letters[-best[1]]].strip(' -_.,:()[]/–—'), best[2]


def name_score(typed, p):
    """Rank identity evidence first, then retain the actual spelling distance."""
    want = squash(typed)
    if not want:
        return (0, 0)
    full = f"{p['first_name']} {p['second_name']}"
    aliases = [x for x in (p['web_name'], full, p['second_name']) if squash(x)]
    if any(want == squash(x) for x in aliases):
        return (3, 1)
    words = plain(typed).split()
    first, last = plain(p['first_name']).split(), plain(p['second_name']).split()
    if sorted(words) == sorted(plain(full).split()):
        return (3, 1)  # Surname followed by first name.
    if first and last:
        initials = {first[0][0], ''.join(w[0] for w in first)}
        if any(want == initial + ''.join(last) for initial in initials):
            return (2, 1)  # C. Palmer, CPalmer, or multiple first initials.
    if words and all(w in plain(full).split() for w in words):
        return (1, 1)
    return (0, max(alike(want, squash(x)) for x in aliases))


def owned(p):
    return float(p.get('selected_by_percent') or 0)


def match_player(typed, players, teams):
    """Respect explicit identity; choose highest live ownership between comparable names."""
    if typed.strip().isdigit():
        for p in players:
            if p['id'] == int(typed):
                return p
        raise Bad(f'No FPL player has ID {typed}.')
    def ranked(pool):
        return sorted(((name_score(name, p), p['id'], p) for p in pool),
                      key=lambda r: (-r[0][0], -r[0][1], r[1]))

    # An exact roster name must not be shortened by an inferred club suffix.
    name = typed
    found = ranked(players)
    if not found or found[0][0][0] == 0:
        name, club = split_club(typed, teams)
        if club is not None:
            found = ranked([p for p in players if p['team'] == club])
        else:
            found = ranked(players)
    best = found[0][0] if found else (0, 0)
    close = sorted((p for (tier, similarity), _, p in found if tier == best[0] and
                    (tier > 0 or (similarity >= .75 and best[1] - similarity < .04))),
                   key=owned, reverse=True)
    if len(close) > 1:
        short = {t['id']: t['short_name'] for t in teams}
        others = ', '.join(f"{p['web_name']}-{short[p['team']]} ({owned(p)}%)" for p in close[1:])
        print(f'"{typed}": took {close[0]["web_name"]}-{short[close[0]["team"]]} ({owned(close[0])}% owned) over {others}.', flush=True)
        return close[0]
    if len(close) != 1:
        short = {t['id']: t['short_name'] for t in teams}
        near = ', '.join(f"{p['web_name']}-{short[p['team']]} (ID {p['id']})" for _, _, p in found[:4])
        raise Bad(f'Not sure who "{typed}" is. Closest: {near}. Type one of these or its ID.')
    return found[0][2]


def match_all(names, players, teams):
    """Match every name before failing, so one run shows all problems."""
    short = {t['id']: t['short_name'] for t in teams}
    picked, problems = {}, []
    for key, typed_names in names.items():
        picked[key] = []
        for typed in typed_names:
            try:
                p = match_player(typed, players, teams)
                picked[key].append(p)
                print(f"{key}: {typed} -> {p['web_name']} ({short[p['team']]})", flush=True)
            except Bad as exc:
                problems.append(f'{key}: {exc}')
    if problems:
        raise Bad('\n'.join(problems))
    return picked


def player_values(p, row, history, rank):
    """history: finished-gameweek entries from element-summary."""
    rounds = sorted({h['round'] for h in history})[-3:]
    last5 = sorted(history, key=lambda h: h['kickoff_time'])[-5:]
    weeks = row['weeks']
    fixtures = [f for w in weeks[:5] for f in w['fixtures']]
    spoken = ', '.join(f"{f['name']} {'at home' if f['venue'] == 'H' else 'away'}" for f in fixtures)
    one = lambda v: f'{v:.1f}'
    values = {
        'rank': rank, 'name': player_name(p), 'position': POSITIONS[p['element_type']],
        'price': one(p['now_cost'] / 10), 'total_points': p['total_points'], 'ownership': p['selected_by_percent'],
        'form': one(sum(h['total_points'] for h in history if h['round'] in rounds) / max(1, len(rounds))),
        'last5_starts': sum(h['starts'] for h in last5),
        'last5_ga': sum(h['goals_scored'] + h['assists'] for h in last5),
        'last5_xgi': f"{sum(float(h['expected_goal_involvements']) for h in last5):.2f}",
        'xg': p['expected_goals'], 'xa': p['expected_assists'], 'defcon90': p['defensive_contribution_per_90'],
        'fixtures': spoken or 'no confirmed matches', 'avg_fdr': one(sum(f['fdr'] for f in fixtures) / len(fixtures)) if fixtures else 'unknown',
        'next_mins': round(weeks[0]['xmins']), 'next_xpts': one(weeks[0]['xpts']),
        'next5_xpts': one(sum(w['xpts'] for w in weeks[:5])), 'next6_xpts': one(sum(w['xpts'] for w in weeks[:6])),
    }
    if p['element_type'] == 1:
        # Season fields and completed-match observations only; missing is not zero.
        def total(field):
            return sum(h[field] for h in last5) if last5 and all(type(h.get(field)) is int for h in last5) else None
        values.update(keeper_saves=p.get('saves'), keeper_cs=p.get('clean_sheets'),
                      keeper_gc=p.get('goals_conceded'), recent_matches=len(last5), last5_saves=total('saves'),
                      last5_cs=total('clean_sheets'), last5_gc=total('goals_conceded'))
    return values


def keeper_narration(tag, say, v):
    if v.get('position') != 'goalkeeper':
        return say
    def phrase(pairs):
        singular = {'saves': 'save', 'clean sheets': 'clean sheet', 'goals conceded': 'goal conceded'}
        return ', '.join(f'{v[k]} {singular.get(label, label) if v[k] == 1 else label}'
                         for k, label in pairs if v.get(k) is not None)
    if tag == 'xgdc':
        facts = phrase([('keeper_saves','saves'), ('keeper_cs','clean sheets'), ('keeper_gc','goals conceded')])
        return (f"For {v['name']}, the goalkeeper evidence this season is {facts}. "
                "Watch minutes security, save points and clean-sheet chances.") if facts else (
                f"Verified goalkeeper season statistics are unavailable for {v['name']}. Focus on minutes and clean-sheet prospects.")
    import re
    attack = re.compile(r'\b(?:xg|xa|xgi|expected assists|expected goal involvements?|defcon)\b|goals\s*(?:\+|and)\s*assists|expected goals(?!\s+(?:conceded|against))', re.I)
    if tag in ('chart', 'stats', 'card') and attack.search(say):
        facts = phrase([('last5_saves','saves'),('last5_cs','clean sheets'),('last5_gc','goals conceded')])
        remaining = ' '.join(sentence for sentence in re.split(r'(?<=[.!?])\s+',say) if not attack.search(sentence))
        return ((f"Across his last {v.get('recent_matches',5)} completed matches, {facts}. " if facts else
                 "Recent goalkeeper statistics are not available. ") + remaining).strip()
    return say


def script_voice_settings(lock):
    # Explicit owner-requested, Day 2-only modest acceleration. Pitch/volume and
    # voice identity remain exactly the approved standard; other routes unchanged.
    return {'voice': lock['voice'], **lock['profiles']['standard'], 'rate': '+14%'}


def observed(p, history):
    mins = [h['minutes'] for h in history if h['minutes'] > 0]
    return {'player_id': p['id'], 'saves_per90': p.get('saves_per_90'),
            'defensive_contribution_per90': float(p['defensive_contribution_per_90']),
            'expected_goals_per90': float(p['expected_goals_per_90']),
            'average_minutes': sum(mins) / len(mins) if mins else None}


def table(heads, rows, *, cues=None, badges=None):
    """rows: list of rows of (text, background or None)."""
    head = ''.join(f'<th>{html.escape(h)}</th>' for h in heads)
    body = ''
    for i, row in enumerate(rows):
        cells = ''.join(f'<td style="{f"background:{bg};color:" + ("#fff" if bg == "#da265c" else "#000") if bg else ""}">{badges[i] if badges and j == 0 else ""}{html.escape(str(t))}</td>' for j, (t, bg) in enumerate(row))
        attrs = f' data-focus="row{i}" data-cue="{html.escape(cues[i], quote=True)}"' if cues else ''
        body += f'<tr{attrs} style="animation-delay:{.15 + i * .05:.2f}s">{cells}</tr>'
    return f'<table class="{"dense" if len(rows) > 10 else ""}"><tr>{head}</tr>{body}</table>'


def tiles(items):
    return '<div class="tiles">' + ''.join(
        f'<div class="tile" style="animation-delay:{.15 + i * .18:.2f}s"><b>{html.escape(str(v))}</b><span>{html.escape(k)}</span></div>'
        for i, (k, v) in enumerate(items)) + '</div>'


def slide(tag, say, ctx, key, v, row):
    """Return (title, content) for one HTML scene."""
    name = v['name'] if v else ''
    if tag in ('fdr_targets', 'fdr_avoids'):
        ranked = ctx['fixture_ranking']
        selected = ranked[:5] if tag == 'fdr_targets' else list(reversed(ranked[-3:]))
        rows = []
        for i, club in enumerate(selected, 1):
            cells = [(f"{i}. {club['name']}", None)]
            for week in club['weeks']:
                fx = week['fixtures']
                cells.append((' + '.join(f"{f['opponent']} {f['venue']} · {f['fdr_text']}" for f in fx) or 'BLANK',
                              fx[0]['fill'] if len(fx) == 1 else None))
            cells.extend([(f"{club['score']:.1f}", None), (club['reason'], None)])
            rows.append(cells)
        from day2.script_boards import crest
        badges=[crest(ctx, club.get('club_code')) for club in selected]
        content = table(['Rank / club'] + [f'GW{w["gw"]}' for w in selected[0]['weeks']] + ['Score', 'Why'], rows, cues=[club['name'] for club in selected], badges=badges)
        content = content.replace('<table class="">', '<table class="fdr-table">')
        content += '<div class="fdr-guide">Attacking FDR · five-week mean · lower = easier · blank week = 5 · schedule targets, not player guarantees</div>'
        return ('Top five schedules to target' if tag == 'fdr_targets' else 'Three schedules to avoid buying into'), content
    if tag == 'fdr':
        return 'Fixture ticker', table(['Team'] + [f'GW{w}' for w in ctx['weeks']], ctx['ticker'])
    if tag in ('board', 'agenda') and ctx.get('picked'):
        from day2.script_boards import chapter_board
        return ('Today’s selections' if tag == 'agenda' else 'Buy · Sell · Hold'), chapter_board(ctx, closing=True)
    if tag == 'board':
        n = ctx['names']
        rows = [[(n[k][i] if i < len(n[k]) else '', None) for k in ('BUY', 'SELL', 'HOLD')] for i in range(max(map(len, n.values())))]
        return 'Buy · Sell · Hold', table(['BUY', 'SELL', 'HOLD'], rows).replace('<table class=""', '<table class="decision-board"', 1)
    from day2.script_boards import metrics, recent_chart, fixture_chart, forecast_board
    if tag == 'stats':
        return 'Season performance', metrics('Season snapshot', [
            ('points', 'Total FPL points', v['total_points'], 'total points|points tally|points so far|points'),
            ('ownership', 'Selected by', f"{v['ownership']}%", 'owned|ownership|selected'),
            ('price', 'Current price', f"£{v['price']}m", 'price|costs|million|pounds')])
    if tag == 'chart':
        return 'Recent form', recent_chart(row, ctx, v)
    if tag == 'xgdc' and v.get('position') == 'goalkeeper':
        return 'Goalkeeping performance', metrics('Season goalkeeper evidence', [
            ('saves','Total saves',v.get('keeper_saves') if v.get('keeper_saves') is not None else 'N/A','saves'),
            ('cs','Clean sheets',v.get('keeper_cs') if v.get('keeper_cs') is not None else 'N/A','clean sheets'),
            ('gc','Goals conceded',v.get('keeper_gc') if v.get('keeper_gc') is not None else 'N/A','goals conceded')])
    if tag == 'xgdc':
        return 'Underlying statistics', metrics('Season underlying numbers', [
            ('xg', 'Expected goals', v['xg'], 'expected goals|xg'),
            ('xa', 'Expected assists', v['xa'], 'expected assists|xa'),
            ('defcon', 'Defensive contributions / 90', v['defcon90'], 'defensive contribution|defensive contributions|defcon')])
    if tag in ('fixtures', 'xpts'):
        return ("Expected points" if tag == "xpts" else "Fixture difficulty"), fixture_chart(row, ctx, name)
    if tag == 'forecast':
        return 'Projection and comparison', forecast_board(row, ctx, key, v)
    if tag == 'verdict' and v is None:
        return 'Transfer verdict', '<div class="big verdict"><span class="verdict-label">Decision</span></div>'
    if tag == 'verdict':
        from day2.script_boards import verdict_board
        return 'Transfer verdict', verdict_board(key, v)
    if tag == 'section' and ctx.get('picked') and ctx.get('section') in (2,4,6):
        from day2.script_boards import chapter_board
        category={2:'BUY',4:'SELL',6:'HOLD'}[ctx['section']]
        return f'{category} SELECTIONS', chapter_board(ctx, category)
    titles = {'deadline': (f"Gameweek {ctx['gw']}", f"Deadline<br>{ctx['deadline']}"), 'agenda': ('Today', '5 Buys<br>5 Sells<br>5 Holds'),
              'section': ('FPL VORTEX', {2: 'Buys', 4: 'Sells', 6: 'Holds'}.get(ctx['section'], 'FPL VORTEX')),
              'subscribe': ('FPL VORTEX', 'Like · Share<br>Subscribe')}
    title, big = titles[tag]
    if tag == 'agenda':
        n = ctx['names']
        big = f"{len(n['BUY'])} Buys<br>{len(n['SELL'])} Sells<br>{len(n['HOLD'])} Holds"
    return title, f'<div class="big">{big}</div>'


def encode(frames, audio, out, fps, w, h, seconds, *, frame_times=None):
    """frames: paths for the animation; the last one is held."""
    listing = out.with_suffix('.txt')
    times = frame_times if frame_times is not None else [i / fps for i in range(len(frames))]
    if len(times) != len(frames) or not times or times[0] != 0 or times[-1] >= seconds or any(b <= a for a,b in zip(times,times[1:])):
        raise ValueError('Invalid narration frame clock')
    edges = [*times, seconds]
    rows = [f"file '{f.name}'\nduration {edges[i+1]-edges[i]:.8f}" for i, f in enumerate(frames)]
    listing.write_text('\n'.join(rows) + f"\nfile '{frames[-1].name}'\n")
    if (w, h) == (3840, 2160):
        from PIL import Image
        for frame in frames:
            with Image.open(frame) as source:
                if source.size != (w, h):
                    raise ValueError('Final Day 2 frame is not native 3840x2160')
        video_filter = f'fps={fps},setsar=1,format=yuv420p'
    else:
        video_filter = f'fps={fps},scale={w}:{h},setsar=1,format=yuv420p'
    subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-y', '-f', 'concat', '-safe', '1', '-i', str(listing), '-i', str(audio),
                    '-vf', video_filter, '-af', 'aresample=48000,apad', '-t', f'{seconds:.6f}',
                    '-c:v', 'libx264', '-preset', 'fast', '-crf', '18', '-c:a', 'aac', '-ar', '48000', '-ac', '2', str(out)], check=True)
    for f in [*frames, listing]:
        f.unlink()


def script_forecast(master, bootstrap, fixtures, gw, picked):
    """Use the same verified metrics export as automatic Day 2 when available."""
    from day2.master import canonical_view
    from vortex.day1_master_xpts import verify_master_checkout
    metrics = master.with_name('metrics_current')
    if (metrics / 'receipt.json').is_file():
        master = metrics
    try:
        receipt = json.loads((master / 'receipt.json').read_bytes())
        verify_master_checkout(master, receipt)
        with gzip.open(master / 'current-predictions.json.gz', 'rb') as f:
            raw = f.read()
        return canonical_view(raw, receipt, bootstrap, fixtures, gw, picked=picked), receipt
    except (OSError, ValueError) as exc:
        raise Bad(f'Forecast not usable ({exc}). Run the FPL Data forecast, then retry.') from None


def load_data(names, master, design, work):
    from video_studio.canonical_bindings import bind_model
    from video_studio.episode_inputs import fetch
    from video_studio.official_assets import stage_assets
    bootstrap, fixtures = fetch('bootstrap-static/'), fetch('fixtures/')
    event = next((e for e in bootstrap['events'] if e['is_next']), None)
    if not event:
        raise Bad('No upcoming Gameweek in the FPL data.')
    picked = match_all(names, bootstrap['elements'], bootstrap['teams'])
    ids = [p['id'] for g in picked.values() for p in g]
    if len(ids) != len(set(ids)):
        raise Bad('The same player appears twice in BUY/SELL/HOLD.')
    view, receipt = script_forecast(master, bootstrap, fixtures, event['id'], ids)
    forecast = {r['player_id'] for r in view['tables']['player_gameweek']}
    covered = {**bootstrap, 'elements': [p for p in bootstrap['elements'] if p['id'] in forecast]}
    bound = bind_model({'target_gameweek': event['id'], 'scene_routes': []}, covered, fixtures, view, receipt)['next6_xpts']
    rows = {r['player_id']: r for r in bound['rows'] + bound['unranked_rows']}
    clubs = {t['short_name']: t['name'] for t in bootstrap['teams']}
    for row in rows.values():
        for week in row['weeks']:
            for f in week['fixtures']:
                f['name'] = clubs[f['opponent']]
    if len(bound['weeks']) < 6:
        raise Bad('Fewer than six verified Gameweeks in the forecast.')
    done = {e['id'] for e in bootstrap['events'] if e['finished']}
    history = {pid: [h for h in fetch(f'element-summary/{pid}/')['history'] if h['round'] in done] for pid in ids}
    assets = stage_assets([rows[i] for i in ids], bootstrap, work / 'assets',
                          report_teams=[t['id'] for t in bootstrap['teams']])
    # Ticker: each club's own attacking FDR, taken from one of its players' forecast fixtures.
    ticker = []
    for team in sorted(bootstrap['teams'], key=lambda t: t['name']):
        row = next(r for r in rows.values() if r['team_id'] == team['id'] and r['position'] >= 3)
        cells = [(team['short_name'], None)]
        for w in row['weeks'][:6]:
            fx = w['fixtures']
            cells.append((' + '.join(f"{f['opponent']}({f['venue']}) {f['fdr_text']}" for f in fx) or 'Blank',
                          fx[0]['fill'] if len(fx) == 1 else None))
        ticker.append(cells)
    return {'roster': bootstrap, 'fixture_ranking': fixture_ranking(rows, bootstrap['teams']), 'gw': event['id'], 'deadline': event['deadline_time'][:16].replace('T', ' ') + ' UTC', 'weeks': bound['weeks'][:6],
            'ticker': ticker, 'picked': picked, 'rows': rows, 'history': history, 'assets': assets,
            'clubs': {t['id']: t['short_name'] for t in bootstrap['teams']}}


def plan(names, sections, data):
    """Fill every line before any voice or rendering, so errors fail in seconds."""
    display = {k: [player_name(p) for p in v] for k, v in data['picked'].items()}
    common = {'gw': data['gw']}
    for key in ('BUY', 'HOLD', 'SELL'):
        for i, n in enumerate(display[key], 1):
            common[f'{key.lower()}_{i}'] = n
    out = []
    fdr_added = False
    wording_index = 0
    for section in sections:
        scenes = []
        key = GROUPS.get(section['number'])
        for index, block in enumerate(section['blocks']):
            v = row = p = None
            values = dict(common)
            if key:
                p = data['picked'][key][index]
                row = data['rows'][p['id']]
                v = player_values(p, row, data['history'][p['id']], index + 1)
                values.update(v)
                chance = p.get('chance_of_playing_next_round')
                doubt = p.get('status') != 'a' or chance not in (None, 100)
                if doubt and any(x['doubt'] for x in block):
                    block = [x for x in block if x['doubt'] or x['tag'] != 'verdict']
                else:
                    block = [x for x in block if not x['doubt']]
            for line in block:
                if line['tag'] == 'fdr':
                    if not fdr_added:
                        for tag, say in zip(('fdr_targets', 'fdr_avoids'), fixture_commentary(data['fixture_ranking'])):
                            scenes.append({'tag': tag, 'say': say, 'key': None, 'v': None, 'row': None, 'p': None})
                        fdr_added = True
                    continue
                say = polish(fill(line['say'], values), wording_index)
                say = spoken(say, data['roster'])
                if v is not None:
                    say = keeper_narration(line['tag'], say, v)
                scenes.append({'tag': line['tag'], 'say': say, 'key': key, 'v': v, 'row': row, 'p': p})
            wording_index += 1
        if scenes:
            out.append({'number': section['number'], 'scenes': scenes})
    if not fdr_added:
        for tag, say in zip(('fdr_targets', 'fdr_avoids'), fixture_commentary(data['fixture_ranking'])):
            out[0]['scenes'].append({'tag': tag, 'say': say, 'key': None, 'v': None, 'row': None, 'p': None})
    return display, out


def prepare_html_scene(tab, scene, section, data, display, panels, fonts, brand):
    """Use the identical settled-layout gate for preflight and actual rendering."""
    ctx = {**data, 'names': display, 'section': section['number']}
    title, content = slide(scene['tag'], scene['say'], ctx, scene['key'], scene['v'], scene['row'])
    panel = panels[scene['p']['id']] if scene['p'] else ''
    limit = 140 if panel else 180
    say = scene['say']
    caption = say if len(say) <= limit else say[:limit-3].rsplit(' ', 1)[0] + '…'
    tab.set_content(page(title, content, caption, fonts, brand, data['gw'], panel,
                         chapter=CHAPTERS[section['number']]))
    tab.evaluate('document.fonts.ready')
    tab.evaluate('Promise.all(Array.from(document.images, i => i.decode()))')
    check_layout(tab)
    return content


def preflight_html_scenes(tab, sections, data, display, panels, fonts, brand):
    """Check every real selected scene before spending hours on media encoding."""
    count = 0
    index = 0
    for section in sections:
        for scene in section['scenes']:
            index += 1
            if scene['tag'] == 'card':
                continue  # PIL hero frames use their existing separate render checks.
            try:
                prepare_html_scene(tab, scene, section, data, display, panels, fonts, brand)
            except Exception as exc:
                # Log position and tag, never narration or script contents.
                detail = str(exc) if isinstance(exc, ValueError) and str(exc).startswith('Day 2 slide layout failed:') else type(exc).__name__
                raise Bad(f"Scene {index} [{scene['tag']}] preflight failed: {detail}") from None
            count += 1
    print(f'{count} HTML scenes passed layout preflight before video encoding', flush=True)
    return count


def render(display, sections, data, design, root, work, profile):
    from playwright.sync_api import sync_playwright
    from video_studio.episode_video import speech
    from day2.script_hero import draw_script_card
    from video_studio.media_packager import concatenate, probe, duration
    from day2.script_motion import WELCOME, logo_ident
    from day2.script_packager import assemble_script
    from video_studio.narration_settings import narration_contract
    from video_studio.production_preflight import checked_asset
    from day2.script_theme import script_fonts, CARD_PALETTE
    from video_studio.render_contract import render_profile
    from vortex.day1_club_palette import club_colour
    spec = render_profile(profile)
    w, h, fps = spec['width'], spec['height'], spec['fps']
    lock = narration_contract()
    voice = script_voice_settings(lock)
    files = script_fonts()
    fonts = [base64.b64encode(f.read_bytes()).decode() for f in files]
    brand = branding(root)
    panels = {p['id']: player_panel(p, data['rows'][p['id']], data['assets'])
              for group in data['picked'].values() for p in group}
    clips = []
    total = sum(len(s['scenes']) for s in sections)
    done = 0
    # Playwright's sync API owns this thread's event loop, so Ryan runs on another.
    with ThreadPoolExecutor(1) as voices, sync_playwright() as pw:
        browser = pw.chromium.launch()
        tab = browser.new_page(viewport={'width': 1920, 'height': 1080}, device_scale_factor=2 if profile == 'final' else 1)
        # Synthesize the fixture pair first and measure both clips together. No guessed WPM gate.
        fdr_scenes = [s for section in sections for s in section['scenes'] if s['tag'].startswith('fdr_')]
        fdr_audio = {}
        if fdr_scenes:
            for compact in (False, True):
                lines = fixture_commentary(data['fixture_ranking'], compact=compact)
                for i, (scene, say) in enumerate(zip(fdr_scenes, lines)):
                    scene['say'] = say
                    audio = work / f'fixture-{i}.mp3'
                    cues = voices.submit(asyncio.run, speech(say, voice, audio)).result()
                    fdr_audio[scene['tag']] = (audio, cues)
                # Include the last encoded frame, not only the fractional audio duration.
                fdr_seconds = sum(ceil((duration(probe(p)) + .3) * fps) / fps for p, _ in fdr_audio.values())
                if fdr_seconds <= 40:
                    break
            else:
                raise Bad('Fixture commentary exceeds 40 seconds; no video uploaded.')
            print(f'Five targets / three avoids narration: {fdr_seconds:.2f}s (maximum 40s)', flush=True)
        preflight_html_scenes(tab, sections, data, display, panels, fonts, brand)
        welcome_audio = work / 'welcome.mp3'
        voices.submit(asyncio.run, speech(WELCOME, voice, welcome_audio)).result()
        opening_ident = logo_ident(root, work, 'welcome', w, h, fps, narration=welcome_audio)
        transition_ident = logo_ident(root, work, 'bridge', w, h, fps)
        for section in sections:
            parts = []
            for scene in section['scenes']:
                stem = work / f'line-{done:03d}'
                audio = stem.with_suffix('.mp3')
                if scene['tag'] in fdr_audio:
                    audio, word_cues = fdr_audio[scene['tag']]
                else:
                    word_cues = voices.submit(asyncio.run, speech(scene['say'], voice, audio)).result()
                seconds = duration(probe(audio)) + .3
                frames = []
                frame_times = None
                if scene['tag'] == 'card':
                    row, p = scene['row'], scene['p']
                    row = {**row, 'name': player_name(p)}
                    asset = data['assets']['players'][p['id']]
                    for i in range(int(min(4, seconds) * fps)):
                        image = draw_script_card(
                            row, profile=profile, portrait=checked_asset(asset['portrait']), crest=checked_asset(asset['crest']),
                            logo=root / '1.png', opponent_crests={k: checked_asset(v) for k, v in data['assets']['crests'].items()},
                            name_font=files[0], body_font=files[1], club_color=club_colour(data['clubs'][row['team_id']]),
                            club_abbreviation=data['clubs'][row['team_id']], elapsed=(i + 1) / fps + max(0, 4 - seconds),
                            observed=observed(p, data['history'][p['id']]), bar_start=1., bar_duration=1.5,
                            heatmap_start=2., heatmap_duration=1.5, fill_portrait=True, text_scale=1.13, xpts_decimals=1, palette=CARD_PALETTE)
                        frames.append(Path(f'{stem}-{i:04d}.png'))
                        brand_card(image, root, f"{scene['key']} / PLAYER ANALYSIS", data['gw'], files[0]).save(frames[-1])
                else:
                    content = prepare_html_scene(tab, scene, section, data, display, panels, fonts, brand)
                    from day2.script_boards import narration_focus, frame_clock, apply_focus
                    events = narration_focus(content, word_cues)
                    frame_times = frame_clock(seconds, fps, events)
                    for i, elapsed in enumerate(frame_times):
                        tab.evaluate('t=>document.getAnimations().forEach(a=>{a.pause();a.currentTime=t})', 1000 * elapsed)
                        apply_focus(tab, events, elapsed)
                        frames.append(Path(f'{stem}-{i:04d}.png'))
                        tab.screenshot(path=str(frames[-1]))
                part = stem.with_suffix('.mp4')
                encode(frames, audio, part, fps, w, h, seconds, frame_times=frame_times)
                parts.append(part)
                done += 1
                print(f'Scene {done}/{total} done', flush=True)
            clip = work / f'section-{section["number"]}.mp4'
            concatenate(parts, clip, fps)
            clips.append(clip)
        browser.close()
    result = work / 'video.mp4'
    report = assemble_script(root, clips, result, opening=opening_ident, transition=transition_ident,
                             font=files[0], w=w, h=h, fps=fps,
                             chapters=[CHAPTERS[s['number']] for s in sections])
    print(f"Video ready: {report['duration_seconds'] / 60:.1f} minutes", flush=True)
    return result


def upload(path, gw):
    """Private YouTube upload; the repo is public, so no video goes to Actions artifacts."""
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build
    from googleapiclient.http import MediaFileUpload
    from day2.youtube import _confirm_private
    env = os.environ
    creds = Credentials(None, refresh_token=env['YOUTUBE_OAUTH_REFRESH_TOKEN'], token_uri='https://oauth2.googleapis.com/token',
                        client_id=env['YOUTUBE_OAUTH_CLIENT_ID'], client_secret=env['YOUTUBE_OAUTH_CLIENT_SECRET'])
    youtube = build('youtube', 'v3', credentials=creds, cache_discovery=False)
    mine = youtube.channels().list(part='id', mine=True).execute().get('items', [])
    if [c['id'] for c in mine] != [env['YOUTUBE_CHANNEL_ID']]:
        raise Bad('YouTube login does not match YOUTUBE_CHANNEL_ID. Nothing uploaded.')
    title = f'FPL GW{gw}: Who to Buy, Sell and Hold | FPL VORTEX'
    run_tag = 'fplv-day2-run-' + env['GITHUB_RUN_ID']
    request = youtube.videos().insert(
        part='snippet,status',
        notifySubscribers=False,
        body={'snippet': {'title': title, 'categoryId': '17', 'tags': [run_tag]},
              'status': {'privacyStatus': 'private', 'selfDeclaredMadeForKids': False, 'containsSyntheticMedia': True}},
        media_body=MediaFileUpload(str(path), chunksize=8 * 1024 * 1024, resumable=True))
    response = None
    while response is None:
        response = request.next_chunk(num_retries=3)[1]
    if not response.get('id'):
        raise Bad('YouTube did not return a video identity; Private delivery unverified.')
    _confirm_private(youtube, response['id'], channel_id=env['YOUTUBE_CHANNEL_ID'],
                     run_tag=run_tag, expected_title=title)
    if env.get('GITHUB_STEP_SUMMARY'):
        with open(env['GITHUB_STEP_SUMMARY'], 'a') as summary:
            summary.write('### Day 2 script delivery\n- Private video, channel, title and run identity verified through the YouTube API.\n')
    print('Uploaded and verified as PRIVATE. Check it in YouTube Studio.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('master', 'design', 'work', 'root'):
        parser.add_argument('--' + name, type=Path, required=True)
    parser.add_argument('--script-file', type=Path, help='Validated private script staged by day2.saved_script')
    args = parser.parse_args()
    try:
        event = json.loads(Path(os.environ['GITHUB_EVENT_PATH']).read_bytes())['inputs']
        text = args.script_file.read_text(encoding='utf-8') if args.script_file else event['paste']
        names, sections = parse(text)
        args.work.mkdir(parents=True)
        data = load_data(names, args.master, args.design, args.work)
        display, ready = plan(names, sections, data)
        print('Script, names and data checked.', flush=True)
        video = render(display, ready, data, args.design, args.root, args.work, event.get('render_profile') or 'draft')
        upload(video, data['gw'])
    except Bad as exc:
        sys.exit(str(exc))


if __name__ == '__main__':
    main()
