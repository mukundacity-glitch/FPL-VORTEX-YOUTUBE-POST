"""Resolve data needs independently of the user's chosen playback order."""
import re

# Specific topic signatures, not generic words such as 'points' or 'team'.
SIGNATURES = {
    'TEAM_STATS': r'\b(?:team statistics|team stats|club statistics|club stats|team rankings|(?:fpl )?points per (?:club |team )?match|points per game|pts/gm|goals per game|xg/gm|dc hits per game)\b',
    'xG': r'\b(?:top xg(?: players)?|xg players|player xg|expected goals per 90|xg\s*(?:/|per)\s*90|xgi\s*(?:/|per)\s*90|chances created per 90)\b',
    'DEFCON': r'\b(?:defcon(?: monsters)?|defensive contributions?|dc hit(?:s| rate)?|defensive contribution points)\b',
    'GAME_STATE': r'\b(?:game state(?: analysis)?|match state|(?:time|minutes) spent (?:winning|leading|drawing|losing|trailing)|(?:winning|leading)\s*[,/]\s*drawing\s*[,/]\s*(?:losing|trailing))\b',
    'OPPONENT_EXPLOIT': r'\b(?:opponent exploit(?: matrix)?|opponent vulnerabilit(?:y|ies)|positional vulnerabilit(?:y|ies)|positional weaknesses|weakness(?:es)? against (?:defenders|midfielders|forwards)|npxg conceded|non-penalty (?:xg|expected goals) conceded)\b',
    'OWNERSHIP': r'\b(?:transfer market|transfer trends|transfers? in and out|net transfers?|most transferred (?:in|out)|ownership(?: trends| rates)?|top 10k ownership)\b',
    'NEXT6_XPTS': r'\b(?:next\s+(?:6|six)\s+(?:gws|gameweeks|weeks)|top xpts|xpts|expected (?:fpl )?points|projected (?:fpl )?points|xmins|expected minutes)\b',
    'CHIP_STRATEGY': r'\b(?:chip strategy|chip planning|chip planner|wildcard|free hit|bench boost|triple captain|double gameweeks?|blank gameweeks?)\b',
    'MANAGER_REVIEW': r'\b(?:my gameweek review|my (?:squad|starting xi|bench|captain|vice[- ]captain|overall rank|rank movement|gameweek points|transfer hits)|i scored \d+ points)\b',
}


def resolve_players(text, roster):
    """Match official full names and exact-case web names, not fuzzy guesses."""
    aliases = {}
    for player in roster:
        first = player.get('first_name', '').strip()
        last = player.get('second_name', '').strip()
        full = ' '.join(part for part in (first, last) if part)
        web = player.get('web_name', '').strip()
        variants = [(full, True), (web, ' ' in web)]
        if first and last:
            variants.append((first[0] + '.' + last, True))
        for name, ignore_case in variants:
            if len(name) < 3:
                continue
            aliases.setdefault((name.casefold() if ignore_case else name, ignore_case), set()).add(player['id'])
    hits = []
    for (name, ignore_case), ids in aliases.items():
        for match in re.finditer(r'(?<!\w)' + re.escape(name) + r'(?!\w)', text,
                                 flags=re.IGNORECASE if ignore_case else 0):
            hits.append((match.start(), match.end(), ids, match.group()))
    # Prefer the full name when a short alias occurs inside it.
    hits = [h for h in hits if not any(k[0] <= h[0] and k[1] >= h[1] and
                                      k[:2] != h[:2] for k in hits)]
    by_span = {}
    for start, end, ids, name in hits:
        by_span.setdefault((start, end, name), set()).update(ids)
    confirmed, ambiguous = [], []
    for (_, _, name), ids in sorted(by_span.items()):
        if len(ids) == 1:
            pid = next(iter(ids))
            if pid not in confirmed:
                confirmed.append(pid)
        else:
            ambiguous.append({'name': name, 'candidate_ids': sorted(ids)})
    return confirmed, ambiguous


def resolve_scene(section, text, default_report=None, roster=()):
    """Never reorder or rewrite text. Return sources in first-mention order.

    Multiple explicit signals may require multiple sources. Generic commentary
    uses its named box as a fallback, recorded separately from matched signals.
    This is deterministic topic routing, not a semantic language model.
    """
    if not text.strip():
        raise ValueError('Blank sections must not be routed.')
    matches = []
    for source, pattern in SIGNATURES.items():
        match = re.search(pattern, text, flags=re.IGNORECASE)
        if match:
            matches.append((match.start(), source))
    matches.sort()
    sources = [source for _, source in matches]
    if sources:
        basis = 'script_topic_match'
    elif default_report:
        sources = [default_report]
        basis = 'box_fallback_no_topic_match'
    elif section == 'review':
        sources = ['MANAGER_REVIEW']
        basis = 'box_fallback_no_topic_match'
    else:
        basis = 'editorial_no_topic_match'
    player_ids, ambiguous = resolve_players(text, roster)
    return {'section': section, 'data_sources': sources, 'routing_basis': basis,
            'player_ids': player_ids, 'ambiguous_players': ambiguous,
            'player_card_style': 'vortex_reference_hero_6gw' if player_ids else None}


def route_episode(scripts, report_fields, roster=()):
    """scripts insertion order is the user's playback order."""
    routes = [resolve_scene(key, value, report_fields.get(key), roster) for key, value in scripts.items()]
    report_ids = set(report_fields.values())
    report_order = list(dict.fromkeys(source for route in routes for source in route['data_sources']
                                      if source in report_ids))
    report_sections = {source: [route['section'] for route in routes if source in route['data_sources']]
                       for source in report_order}
    return {'scene_routes': routes, 'report_order': report_order,
            'report_script_sections': report_sections,
            'needs_manager_review': any('MANAGER_REVIEW' in route['data_sources'] for route in routes)}
