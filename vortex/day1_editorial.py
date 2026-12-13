"""Evidence-led Day 1 review speech, measured pacing and word-timed captions.

No player/club/fixture/price, manager, or gameweek is baked into the template.
The previous completed GW squad is not proof of an editable pre-deadline squad.
"""
from __future__ import annotations

from collections import Counter
from copy import deepcopy
from datetime import datetime
import math
import os
import re
from typing import Any


from day3.wcfh_delivery import INTRO_PROFILE, PROFILE
from .day1_publish_contract import FORECAST_DISCLOSURE

BANNED_STOCK = (
    'elite upside', 'tactical blueprint', 'midfield matrix',
    'ultimate asset', 'optimal long-term play', 'must-buy',
)
STAGE_DIRECTION = re.compile(r'\[(?:\d{1,2}:\d{2}|visual|narration|scene|pause|cut|camera)[^\]]*\]', re.I)
PLACEHOLDER = re.compile(r'\[(?:PLAYER|PRICE|RISK|STAT|OUTGOING|TEAM|FIXTURE)[^\]]*\]|\{\{[^{}]+\}\}', re.I)
WORD = re.compile(r"\b[\w’'-]+\b", re.UNICODE)


def _num(v: Any) -> float | None:
    if v is None or isinstance(v, bool):
        return None
    try:
        n = float(v)
        return n if math.isfinite(n) else None
    except (ValueError, TypeError):
        return None


def _integer(v: Any) -> int | None:
    n = _num(v)
    return int(n) if n is not None else None


def _phrase_join(parts: list[str]) -> str:
    if not parts:
        return ''
    if len(parts) == 1:
        return parts[0]
    return ', '.join(parts[:-1]) + ' and ' + parts[-1]


def _fixture(p: dict[str, Any], next_gw: int) -> str:
    fx = p.get('next_fixture') or {}
    if _integer(fx.get('gw')) != next_gw or not fx.get('opp_name'):
        return ''
    return str(fx['opp_name']) + (' at home' if fx.get('is_home') is True else ' away' if fx.get('is_home') is False else '')


def _return(p: dict[str, Any], c: dict[str, Any]) -> str:
    s = c.get('stats') or {}
    facts: list[str] = []
    for key, singular, plural in (
        ('goals_scored', 'a goal', 'goals'),
        ('assists', 'an assist', 'assists'),
    ):
        n = _integer(s.get(key))
        if n is not None and n > 0:
            facts.append(singular if n == 1 else f'{n} {plural}')
    if p.get('pos') in {'GK', 'DEF'} and _num(s.get('clean_sheets')) and _num(s['clean_sheets']) > 0:
        facts.append('a clean sheet')
    if p.get('pos') == 'GK' and (_num(s.get('saves')) or 0) >= 3:
        facts.append(f"{_integer(s['saves'])} saves")
    dc = (c.get('point_breakdown') or {}).get('defensive_contribution')
    if _num(dc) and _num(dc) > 0:
        facts.append('awarded defensive-contribution points')
    return _phrase_join(facts[:2])


def _model(p: dict[str, Any]) -> tuple[float | None, float | None]:
    m = p.get('model_projection') or {}
    xpts = _num(m.get('next_gw_xpts'))
    xmins = _num(m.get('expected_minutes_next_gw'))
    return (xpts if xpts is not None and xpts > 0 else None,
            xmins if xmins is not None and 0 < xmins <= 90 else None)


class _Variety:
    """Choose the least-used wording so no stock sentence is spoken more than twice.

    Options that embed a player's name or number are naturally unique; the
    counter matters for the shared, name-free sentences. Selection is
    deterministic (rotated by ``seed``), so a rerun with the same data is stable.
    """

    def __init__(self) -> None:
        self.used: Counter[str] = Counter()

    def __call__(self, options: list[str], seed: int = 0) -> str:
        options = [o for o in options if o]
        best = min(range(len(options)),
                   key=lambda i: (self.used[options[i]], (i - seed) % len(options)))
        self.used[options[best]] += 1
        return options[best]


def _fixture_run(ctx: dict[str, Any]) -> str:
    """easy / mixed / demanding from three verified official FDR values, else ''."""
    runs = ctx.get('next_three') or []
    values = [_num(r.get('fdr')) for r in runs[:3]]
    if len(values) != 3 or any(v is None for v in values):
        return ''
    average = sum(values) / 3
    return 'encouraging' if average <= 2.5 else 'demanding' if average >= 3.5 else 'mixed'


