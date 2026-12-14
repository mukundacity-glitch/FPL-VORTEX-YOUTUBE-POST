"""Studio chip mathematics: conditional-mean appearance scenarios, not calibrated full points draws."""
from itertools import product
from functools import lru_cache
import numpy as np


def appearance_scenarios(fixtures, weeks, draws=1024, seed=417):
    if type(draws) is not int or draws < 128 or type(seed) is not int:
        raise ValueError('Invalid scenario settings')
    rng = np.random.default_rng(seed)
    shape = (len(weeks), len(fixtures), draws)
    played = np.zeros(shape, dtype=bool)
    points = np.zeros(shape, dtype=float)
    week_index = {w: i for i, w in enumerate(weeks)}
    for i, rows in enumerate(fixtures):
        seen = set()
        for row in sorted(rows, key=lambda x: (x['gw'], x['fixture_id'])):
            if row['gw'] not in week_index:
                continue
            if row['fixture_id'] in seen:
                raise ValueError('Duplicate player fixture in scenarios')
            seen.add(row['fixture_id'])
            w = week_index[row['gw']]
            p, xp = row['appearance_probability'], row['estimated_xpts']
            if not np.isfinite(p) or not np.isfinite(xp) or not 0 <= p <= 1 or (p == 0 and xp != 0):
                raise ValueError('Invalid canonical appearance probability or xPts')
            if p:
                event = rng.random(draws) < p
                played[w, i] |= event
                points[w, i] += event * (xp / p)
    return played, points


def chip_scores(positions, expected, squad, played, points):
    """Return normal, BB and TC per-draw scores under a fixed legal XI/bench policy."""
    positions = np.asarray(positions)
    expected = np.asarray(expected)
    squad = tuple(sorted(squad))
    buckets = {p: sorted((i for i in squad if positions[i] == p), key=lambda i: (-expected[i], i))
               for p in (1, 2, 3, 4)}
    if [len(buckets[p]) for p in (1, 2, 3, 4)] != [2, 5, 5, 3] or len(set(squad)) != 15:
        raise ValueError('Illegal squad shape')
    formations = [buckets[1][:1] + buckets[2][:d] + buckets[3][:m] + buckets[4][:10-d-m]
                  for d, m in product(range(3, 6), range(2, 6)) if 1 <= 10-d-m <= 3]
    xi = max(formations, key=lambda x: (sum(expected[i] for i in x) + max(expected[i] for i in x), tuple(-i for i in x)))
    captain, vice = sorted(xi, key=lambda i: (-expected[i], i))[:2]
    bench = sorted(set(squad)-set(xi), key=lambda i: (-expected[i], i))
    gk = next(i for i in bench if positions[i] == 1)
    bg = next(i for i in xi if positions[i] == 1)
    out = [i for i in bench if positions[i] != 1]
    bonus = np.where(played[captain], points[captain], np.where(played[vice], points[vice], 0.))
    normal = points[xi].sum(axis=0) + bonus + np.where(~played[bg] & played[gk], points[gk], 0.)
    missing = np.stack([(~played[[i for i in xi if positions[i] == p]]).sum(axis=0) for p in (2, 3, 4)])
    nominal = np.array([sum(positions[i] == p for i in xi) for p in (2, 3, 4)])[:, None]
    minimum = np.array([3, 2, 1])[:, None]
    assigned = np.zeros(points.shape[1], dtype=bool)
    # Lexicographic bench priority; test whether missing starter removals can leave a legal formation.
    for mask in product((1, 0), repeat=3):
        subs = [i for i, flag in zip(out, mask) if flag]
        count = len(subs)
        if not count:
            continue
        incoming = np.array([sum(positions[i] == p for i in subs) for p in (2, 3, 4)])[:, None]
        capacity = np.minimum(missing, nominal + incoming - minimum).sum(axis=0)
        feasible = (~assigned) & (capacity >= count) & played[subs].all(axis=0)
        normal += np.where(feasible, points[subs].sum(axis=0), 0.)
        assigned |= feasible
    bb = points[list(squad)].sum(axis=0) + bonus
    return {'normal': normal, 'bboost': bb, '3xc': normal + bonus, 'captain': captain,
            'vice': vice, 'bench': bench}


