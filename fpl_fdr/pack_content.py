"""Editorial inputs drawn only from the same verified report data as the boards."""
import json

from . import display_windows
from .fixture_swing import VIEWS, view

# Heading, topic hashtag, best-move lens, trap, next action. No invented player calls.
COPY = (
    ('FIXTURE EDGE', 'FPLFixtures', 'Target the stronger runs.', 'Avoid one-week transfers.', 'map your next moves.'),
    ('ROTATION PLAN', 'FPLRotation', 'Pair complementary fixtures.', 'Avoid a weak bench.', 'check the next starts.'),
    ('REST & ROTATION', 'FPLPlanning', 'Check the recovery windows.', 'Avoid assuming full minutes.', 'track team news.'),
    ('SIX WEEK PLAN', 'FPLTransfers', 'Compare the six-week totals.', 'Avoid chasing one return.', 'budget your next move.'),
    ('MARKET CHECK', 'FPLStats', 'Compare goals and CS odds.', 'Avoid treating odds as fact.', 'check fresh prices.'),
    ('FIXTURE SWINGS', 'FPLFixtures', 'Target sustained easier runs.', 'Avoid reading colours alone.', 'time your transfers.'),
    ('MIDSEASON PLAN', 'FPLPlanning', 'Use the qualifying runs.', 'Avoid forcing a weak move.', 'keep a transfer ready.'),
    ('RUN-IN PLAN', 'FPLChips', 'Map your run-in targets.', 'Avoid locking chips early.', 'watch fixture changes.'),
    ('TEAM STATS', 'FPLStats', 'Compare output and fixtures.', 'Avoid chasing raw points.', 'check squad fit.'),
    ('PLAYER XG', 'FPLxG', 'Pair threat with minutes.', 'Avoid one-match judgement.', 'check the fixtures.'),
    ('DEFCON EDGE', 'DEFCON', 'Compare threshold hit rates.', 'Avoid ranking actions alone.', 'check likely minutes.'),
    ('GAME STATE', 'FPLStats', 'Check the match-state split.', 'Avoid treating it as a tip.', 'add fixture context.'),
    ('OPPONENT EXPLOIT', 'FPLFixtures', 'Check positional matchups.', 'Avoid ignoring sample size.', 'check player roles.'),
    ('OWNERSHIP CHECK', 'FPLTransfers', 'Compare ownership and value.', 'Avoid buying on fear.', 'check minutes first.'),
    ('NEXT SIX XPTS', 'FPLxPts', 'Compare projected returns.', 'Avoid treating xPts as fact.', 'check budget and starts.'),
    ('CHIP STRATEGY', 'FPLChips', 'Review the chip scenarios.', 'Avoid forcing an early chip.', 'check your own squad.'),
    ('TEAM TARGETS', 'FPLFixtures', 'Compare attack and defence.', 'Avoid ignoring the venue.', 'check the next fixtures.'),
    ('PLAYER TARGETS', 'FPLCaptain', 'Check eligible captain picks.', 'Avoid overlooking minutes.', 'check deadline news.'),
    ('MODEL COMPARISON', 'FPLStats', 'Inspect model disagreement.', 'Avoid calling it accuracy.', 'check source coverage.'),
)


def fdr_facts(payload, index):
    if index >= 5:
        data = view(payload, VIEWS[index-5])
        if data['targets']:
            row = data['targets'][0]
            return [f"{row['code']}: {row['length']}-GW run, {row['average']:.2f} avg FDR."]
        return [f"No {data['minimum']}+ GW runs at FDR <= {data['cutoff']:g}."]
    if index == 4:
        board = payload['market_intelligence']
        rows = [r for r in board['rows'] if r['goals'] is not None]
        if board['covered'] != len(board['matches']):
            raise ValueError('Market report incomplete; keep the previous full pack')
        if rows:
            row = min(rows, key=lambda r: (-r['goals'], r['code']))
            return [f"{row['code']}: {row['goals']:.2f} market-projected goals."]
        return ['No verified market projections available.']
    if index == 2:
        return [f"{len(payload['teams'])} clubs; all-competition recovery windows."]
    if index == 0:
        weeks = payload['gameweeks']
        selected = payload
    else:
        selected, weeks = (display_windows.rotation_view(payload) if index == 1
                           else display_windows.six_gameweek_view(payload))
    groups = {}
    for row in selected['rows']:
        if row['gameweek'] in weeks and not row.get('finished') and not row.get('started'):
            groups.setdefault(row['team_id'], []).append(row['overall_fdr'])
    codes = {t['id']: t['short_name'] for t in payload['teams']}
    if groups:
        avg, code = min((sum(v)/len(v), codes[k]) for k, v in groups.items())
        return [f"{code}: {avg:.2f} avg FDR in the displayed horizon.",
                f"{code}: {avg:.2f} avg future FDR on this board."]
    return ['No remaining fixtures in the displayed window.']


def report_facts(report, meta):
    through = meta['gameweek']
    qualifier = ' provisional' if meta.get('provisional') else ''
    sample = f'History through GW{through}{qualifier}.'
    ranking = meta.get('ranking', {}).get('rows', [])
    if report == 'TEAM_STATS':
        r = meta['team_statistics']['rows'][0]
        return [f"GW1-{through}{qualifier}: {r['short_name']} {r['pts_per_game']:.2f} FPL pts/game."]
    if ranking:
        r = ranking[0]
        if report == 'xG':
            return [f"GW1-{through}{qualifier}: {r['name']} {r['expected_goals_per90']:.2f} xG/90."]
        if report == 'DEFCON':
            return [f"GW1-{through}{qualifier}: {r['name']} {r['defcon_threshold_hits']}/{r['matches_played']} DC hits."]
        if report == 'OWNERSHIP':
            return [f"{r['name']}: {r['ownership_pct']:.1f}% overall ownership."]
        if report == 'NEXT6_XPTS':
            return [f"{r['name']}: {r['avg_xpts']:.2f} avg projected pts/GW."]
    if report == 'OPPONENT_EXPLOIT':
        return [f"Verified matchup history through GW{meta['history_through']}."]
    if report == 'GAME_STATE':
        return [f"{meta['verified_fixture_count']} verified fixtures; GW1-{through}."]
    if report == 'CHIP_STRATEGY':
        return [f"Squad-dependent scenarios for GW{meta['target_gw']}."]
    return [sample]


def analysis_facts(meta, index):
    if index == 1:
        return [f"Balanced forecast target: {meta['balanced']}."]
    if index == 2:
        r = meta['captain']
        return [f"{r['name']}: {r['xpts']:.2f} projected points."]
    if not meta['opta_available']:
        return ['No verified current Opta comparison.']
    r = meta['opta_comparison'][0]
    return [f"{r['home']} v {r['away']}: {r['gap']*100:+.1f}pp win-probability gap."]


def metadata(path):
    return json.loads(path.read_text(encoding='utf-8'))