def _player_script(p: dict[str, Any], ctx: dict[str, Any], idx: int, *, bench: bool,
                   next_gw: int, pick: _Variety | None = None) -> str:
    pick = pick or _Variety()
    name = str(ctx.get('full_name') or p.get('name') or '').strip()
    if not name:
        raise ValueError('A reviewed player has no verified spoken identity')
    state = str(p.get('review_state') or 'UNKNOWN').upper()
    s = ctx.get('stats') or {}
    points, minutes = _integer(s.get('total_points')), _integer(s.get('minutes'))
    played = state == 'FINAL' and minutes is not None and minutes > 0
    live = state in ('LIVE', 'PARTIAL') and minutes is not None and minutes > 0
    reason = _return(p, ctx) if played else ''
    fx = _fixture(p, next_gw)
    xpts, xmins = _model(p)
    official_status = str(ctx.get('status') or '').lower()
    lines: list[str] = []
    pts_word = 'point' if points == 1 else 'points'
    if played and points is not None:
        lines.append(pick([
            f'{name} finished on {points} {pts_word}.',
            f'For {name}, the return was {points} {pts_word}.',
            f'{name} came away with {points} {pts_word}.',
            f'{name}: {points} {pts_word} from the recorded match.',
            f'{name} ended the week on {points} {pts_word}.',
            f'The week brought {name} {points} {pts_word}.',
            f'{name} collected {points} {pts_word}.',
            f'That left {name} with {points} {pts_word}.',
        ], idx))
        if reason:
            lines.append(pick([
                f'That included {reason}.', f'The difference was {reason}.',
                f'The points came from {reason}.', f'Most of it came from {reason}.',
            ], idx))
        elif minutes is not None and minutes < 65:
            lines.append(pick([
                f'Only {minutes} minutes were recorded; the role matters more than this score.',
                f'With {minutes} minutes on the pitch, the score says little about the role.',
                f'{minutes} minutes is a small sample, so read the score carefully.',
            ], idx))
        bonus = _integer(s.get('bonus'))
        if bonus and bonus > 0:
            lines.append(pick(
                ['A bonus point helped.', 'One bonus point added to it.',
                 'There was a bonus point on top.', 'A single bonus point was part of it.',
                 'Bonus supplied one more point.'] if bonus == 1 else
                [f'Bonus added {bonus} points on top.', f'{bonus} bonus points helped.',
                 f'There were {bonus} bonus points on top.'], idx))
    elif live:
        got = f'{points} {pts_word} so far' if points is not None else 'a return so far'
        lines.append(pick([
            f'{name} has {got}, with the match still to finish.',
            f'{name} is on {got}; the match is still going.',
            f'For {name}, it is {got} and the match is not over.',
        ], idx))
    elif state == 'FINAL' and minutes == 0:
        lines.append(pick([
            f'{name} did not feature in the completed match.',
            f'{name} stayed out of the completed match.',
            f'There were no minutes for {name} in the completed match.',
        ], idx))
    else:
        lines.append(f"{name}'s final return is not verified yet.")

    recent = ctx.get('last_three') or {}
    total3 = _integer(recent.get('total_points')) if recent.get('complete') else None
    role: str = ''
    if official_status and official_status != 'a':
        role = pick([
            'An official availability flag is active; check the latest team news first.',
            'The official status is flagged, so team news comes first.',
            'There is an official availability flag here; confirm the latest update before relying on the role.',
            'Availability is flagged officially, which makes the next team news important.',
        ], idx)
    elif played and minutes is not None and minutes < 65:
        role = pick([
            'Short playing time could make the next start risky, even with a good fixture.',
            'A short appearance makes the next selection harder to trust.',
            'Limited minutes leave the next start in question.',
            'Check the team sheet before counting on a repeat of this role.',
            'The minutes were limited, which keeps the role uncertain.',
            'A short shift is a reason for caution, whatever the fixture.',
        ], idx)
    elif xmins is not None and xmins < 65:
        role = pick([
            f'The Vortex minutes estimate is {round(xmins)}, so the selection risk needs attention.',
            f'Vortex expects around {round(xmins)} minutes, which keeps selection in doubt.',
            f'A {round(xmins)}-minute estimate from Vortex makes the role the main question.',
        ], idx)
    elif bench:
        role = pick([
            'For the bench, dependable minutes are more useful than one surprise return.',
            'A reserve is only useful cover if the starting place behind him is secure.',
            'Bench depth is the protection here, provided the role is genuinely secure.',
            'Cover from the bench matters most in the week an absence appears.',
            'A bench place earns its value through likely minutes, not one good score.',
            'The question for a reserve is how quickly he would be needed.',
        ], idx)
    elif idx % 2 == 0 or total3 is None:
        role = pick([
            'Recorded minutes are encouraging; they do not guarantee another start.',
            'The next decision still depends on team selection, not just the last score.',
            'There is some playing-time evidence, but the role could still change.',
            'A good return matters less if the next ninety minutes are uncertain.',
            'Starting security is the useful question heading into the next fixture.',
            'A full appearance is evidence, not a promise of the next one.',
            'The next team sheet will tell us more than the previous points.',
            'Selection, more than the last score, drives the next decision.',
            'A run of starts matters more than any single match.',
            'The role is the thing to protect, and the score is only part of it.',
        ], idx)
    if role:
        lines.append(role)
    if total3 is not None and (idx % 2 == 1 or not role):
        pw3 = 'point' if total3 == 1 else 'points'
        lines.append(pick([
            f'Across the last three Gameweeks, that makes {total3} {pw3}.',
            f'The last three Gameweeks add up to {total3} {pw3}.',
            f'That is {total3} {pw3} over three Gameweeks.',
            f'Over the last three Gameweeks, the total is {total3} {pw3}.',
            f'The three-week return stands at {total3} {pw3}.',
            f'The three-week total is {total3} {pw3}.',
        ], idx))

    if fx:
        lines.append(pick([
            f'Next is {fx}.', f'They face {fx} next.', f'The next fixture is {fx}.',
            f'Coming up, {fx}.', f'The schedule sends them {fx}.',
        ], idx))
        run = _fixture_run(ctx)
        if run and idx % 3 != 1:
            lines.append(pick([
                f'The run of three fixtures looks {run}.',
                f'After that, the fixture run looks {run}.',
                f'The three-match outlook is {run}.',
                f'Looking a little further, the schedule reads as {run}.',
                f'Beyond that fixture, the next three games look {run}.',
                f'The upcoming three-game stretch looks {run} on paper.',
                f'On paper, the next three fixtures are {run}.',
                f'The short-term schedule is {run}, according to the official ratings.',
            ], idx))
    else:
        lines.append(pick([
            'There is no verified next fixture to plan around.',
            'The next opponent is unconfirmed in the available data.',
            'The schedule is not verified, so leave that comparison open.',
            'We cannot use a fixture that is missing from the current snapshot.',
            'Without a confirmed next fixture, the selection risk comes first.',
        ], idx))
    price, owned = _num(ctx.get('current_price')), _num(p.get('ownership'))
    if idx % 3 == 2 and price and price > 0 and owned is not None and owned > 0:
        lines.append(pick([
            f'{name} costs {price:.1f} million and is owned by {owned:.1f} percent of managers.',
            f'{owned:.1f} percent of managers own {name}, who costs {price:.1f} million.',
            f'At {price:.1f} million, {name} sits in {owned:.1f} percent of squads.',
            f'{name} is priced at {price:.1f} million, with {owned:.1f} percent ownership.',
        ], idx))
    if xpts is not None and idx % 3 == 1:
        lines.append(pick([
            f'Vortex estimates {xpts:.1f} expected points, not a guaranteed result.',
            f'The Vortex forecast is {xpts:.1f} points, with uncertainty.',
            f'At {xpts:.1f} projected points, the model only suggests a possibility.',
            f'Vortex has {xpts:.1f} expected points; the actual return can differ.',
            f'That {xpts:.1f}-point forecast depends on the minutes assumption.',
        ], idx))
    return ' '.join(lines)


_NUMBER_WORDS = {2: 'Two', 3: 'Three', 4: 'Four', 5: 'Five', 6: 'Six'}