def summarize_gain(delta):
    delta = np.asarray(delta, dtype=float)
    if delta.ndim != 1 or not len(delta) or not np.isfinite(delta).all():
        raise ValueError('Invalid scenario gains')
    return {'xpts': float(delta.mean()), 'positive_scenario_fraction': float((delta > 0).mean()),
            'scenario_mean_se': float(delta.std(ddof=1) / np.sqrt(len(delta))) if len(delta) > 1 else 0.}


def joint_schedule(weeks, reference, windows, score, normal_move, rebuild, beam_width=24):
    """Bounded joint reference-squad search. One current chip set, no hit/banked transfers."""
    if not weeks or not 1 <= beam_width <= 128:
        raise ValueError('Invalid planning horizon or beam width')
    # (total, persistent roster, used chips, previous FH, path)
    states = [(0., tuple(sorted(reference)), frozenset(), False, ())]
    for off, gw in enumerate(weeks):
        next_states = {}
        for total, roster, used, last_fh, path in states:
            ordinary = tuple(sorted(normal_move(off, roster)))
            options = [(None, ordinary, ordinary, 'normal')]
            for chip in ('bboost', '3xc', 'wildcard', 'freehit'):
                window = windows.get(chip)
                if chip in used or not window or not window[0] <= gw <= window[1] or (chip == 'freehit' and last_fh):
                    continue
                if chip in ('bboost', '3xc'):
                    options.append((chip, ordinary, ordinary, chip))
                else:
                    rebuilt = tuple(sorted(rebuild(off, chip)))
                    options.append((chip, rebuilt, rebuilt if chip == 'wildcard' else roster, 'normal'))
            for chip, playing, future, mode in options:
                value = float(np.mean(score(off, playing)[mode]))
                if not np.isfinite(value):
                    raise ValueError('Nonfinite planning score')
                new_used = used | {chip} if chip else used
                key = (future, frozenset(new_used), chip == 'freehit')
                row = (total + value, future, frozenset(new_used), chip == 'freehit',
                       path + ((gw, chip, playing, future),))
                if key not in next_states or row[0] > next_states[key][0]:
                    next_states[key] = row
        # Retain diversity by chip-use mask, with a global bound. The search is approximate.
        ordered = sorted(next_states.values(), key=lambda x: -x[0])
        diverse = {}
        for row in ordered:
            diverse.setdefault(row[2], row)
        retained = list(diverse.values())[:beam_width]
        retained_ids = {id(row) for row in retained}
        states = retained + [row for row in ordered if id(row) not in retained_ids][:beam_width-len(retained)]
    return max(states, key=lambda x: x[0])