def _squad_data_note(roster: list[dict[str, Any]], context: dict[int, dict[str, Any]]) -> str:
    """Squad-level facts from verified fields only; each sentence is omitted when its data is missing."""
    parts: list[str] = []
    owned = [(float(o), str(context[int(p['id'])].get('full_name') or p.get('name') or ''))
             for p in roster if (o := _num(p.get('ownership'))) is not None and o > 0]
    if len(owned) >= 10:
        hi, lo = max(owned), min(owned)
        if hi[1] and lo[1] and hi[1] != lo[1] and hi[0] - lo[0] >= 5:
            parts.append(f'{hi[1]} is the most widely owned player here at {hi[0]:.1f} percent, '
                         f'while {lo[1]} is the sharpest differential at {lo[0]:.1f} percent.')
    clubs = Counter(str(context[int(p['id'])].get('club') or '') for p in roster)
    clubs.pop('', None)
    if clubs:
        club, count = max(clubs.items(), key=lambda kv: (kv[1], kv[0]))
        if count >= 2 and count in _NUMBER_WORDS:
            parts.append(f'{_NUMBER_WORDS[count]} of the fifteen come from {club}, '
                         'so one result can move several returns at once.')
    priced = [(float(c), str(context[int(p['id'])].get('full_name') or ''))
              for p in roster if (c := _num(context[int(p['id'])].get('current_price'))) is not None and c > 0]
    if priced and max(priced)[1]:
        top = max(priced)
        parts.append(f'The most expensive pick is {top[1]} at {top[0]:.1f} million, so that place carries the most weight.')
    return ' '.join(parts)


def _candidate_data(official_players: list[dict[str, Any]], model_rows: dict[int, Any], roster: list[dict[str, Any]]) -> list[dict[str, Any]]:
    owned = {int(p['id']) for p in roster}
    counts = Counter(int(p['team_id']) for p in roster if p.get('team_id') is not None)
    ranked: list[dict[str, Any]] = []
    for p in official_players:
        pid = _integer(p.get('id'))
        club = _integer(p.get('team'))
        if pid is None or pid in owned or club is None or counts[club] >= 3 or str(p.get('status')) != 'a':
            continue
        projection = model_rows.get(pid)
        if projection is None:
            continue
        if hasattr(projection, 'to_dict'):
            projection = projection.to_dict()
        if not isinstance(projection, dict):
            continue
        xp, mins = _num(projection.get('next_gw_xpts')), _num(projection.get('expected_minutes_next_gw'))
        cost = _num(p.get('now_cost'))
        if xp is None or xp <= 0 or mins is None or mins < 60 or cost is None or cost <= 0:
            continue
        if not p.get('web_name') or p.get('element_type') not in (1, 2, 3, 4):
            continue
        ranked.append(dict(id=pid, name=str(p['web_name']), club_id=club, position=p['element_type'],
                           price=cost / 10, xpts=xp, xmins=mins))
    return sorted(ranked, key=lambda x: (-x['xpts'], -x['xmins'], x['price'], x['id']))



def _compact_player_script(p: dict[str, Any], ctx: dict[str, Any], *,
                           next_gw: int, spotlight: bool = True,
                           pick: _Variety | None = None, variation: int = 0) -> str:
    """Write a short spoken beat with natural phrasing and verified match state.

    Every player remains in the existing reveal order. A shared deterministic
    phrase selector varies sentence shape without introducing random scripts.
    Only evidence-ranked spotlights receive a second decision-focused beat.
    """
    pick = pick or _Variety()
    name = str(ctx.get('full_name') or p.get('name') or '').strip()
    if not name:
        raise ValueError('A reviewed player has no verified spoken identity')
    state = str(p.get('review_state') or 'UNKNOWN').upper()
    stats = ctx.get('stats') or {}
    points = _integer(stats.get('total_points'))
    minutes = _integer(stats.get('minutes'))
    unit = 'point' if points == 1 else 'points'
    if state == 'FINAL' and minutes is not None and minutes > 0 and points is not None:
        first = pick([
            f'{name} finished the week with {points} {unit}.',
            f'{name} brought in {points} {unit} last week.',
            f'We got {points} {unit} from {name}.',
            f'{points} {unit} for {name} over the Gameweek.',
            f'{name} came away with {points} {unit} in the end.',
            f'That leaves {name} on {points} {unit} for the week.',
            f'The final return from {name} was {points} {unit}.',
        ], variation)
    elif state in ('LIVE', 'PARTIAL') and minutes is not None and minutes > 0 and points is not None:
        first = pick([
            f'{name} is on {points} {unit} so far, but that match is not finished.',
            f'There are {points} {unit} on the board for {name}; we still need the final whistle.',
            f'{name} has brought in {points} {unit} so far. That score can still change.',
        ], variation)
    elif state == 'FINAL' and minutes == 0:
        first = pick([
            f'{name} did not get on the pitch in the completed match.',
            f'No minutes for {name} this time.',
            f'{name} was unused in the completed fixture.',
        ], variation)
    else:
        first = f"{name}'s final return is not verified yet."

    # The cards already carry price, fixtures and stats; narration should sound
    # like a presenter, not a repeated reading of the same data fields.
    if not spotlight:
        return first
    flagged = str(ctx.get('status') or '').lower() not in ('', 'a')
    next_fixture = _fixture(p, next_gw)
    if flagged:
        second = pick([
            f'The official flag is the concern with {name}; I would wait for team news before making a call.',
            f'For {name}, availability comes first. Let us see what the next team update brings.',
            f'Team news matters here. I would not make a move on {name} until that flag is clearer.',
        ], variation + 1)
    elif next_fixture:
        second = pick([
            f'Next up, {name} faces {next_fixture}.',
            f'And the next test for {name} is {next_fixture}.',
            f'Looking ahead, it is {next_fixture} for {name}.',
        ], variation + 1)
    else:
        second = f'There is no verified next fixture for {name}, so leave that comparison open.'
    return first + ' ' + second



def _decision_spotlight_ids(roster: list[dict[str, Any]],
                            context: dict[int, dict[str, Any]],
                            *, count: int = 4) -> set[int]:
    """Choose a few important cards from observed FPL facts and existing VORTEX maths.

    This is an editorial sort, not a new xPts/odds formula. Actual FPL flags
    and unusually short final-match minutes come first. Then use only the
    VORTEX model projection already attached to the player's verified record.
    No player names, price targets or fixed Gameweek are encoded here.
    """
    ranked: list[tuple[tuple[float, ...], int]] = []
    for index, player in enumerate(roster):
        pid = int(player['id'])
        ctx = context[pid]
        state = str(player.get('review_state') or '').upper()
        official_status = str(ctx.get('status') or 'a').lower()
        flagged = official_status not in ('', 'a')
        minutes = _integer((ctx.get('stats') or {}).get('minutes'))
        limited_minutes = state == 'FINAL' and minutes is not None and minutes < 65
        xpts, _ = _model(player)
        # Lexicographic selection protects availability before model upside.
        priority = (float(flagged), float(limited_minutes),
                    float(xpts is not None), xpts if xpts is not None else -1.0,
                    -float(index))
        ranked.append((priority, pid))
    ranked.sort(reverse=True)
    return {pid for _, pid in ranked[:count]}


def _spotlight_commentary(player: dict[str, Any], ctx: dict[str, Any]) -> str:
    """Add one conversational, source-backed reason to watch a featured player."""
    name = str(ctx.get('full_name') or player.get('name') or '').strip()
    minutes = _integer((ctx.get('stats') or {}).get('minutes'))
    status = str(ctx.get('status') or 'a').lower()
    xpts, xmins = _model(player)
    clauses: list[str] = []
    if status not in ('', 'a'):
        clauses.append(
            f'With {name}, the first question is whether he is available to start. '
            'I would wait for the official team news before making that call.'
        )
    elif (str(player.get('review_state') or '').upper() == 'FINAL'
          and minutes is not None and minutes < 65):
        clauses.append(
            f'The {minutes} minutes are worth watching. That is not yet the secure '
            f'role we would want from {name} every week.'
        )
    if xpts is not None and xmins is not None:
        clauses.append(
            f'Our existing Vortex model has {name} at around {round(xmins)} minutes and '
            f'{xpts:.1f} expected points. Useful evidence, but still a forecast.'
        )
    elif xpts is not None:
        clauses.append(
            f'Our existing Vortex model has {name} at {xpts:.1f} expected points. '
            'We do not have a verified minutes estimate alongside it.'
        )
    elif not clauses:
        clauses.append(
            f'We have not got a verified model comparison for {name}, so there is '
            'not enough evidence to recommend a move.'
        )
    return ' '.join(clauses)