def plan_reference_chips(players, fixtures, values, weeks, windows, solve, reference, active,
                         budget=1000, draws=1024, seed=417, beam_width=24):
    """Reference squad, one free move per week; fixed candidate rebuilds, bounded search."""
    expected = np.asarray(values, dtype=float).T
    if expected.shape != (len(weeks), len(players)) or not np.isfinite(expected).all():
        raise ValueError('Invalid planning values')
    positions = np.array([p['element_type'] for p in players])
    clubs = [p['team'] for p in players]
    costs = [p['now_cost'] for p in players]
    played, points = appearance_scenarios(fixtures, weeks, draws, seed)
    # Verify the simulation inputs represent the exact canonical weekly means.
    totals = np.zeros_like(expected)
    week_index = {w: i for i, w in enumerate(weeks)}
    for i, fs in enumerate(fixtures):
        for f in fs:
            if f['gw'] in week_index:
                totals[week_index[f['gw']], i] += f['estimated_xpts']
    if not np.allclose(totals, expected, rtol=0, atol=1e-8):
        raise ValueError('Scenario fixture totals differ from canonical weekly points')
    active = tuple(active)
    reference = tuple(sorted(reference))
    def legal(squad):
        from collections import Counter
        if len(squad) != 15 or len(set(squad)) != 15 or Counter(positions[list(squad)]) != {1:2,2:5,3:5,4:3} or max(Counter(clubs[i] for i in squad).values()) > 3 or sum(costs[i] for i in squad) > budget:
            raise ValueError('Illegal reference or rebuilt squad')
        return tuple(sorted(squad))
    legal(reference)
    @lru_cache(maxsize=4096)
    def score(off, squad):
        return chip_scores(positions, expected[off], squad, played[off], points[off])
    # A cheap deterministic XI+captain transfer proxy; score final paths with scenario autosubs.
    @lru_cache(maxsize=16384)
    def proxy(off, squad):
        out = 0.
        for row in expected[off:]:
            b = {p: sorted((row[i] for i in squad if positions[i] == p), reverse=True) for p in (1,2,3,4)}
            out += max(sum(x) + max(x) for d,m in product(range(3,6),range(2,6)) if 1<=10-d-m<=3
                       for x in [b[1][:1]+b[2][:d]+b[3][:m]+b[4][:10-d-m]])
        return out
    shortlists = [{p: sorted((i for i in active if positions[i] == p), key=lambda i: (-expected[off:,i].sum(), i))[:6]
                   for p in (1,2,3,4)} for off in range(len(weeks))]
    @lru_cache(maxsize=4096)
    def normal_move(off, squad):
        from collections import Counter
        if off == 0 and weeks[0] == 1:
            return squad
        best = squad
        best_value = proxy(off, squad) + .05
        total = sum(costs[i] for i in squad)
        counts = Counter(clubs[i] for i in squad)
        for old in squad:
            for new in shortlists[off][positions[old]]:
                if new in squad or total-costs[old]+costs[new] > budget or (clubs[new] != clubs[old] and counts[clubs[new]] >= 3):
                    continue
                candidate = tuple(sorted((set(squad)-{old})|{new}))
                value = proxy(off, candidate)
                if value > best_value:
                    best, best_value = candidate, value
        return best
    @lru_cache(maxsize=None)
    def rebuild(off, chip):
        stop = off+1 if chip == 'freehit' else len(weeks)
        chosen, _, _ = solve([players[i] for i in active], [values[i][off:stop] for i in active],
                             time_limit=10, first_week_weight=1., bench_weight=0.08)
        return legal(tuple(active[i] for i in chosen))
    current = {c: next((w for w in ws if w[1]>=weeks[0]), None) for c,ws in windows.items()}
    def replay(actions):
        roster = reference
        samples = np.zeros(draws)
        for off, gw in enumerate(weeks):
            chip = actions.get(gw)
            if chip in ('wildcard','freehit'):
                playing = rebuild(off, chip)
                if chip == 'wildcard':
                    roster = playing
                mode = 'normal'
            else:
                roster = normal_move(off, roster)
                playing = roster
                mode = chip or 'normal'
            samples += score(off, playing)[mode]
        return samples
    baseline = replay({})
    best = joint_schedule(weeks, reference, current, score, normal_move, rebuild, beam_width)
    actions = {gw: chip for gw,chip,_,_ in best[4] if chip}
    planned = replay(actions)
    if not np.isclose(best[0], planned.mean(), atol=1e-8, rtol=0):
        raise ValueError('Joint schedule replay mismatch')
    if planned.mean() < baseline.mean():
        actions = {}
        planned = baseline
    rows = {c: [] for c in windows}
    for c, ws in windows.items():
        for gw in weeks[:5]:
            legal_week = any(a<=gw<=b for a,b in ws)
            rows[c].append({'gw':gw, **(summarize_gain(replay({gw:c})-baseline) if legal_week else {'xpts':None})})
    picks = {}
    for gw, chip in actions.items():
        reduced = {w:c for w,c in actions.items() if w!=gw}
        off = week_index[gw]
        playing = next(row[2] for row in best[4] if row[0] == gw)
        lineup = score(off, playing)
        picks[chip] = {'gw':gw, **summarize_gain(planned-replay(reduced)),
                       'captain_player_id': int(players[lineup['captain']]['id']),
                       'vice_player_id': int(players[lineup['vice']]['id']),
                       'bench_player_ids': [int(players[i]['id']) for i in lineup['bench']],
                       'all_bench_appearance_scenario_fraction': float(played[off, lineup['bench']].all(axis=0).mean())}
    return {'rows':rows, 'picks':picks, 'schedule':actions, 'joint_gain':summarize_gain(planned-baseline),
            'horizon':list(weeks), 'draws':draws, 'seed':seed, 'beam_width':beam_width,
            'scope':'reference squad; independent fixture appearance scenarios with conditional mean points; bounded beam and greedy free transfers; current chip set only; not calibrated outcome probability'}