def build_editorial_review(
    original: list[dict[str, Any]], starters: list[dict[str, Any]],
    bench: list[dict[str, Any]], context: dict[int, dict[str, Any]], *,
    review_gw: int, next_gw: int, review_status: str,
    official_players: list[dict[str, Any]] | None = None,
    model_rows: dict[int, Any] | None = None,
    target_seconds: int = 480,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Generate the complete review afresh from this run's evidence only.

    Most recent review picks are explicitly NOT a verified current transfer state.
    No free-transfer, bank or hit arithmetic is manufactured.
    """
    if not (1 <= review_gw < next_gw <= 38):
        raise ValueError('Review and upcoming Gameweeks are inconsistent')
    compact = os.environ.get('VORTEX_DAY1_COMPACT', '').strip() == '1'
    if compact:
        # Runtime is controlled by the EXISTING Day 1 workflow; never freeze the
        # narration to the old 240-second mini-cut when a longer episode is desired.
        target_seconds = int(os.environ.get('VORTEX_DAY1_VIDEO_TARGET_SECONDS', '330'))
    if not 180 <= target_seconds <= 900:
        raise ValueError('Review duration target outside supported bounds')
    roster = starters + bench
    ids = [int(p['id']) for p in roster]
    if len(roster) != 15 or len(set(ids)) != 15 or set(ids) != set(context):
        raise ValueError('Only a verified fifteen-player review can be narrated as a squad review')
    scripts = deepcopy(original)
    index = {s['id']: s for s in scripts}
    expected = [s for s in scripts if s.get('player_id') is not None]
    if [int(s['player_id']) for s in expected] != ids:
        raise ValueError('Narration/visual player ordering differs from the verified review')
    provisional = review_status.upper() not in ('FINAL', 'COMPLETE')
    pick = _Variety()
    spotlight_ids = _decision_spotlight_ids(roster, context) if compact else set()
    for i, p in enumerate(roster):
        segment = index[f"player_{p['id']}"]
        segment['text'] = (
            _compact_player_script(
                p, context[int(p['id'])], next_gw=next_gw,
                spotlight=int(p['id']) in spotlight_ids,
                pick=pick, variation=i,
            )
            if compact else
            _player_script(p, context[int(p['id'])], i, bench=i >= len(starters),
                           next_gw=next_gw, pick=pick)
        )
        if compact and int(p['id']) in spotlight_ids:
            segment['text'] += ' ' + _spotlight_commentary(p, context[int(p['id'])])
        segment['spotlight'] = int(p['id']) in spotlight_ids
        segment['editorial_source'] = ['official review picks', 'official live player statistics', 'official bootstrap', 'official fixtures']
        if p.get('model_projection'):
            segment['editorial_source'].append('Vortex projected next-GW model, estimate only')
    # Reuse the verified formation/points line the review already built, when present.
    lead = str(index['headline'].get('text') or '').strip()
    if not re.match(r"(?i)(?:let's review )?gameweek \d+", lead):
        lead = ''
    opener = ((lead + ' The points count, but our next decision needs a closer look. ') if lead else
              f'Gameweek {review_gw}: the points count, but our next decision needs a closer look. ')
    opener += 'Minutes, availability and bench cover matter more than a single result.'
    if compact:
        flagged_count = sum(
            str(context[int(p['id'])].get('status') or 'a').lower() not in ('', 'a')
            for p in starters
        )
        if flagged_count:
            subject = ('starter carries an official availability flag'
                       if flagged_count == 1
                       else 'starters carry official availability flags')
            opener = (
                f'Gameweek {review_gw} review. Right, let us start with the team news. '
                f'{flagged_count} {subject}, so the bench could be important this week. '
                'Before we move anyone, let us see how much cover we already have.'
            )
        else:
            opener = (
                f'Gameweek {review_gw} review. Right, one quiet return does not '
                'mean we need to rush into a transfer. Let us look at the minutes, the '
                'team news and the fixtures before making that call.'
            )
    index['headline']['text'] = opener
    if 'bench_intro' in index:
        index['bench_intro']['text'] = 'Now the bench. Can these players really cover an absence?'
    if 'metrics_intro' in index:
        index['metrics_intro']['text'] = 'Beyond the points, what did captaincy and bench cover actually tell us?'
    if 'review_close' in index:
        index['review_close']['text'] = (
            'These are review picks, not a verified future squad. '
            'A personal transfer still needs current bank, selling prices, free transfers and availability.'
            + (' One match was still unfinished when this was recorded, so a few returns may still move.'
               if provisional else '')
        )
    # Review-specific narration has a dedicated full-data-board phase after the
    # player card sequence; these scenes never claim a current live editable XI.
    frame = [p for p in starters if context[int(p['id'])].get('status') not in ('', 'a')]
    short_minutes = [p for p in starters if _integer((context[int(p['id'])].get('stats') or {}).get('minutes')) is not None
                     and _integer((context[int(p['id'])].get('stats') or {}).get('minutes')) < 65
                     and str(p.get('review_state')) == 'FINAL']
    note = ''
    if frame:
        note = (
            f"We have {len(frame)} starter{'s' if len(frame) != 1 else ''} carrying an official "
            "availability flag. That is where I would start, because the bench may have a part to play."
        )
    elif short_minutes:
        note = (
            f"{len(short_minutes)} starter{'s' if len(short_minutes) != 1 else ''} played fewer than "
            "sixty-five minutes. It is not an automatic sell, but I would want to understand the role."
        )
    else:
        note = (
            "There is no need to rip up the starting eleven after one quiet Gameweek. "
            "Let us check the minutes and the bench before reaching for a transfer."
        )
    insert = [
        {'id':'editorial_squad_context',
         'text':note + ' The squad structure matters more than a surprising bench return.'},
    ]
    squad_data = _squad_data_note(roster, context)
    if squad_data:
        insert.append({'id':'editorial_squad_data','text':squad_data,
                       'editorial_source':['official ownership','official prices','official team data']})
    # One prospective comparison is sufficient for an evidence-led discussion.
    # It is intentionally NOT a personalized transfer: the current bank/selling
    # prices and next-GW editable squad are not verified by historical picks.
    cands = _candidate_data(official_players or [], model_rows or {}, roster)
    if cands:
        lead = cands[0]
        eligible_owned = [p for p in roster if p['pos'] == {1:'GK', 2:'DEF', 3:'MID', 4:'FWD'}[lead['position']]]
        comparison = None
        for p in eligible_owned:
            xp, _ = _model(p)
            if xp is not None and (comparison is None or xp < comparison[0]):
                comparison = (xp, p)
        candidate_text = (
            f"For a model-backed alternative, {lead['name']} is worth comparing at {lead['price']:.1f} million. "
            f"Vortex estimates {lead['xpts']:.1f} points and roughly {round(lead['xmins'])} minutes. "
            'These are estimates, not assurances of selection. '
        )
        if comparison:
            candidate_text += (
                f"The last confirmed squad has {comparison[1]['name']} at {comparison[0]:.1f} "
                'projected points. Check affordability and likely minutes before deciding.'
            )
        else:
            candidate_text += 'Without a verified direct comparison, waiting remains an option.'
        insert.append({'id':'editorial_comparison','text':candidate_text,
                       'editorial_source':['current official FPL bootstrap','dated Vortex xPts/xMinutes model']})
    insert.extend([
        {'id':'editorial_defence','text':(
            'For defenders, check likely starts, clean-sheet chances, attacking involvement '
            'and verified defensive contributions. Defensive action totals are not awarded '
            'FPL points. Rotation can still spoil a good fixture.')},
        {'id':'editorial_routes','text':(
            'There are three routes. Hold a transfer if you can field eleven reliable starters. '
            'Use one move to repair a real weakness. A hit needs to improve several '
            'upcoming lineups enough to justify its cost.')},
        {'id':'editorial_tradeoff','text':(
            'A friendly fixture alone is not enough if the move weakens your bench. '
            'Compare minutes and genuine alternatives. Price changes and ownership '
            'do not guarantee returns.')},
        {'id':'editorial_verdict','text':(
            'The verdict depends on current team news and your actual squad. '
            'Protect reliable starters. If the team works, waiting can be sensible. '
            'Expected points are forecasts, not guaranteed returns. '
            'Thanks for watching FPL Vortex; see you next Gameweek.')},
    ])
    # Review close is followed by extra editorial beats on the same review
    # scoreboard, never inserted into the 15-player animation sequence.
    if compact:
        short_text = {
            'editorial_defence': (
                'At the back, starts come first. Then we look at clean-sheet potential, '
                'attacking threat and the official defensive-contribution threshold.'
            ),
            'editorial_routes': (
                'Three routes here: roll if the eleven and bench look sound, use a free transfer '
                'to fix a genuine minutes or availability problem, or take a hit only when the '
                'likely gain is worth four points. There is no need to move just because a fixture looks good.'
            ),
            'editorial_tradeoff': (
                'It comes down to a secure starter versus a little more upside. The Vortex '
                'forecast helps us compare them, but it cannot see your exact bank or every '
                'detail of your squad. Check those before you make the move.'
            ),
            'editorial_verdict': (
                'My call? Do not force it. Hold if your eleven can cover the week; move only '
                'when the team news or the minutes show a genuine problem. The points forecast '
                'is a guide, not a promise. That is the review. See you next Gameweek.'
            ),
        }
        if 'bench_intro' in index:
            index['bench_intro']['text'] = (
                'Right, let us turn to the bench. Who can actually cover us if a starter misses out?'
            )
        if 'metrics_intro' in index:
            index['metrics_intro']['text'] = (
                'Now to captaincy and squad cover. Do the numbers back up what we saw on the pitch?'
            )
        if 'review_close' in index:
            index['review_close']['text'] = (
                'These are the players we reviewed, not a confirmed team for next Gameweek. '
                'Before any transfer, we still need your latest squad, selling prices, bank, '
                'free transfers and the team news.'
                + (' Some matches are unfinished, so these returns could still change.' if provisional else '')
            )
        for beat in insert:
            key = beat['id']
            if key in short_text:
                beat['text'] = short_text[key]
            elif key == 'editorial_squad_context':
                beat['text'] = note
            elif key == 'editorial_squad_data':
                beat['text'] = squad_data.split('. ')[0].rstrip('.') + '.' if squad_data else 'Verify the squad data before making a move.'
            elif key == 'editorial_comparison' and cands:
                candidate = cands[0]
                beat['text'] = (
                    f"Model comparison: {candidate['name']} at {candidate['price']:.1f} million, "
                    f"forecast {candidate['xpts']:.1f} points. Verify minutes and affordability."
                )
    # Additional attributed commentary belongs in an existing non-player
    # editorial beat. Do not alter any of the 15 player-card reveal segments,
    # renderer, animation, or official FPL / VORTEX forecast calculations.
    if compact:
        from vortex.day1_live_editorial import presenter_note
        outside_opinions = presenter_note(next_gw, roster)
        if outside_opinions:
            tradeoff = next(beat for beat in insert if beat['id'] == 'editorial_tradeoff')
            tradeoff['text'] += ' ' + outside_opinions
            tradeoff['editorial_source'] = ['AllAboutFPL dated attributed author opinions',
                                            'separate from official FPL and VORTEX forecast']
    scripts.extend(insert)
    validate_narration(scripts, player_ids=ids, max_words=1700)
    words = sum(len(WORD.findall(seg.get('text',''))) for seg in scripts)
    return scripts, {'target_seconds':target_seconds,'draft_words':words,
                     'spotlight_player_ids':sorted(spotlight_ids),
                     'model_ranking':'existing Vortex next_gw_xpts; no substituted formula',
                     'review_gw':review_gw,'next_gw':next_gw,
                     'current_transfer_state_verified':False,
                     'source':'official review snapshot plus attributed Vortex estimates',
                     'candidate_comparison':bool(cands)}


def tighten_review_narration(segments, starters, context, *, review_gw, points,
                             rank_change, partial, automatic_subs, bench=()):
    """Replace the spoken copy while retaining the existing player and panel cue IDs."""
    by_id = {segment['id']: segment for segment in segments}
    if points is None:
        lead = f'Gameweek {review_gw} points are still unavailable.'
    else:
        lead = f"Gameweek {review_gw} {'stands at' if partial else 'finished on'} {points} points"
        if rank_change:
            direction = 'up' if rank_change > 0 else 'down'
            lead += f', with overall rank {direction} {abs(rank_change):,} places'
        elif rank_change == 0:
            lead += ', with overall rank holding steady'
        lead += '.'

    roster = {int(p['id']): p for p in [*starters, *bench]}
    for index, segment in enumerate(segments):
        if segment.get('player_id') is None:
            continue
        pid = int(segment['player_id'])
        ctx = context[pid]
        player = roster.get(pid, {})
        name = segment['spoken_name']
        state = str(player.get('review_state') or 'UNKNOWN').upper()
        stats = ctx.get('stats') or {}
        minutes, points = _integer(stats.get('minutes')), _integer(stats.get('total_points'))
        unit = 'point' if points == 1 else 'points'
        if state == 'FINAL' and minutes is not None and minutes > 0 and points is not None:
            facts = [
                f'{name} recorded {points} {unit} in {minutes} minutes.',
                f'{name} had {minutes} minutes and finished on {points} {unit}.',
                f'For {name}, the return was {points} {unit} from {minutes} minutes.',
            ]
            line = facts[index % len(facts)]
        elif state in ('LIVE','PARTIAL','PROVISIONAL') and minutes is not None and minutes > 0 and points is not None:
            line = f'{name} has {points} {unit} so far; the return is provisional.'
        elif state in ('FINAL','DID_NOT_PLAY') and minutes == 0:
            line = f'{name} did not play in the completed match.'
        else:
            line = f'{name} has no verified final return in this snapshot.'
        if segment.get('spotlight'):
            if str(ctx.get('status') or 'a').lower() != 'a':
                line += ' I would wait for an official availability update.'
            elif state == 'FINAL' and minutes is not None and 0 < minutes < 65:
                line += ' Watch the role, but one short outing does not establish a trend.'
        segment['text'] = line
    first = by_id[f"player_{starters[0]['id']}"]
    first['text'] = "In goal, " + first['text']

    captain = next((p for p in starters if p.get('captain')), None)
    flagged = next((p for p in starters
                    if context[int(p['id'])].get('status') not in ('', 'a', None)), None)
    if flagged:
        name = context[int(flagged['id'])]['full_name']
        news = f'For {name}, I want an official update on availability before committing a transfer.'
    else:
        news = 'Watch the least secure starting spot. Team news will tell you whether you need cover.'
    captain_line = by_id.get('metric_captain', {}).get('text', '')
    if captain and not partial and 'completed fixture' in captain_line:
        captain_line = captain_line.replace('did not feature in the completed fixture', 'missed out')
    if captain_line:
        captain_line = captain_line.rstrip('.') + '.'
    substitutions = [] if partial else [
        sub for sub in automatic_subs
        if _integer(sub.get('element_in')) in context
        and _integer(context[int(sub['element_in'])]['stats'].get('total_points')) not in (None, 0)
    ]
    if substitutions:
        substitutions.sort(key=lambda sub: -abs(int(context[int(sub['element_in'])]['stats']['total_points'])))
        incoming = context[int(substitutions[0]['element_in'])]
        turn = f"{incoming['full_name']} came off the bench for {int(incoming['stats']['total_points'])} points."
    else:
        turn = 'The armband is where I’d start the review.' if captain else 'Start with the returns from the players who counted.'

    copy = {
        'headline': lead + ' ' + turn,
        'bench_intro': 'The bench order is on the board.',
        'metrics_intro': 'Here’s how the armband worked out.',
        'metric_captain': captain_line or 'The captain return is unavailable in this snapshot.',
        'quietest_review': ('A quiet score can make a good pick look worse than it was. '
                            'I’d only change my approach if there was a warning I could have spotted before the deadline.'),
        'availability_review': news,
        'review_close': 'That was the deadline lineup.',
        'market_intro': 'Now the transfer dilemmas. A popular move still needs a football reason.',
        'editorial_squad_context': 'Start your plan with the current squad.',
        'editorial_squad_data': 'Price the move at your actual selling price.',
        'editorial_routes': 'Check the bank and your free transfers before acting.',
        'editorial_verdict': 'Expected points are forecasts, not guaranteed returns.',
    }
    for segment in segments:
        key = segment['id']
        if key in copy:
            segment['text'] = copy[key]
    if 'availability_review' not in by_id:
        by_id['review_close']['text'] += ' ' + news


def replace_review_copy(segments, starters, bench, context, *, gameweek, points, average, rank,
                        previous_rank, partial, market, teams, fixtures, next_gw, name_for,
                        current_state=None, minutes_estimates=None):
    """Replace the spoken review, keeping the IDs consumed by the real renderer."""
    from .day1_player_hero import spoken_scoring

    by_id = {s["id"]: s for s in segments}
    group = {"GK": "Goalkeeper.", "DEF": "Defence.", "MID": "Midfield.", "FWD": "Attack."}
    roster = starters + bench
    state = current_state or {}
    prices = state.get("selling_prices", {})
    points, average, rank, previous_rank = map(_integer, (points, average, rank, previous_rank))

    def set_text(key, line):
        if key in by_id:
            by_id[key]["text"] = line

    head = f"Gameweek {gameweek} "
    head += ("is still to be confirmed." if points is None else
             f"{'stands at' if partial else 'finished on'} {points} points.")
    if average is not None and points is not None:
        delta = points - average
        comparison = f"{abs(delta)} {'above' if delta > 0 else 'below'} the mean" if delta else "level with the mean"
        head += f" The average {'so far is' if partial else 'was'} {average}, so that is {comparison}."
    if rank is not None and rank > 0:
        change = (previous_rank - rank) if previous_rank else None
        movement = ("holding steady, " if change == 0 else
                    f"{'up' if change > 0 else 'down'} {abs(change):,} places, " if change is not None else "")
        head += f" Overall rank: {movement}currently {rank:,}."
    if partial:
        head += " Those numbers are provisional."
    head += " Let's start with the armband, because that is where most weeks are won or lost."
    set_text("headline", head)

    previous = None
    finals = []
    for index, p in enumerate(roster):
        pid = int(p["id"])
        seg = by_id[f"player_{pid}"]
        ctx = context[pid]
        name = seg["spoken_name"]
        stats = ctx["stats"]
        mins, pts = _integer(stats.get("minutes")), _integer(stats.get("total_points"))
        confirmed = str(p.get("review_state", "")).upper() in {"FINAL", "COMPLETE", "DID_NOT_PLAY"}
        if confirmed and mins is not None and pts is not None:
            finals.append((p, pts, mins))
            if mins > 0:
                line = f"{name}, {pts} {'point' if pts == 1 else 'points'} from {mins} minutes."
                scoring = spoken_scoring({k:v for k,v in ctx.get("point_breakdown", {}).items() if v})
                if scoring:
                    line += f" For {name}, the scoring breakdown was {scoring}."
            else:
                line = f"{name} did not play in the completed fixture."
        else:
            line = f"{name}, final return still to be confirmed."
        if index < len(starters) and p["pos"] != previous:
            if index == 0:
                line = "Now the starting eleven, position by position. " + group[p["pos"]] + " " + line
            else:
                line = group[p["pos"]] + " " + line
            previous = p["pos"]
        seg["text"] = line

    captain = next((p for p in roster if p.get("captain")), None)
    if captain:
        cid = int(captain["id"])
        ctx = context[cid]
        name = by_id[f"player_{cid}"]["spoken_name"]
        match = next((r for r in finals if r[0] is captain and r[2]>0), None)
        if match:
            _, pts, mins = match
            captain_copy = f"{name} was the captain. He played {mins} minutes and scored {pts} points."
            multiplier = _integer(captain.get("multiplier"))
            if multiplier in (2, 3):
                captain_copy += f" The armband {'doubled' if multiplier == 2 else 'tripled'} that to {pts * multiplier}."
            scoring = spoken_scoring({k:v for k,v in ctx.get("point_breakdown", {}).items() if v})
            if scoring:
                captain_copy += f" The breakdown: {scoring}."
            xg, xa, shots = [_num(ctx["stats"].get(key)) for key in ("expected_goals", "expected_assists", "shots")]
            if xg is not None and xa is not None:
                captain_copy += f" He recorded {xg+xa:.2f} expected goal involvements"
                captain_copy += f" from {int(shots)} shots" if shots is not None else ""
                captain_copy += ". One match is not enough to call that luck."
            set_text("metric_captain", captain_copy)

    if "hero_review" in by_id:
        best = max((r for r in finals if r[2] > 0), key=lambda r:r[1], default=None)
        if best:
            p, pts, mins = best
            pid = int(p["id"])
            name = by_id[f"player_{pid}"]["spoken_name"]
            cause = spoken_scoring({k:v for k,v in context[pid].get("point_breakdown", {}).items() if v})
            ties = sum(r[1] == pts and r[2] > 0 for r in finals)
            line = (f"{name} shares the best confirmed return in the squad." if ties > 1 else
                    f"The best confirmed return in the squad belongs to {name}.")
            line += f" {pts} points" + (f", built from {cause}." if cause else f" in {mins} minutes.")
            line += " Check whether that role and playing time carry forward."
            by_id["hero_review"].update(text=line, spotlight_player_id=pid, spoken_name=name)

    set_text("bench_intro", "Now the bench. What cover did we actually have?")
    bench_ids = {int(p["id"]) for p in bench}
    bench_totals = [pts for p,pts,_ in finals if int(p["id"]) in bench_ids]
    if len(bench_totals) == len(bench) and not partial:
        set_text("metrics_intro", f"{sum(bench_totals)} points sat on the bench before any automatic substitutions.")
    else:
        set_text("metrics_intro", "The full bench total is still provisional." if partial else
                 "The complete bench total is not verified.")
    set_text("quietest_review", "A quiet score can make a good decision look worse than it was. So the test is simple. Was there a warning we could have spotted before the deadline?")
    flagged = next((p for p in starters if context[int(p["id"])].get("status") in {"d","i","s","u","n"}), None)
    risk_note = ("The clearest availability concern is " + context[int(flagged["id"])]["full_name"] +
                 ". He carries an official flag. Team news will tell you whether you need cover."
                 if flagged else "No official flag singles out a starter here. Team news will tell you whether you need cover.")
    set_text("availability_review", risk_note)
    set_text("review_close", "I would judge the decision on what we knew at the deadline, not on the points alone." +
             ("" if "availability_review" in by_id else f" {risk_note}"))

    set_text("market_intro", "Now the transfer dilemmas. A popular move still needs a football reason.")
    sell = None
    for record in market:
        action, player = record["action"], record["element"]
        if not player:
            continue
        pid = int(player["id"])
        name = name_for({"id": pid, "name": player["web_name"]})
        incoming, outgoing = player.get("transfers_in_event"), player.get("transfers_out_event")
        own, form, price = [_num(player.get(key)) for key in ("selected_by_percent","form","now_cost")]
        line = f"{action.title()} watch: {name}."
        if action == "BUY":
            line += f" {incoming:,} transfers in against {outgoing:,} out this gameweek."
            if player.get("status") == "a":
                line += " Official status: available."
            if price is not None and price > 0:
                line += f" Price: {price/10:.1f} million pounds."
            if own is not None and 0 <= own <= 100:
                line += f" Ownership: {own:g} percent."
            upcoming = sorted(
                (f for f in fixtures if type(f.get("event")) is int and f["event"] >= next_gw
                 and player["team"] in (f.get("team_h"), f.get("team_a"))),
                key=lambda f:(f["event"], f.get("kickoff_time") or "", f["id"]))
            names = []
            for f in upcoming[:3]:
                home = f["team_h"] == player["team"]
                opponent = teams.get(f["team_a"] if home else f["team_h"], {})
                if opponent.get("name"):
                    names.append(opponent["name"] + (" at home" if home else " away"))
            if names:
                line += f" Next fixtures: {_phrase_join(names)}."
            minutes = _num((minutes_estimates or {}).get(pid))
            if minutes is not None and minutes > 0:
                line += f" The model estimates {minutes:.0f} minutes next gameweek."
            line += " Compare the likely role before you buy."
        elif action == "HOLD":
            if own is not None and form is not None:
                line += f" Ownership is {own:g} percent, with form at {form:g} points per match."
            xg, xa = (_num(player.get(k)) for k in ("expected_goals", "expected_assists"))
            if xg is not None and xa is not None:
                line += f" His season total is {xg+xa:.2f} expected goal involvements."
            line += " One quiet run is not a reason to sell."
        else:
            sell = player
            line += (f" {outgoing:,} transfers out against {incoming:,} in. That is selling pressure, but it is not an instruction."
                     " Check his role, his minutes and the team news first. We pick this up in the market outlook.")
        set_text(record["segment_id"], line)
    set_text("editorial_squad_context", "Before you move, three checks. One. Start with the squad you actually have.")
    selling = _num(prices.get(int(sell["id"]))) if sell else None
    listed = _num(sell.get("now_cost")) if sell else None
    set_text("editorial_squad_data",
             f"Two. Your verified selling price is {selling:.1f} million pounds; the listed price is {listed/10:.1f} million."
             if selling is not None and selling > 0 and listed else
             "Two. Price the move at your real selling price, not the listed price.")
    bank, free = _num(state.get("bank")), _integer(state.get("free_transfers"))
    set_text("editorial_routes", f"Three. Your bank is {bank:.1f} million pounds and you have {free} free transfers."
             if bank is not None and bank >= 0 and free is not None and 0 <= free <= 5 else
             "Three. Check your bank and free transfers before you act.")
    if "editorial_verdict" not in by_id:
        raise ValueError("GW Review is missing the spoken forecast-disclosure segment")
    set_text("editorial_verdict",
             f"{FORECAST_DISCLOSURE}. With the review done, let's look at the numbers behind these points.")

    # Captain and best return move as complete existing cues; the data-board
    # reveal remains after the final reserve and the market card IDs stay fixed.
    moves = [("metric_captain", f"player_{starters[0]['id']}"), ("hero_review", "bench_intro")]
    for moved, before in moves:
        if moved in by_id and before in by_id:
            segment = by_id[moved]
            segments.remove(segment)
            segments.insert(segments.index(by_id[before]), segment)
    # The original generated tail is only content, not part of the board reveal.
    segments[:] = [s for s in segments if s["id"] not in {"editorial_comparison", "editorial_tradeoff", "editorial_defence"}]
    return segments


def validate_narration(segments: list[dict[str, Any]], *, player_ids: list[int], max_words: int = 1700) -> None:
    spoken = [str(s.get('text') or '').strip() for s in segments]
    if not spoken or any(not line for line in spoken):
        raise ValueError('Empty narration segment')
    all_text = ' '.join(spoken)
    if STAGE_DIRECTION.search(all_text) or PLACEHOLDER.search(all_text) or re.search(r'\(xxx\)|\[MISSING DATA:', all_text, re.I):
        raise ValueError('Stage direction or unresolved placeholder in spoken text')
    if any(stock in all_text.lower() for stock in BANNED_STOCK):
        raise ValueError('Repetitive hype phrase in narration')
    if re.search(r'\b(?:nailed|must[ -]buy|must[ -]sell)\b',all_text,re.I) or re.search(r'\bguaranteed\b', re.sub(r'\bnot (?:a )?guaranteed\b', '', all_text, flags=re.I), re.I):
        raise ValueError('Unsupported certainty in narration')
    actual = [int(s['player_id']) for s in segments if s.get('player_id') is not None]
    if actual != player_ids:
        raise ValueError('Player narration and visual sequencing drifted')
    if len(spoken) != len(set(x.lower() for x in spoken)):
        raise ValueError('Duplicate narration segments')
    if len(WORD.findall(all_text)) > max_words:
        raise ValueError('Narration exceeds review editorial limit')
    # Avoid mechanical repeated openings without banning natural transitions.
    starts = [' '.join(WORD.findall(text.lower())[:5]) for text in spoken]
    if max(Counter(starts).values()) > 3:
        raise ValueError('Too many identical sentence openings')
    sentences = [re.sub(r'\s+', ' ', part.lower().strip())
                 for text in spoken for part in re.split(r'(?<=[.!?])\s+', text)
                 if len(WORD.findall(part)) >= 7]
    if sentences and max(Counter(sentences).values()) > 3:
        raise ValueError('Excessive repeated sentences across player segments')


def review_voice_profile(mood: str) -> dict[str, str]:
    """Apply the approved WC/FH intro and body settings to Day 1."""
    return dict(INTRO_PROFILE if mood == "intro" else PROFILE)


def measured_audio_report(segments: list[dict[str, Any]], duration: float, *, target_seconds: int = 480) -> dict[str, Any]:
    if not math.isfinite(duration) or duration <= 0:
        raise ValueError('Measured narration duration must be positive')
    words = sum(len(WORD.findall(str(s.get('text') or ''))) for s in segments)
    return {'target_seconds':target_seconds,'audio_seconds':round(duration,3),
            'delta_seconds':round(duration-target_seconds,3),
            'spoken_words':words,'measured_wpm':round(60*words/duration,1),
            'within_target':abs(duration-target_seconds)<=60}


def _ts(seconds: float) -> str:
    ms = int(round(max(0.,seconds)*1000))
    h,ms=divmod(ms,3600000);m,ms=divmod(ms,60000);s,ms=divmod(ms,1000)
    return f'{h:02d}:{m:02d}:{s:02d}.{ms:03d}'


def word_timed_vtt(segments: list[dict[str, Any]], *, max_words: int = 8, max_seconds: float = 3.8) -> str:
    """Short captions from measured TTS WordBoundary offsets, not guessed text timings."""
    if not 3 <= max_words <= 12:
        raise ValueError('Unsupported subtitle words-per-cue limit')
    cues: list[tuple[float,float,str]] = []
    for seg in segments:
        boundary = seg.get('words') or []
        if not boundary:
            raise ValueError('Caption synchronization requires actual TTS word boundaries')
        t0 = float(seg['t0']); t1 = float(seg['t1'])
        words: list[tuple[float,float,str]] = []
        for w in boundary:
            text = str(w.get('text') or '').strip()
            start = t0+float(w['start'])
            end = min(t1,start+max(0.03,float(w['duration'])))
            if not text or start >= t1 or end <= start:
                continue
            words.append((start,end,text))
        if not words:
            raise ValueError(f"TTS had no captionable words for {seg.get('id')}")
        chunk: list[tuple[float,float,str]] = []
        for word in words:
            if chunk and (len(chunk) >= max_words or word[1]-chunk[0][0] > max_seconds):
                cues.append((chunk[0][0],chunk[-1][1], ' '.join(w[2] for w in chunk)))
                chunk=[]
            chunk.append(word)
        if chunk:
            cues.append((chunk[0][0],chunk[-1][1], ' '.join(w[2] for w in chunk)))
    result=['WEBVTT','']
    prior_end=0.0
    for index,(a,b,t) in enumerate(cues,1):
        a=max(a,prior_end)
        if b <= a:
            continue
        result.extend([str(index),f'{_ts(a)} --> {_ts(b)}',t,''])
        prior_end=b
    if len(result)<6:
        raise ValueError('No valid timed captions produced')
    return '\n'.join(result)