"""Stage 4 research-only nested walk-forward team-strength ablations.

No production call site, publishing, coefficient change or promotion decision.
Legacy reconstructed inputs are development evidence, never independent proof.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from collections import defaultdict
from datetime import timedelta
from pathlib import Path

import numpy as np

from .backtest import metrics, paired_interval
from .config import load
from .probabilities import score_matrix, summary
from .strength import fit
from .temporal import instant, training_rows

# Fixed variants, declared before evaluation. Do not expand this grid using
# the evaluation results and then describe the same sample as independent.
VARIANTS = {
    'fixed_challenger': {},
    'faster_decay': {'half_life_days': 60},
    'slower_decay': {'half_life_days': 240},
    'goals_only': {'xg_weight': 0.0},
    'more_xg': {'xg_weight': 0.85},
    'stronger_venue_pooling': {'venue_ridge': 1000},
    'stronger_team_shrinkage': {'ridge': 24},
    'neutral_promoted_prior': {'promoted_attack': 1.0, 'promoted_defence_weakness': 1.0},
}
MIN_INNER_FIXTURES = 30
MIN_INNER_WEEKS = 3


def poisson_loss(observed, rate):
    """Poisson negative log likelihood, including the count constant."""
    if (isinstance(observed, bool) or not isinstance(observed, int)
            or observed < 0 or not math.isfinite(rate) or rate <= 0):
        raise ValueError('Invalid observed goal count or predicted rate')
    return rate - observed * math.log(rate) + math.lgamma(observed + 1)


def eligible_inner(rows, cutoff, completion_hours, *, strict=False):
    """Do not use results not yet available at the next decision cutoff."""
    cutoff = instant(cutoff)
    eligible = []
    for row in rows:
        complete = instant(row['kickoff']) + timedelta(hours=completion_hours)
        if strict:
            if not row.get('outcome_available_at_utc'):
                raise ValueError('Strict research needs original outcome availability timestamps')
            available = instant(row['outcome_available_at_utc'])
            if available < complete:
                raise ValueError('Outcome timestamp precedes configured completion buffer')
            complete = available
        if complete < cutoff:
            eligible.append(row)
    return eligible


def select_variant(prior, cutoff, completion_hours, *, strict=False):
    """Inner selection from common eligible earlier out-of-sample fixtures only."""
    rows = eligible_inner(prior, cutoff, completion_hours, strict=strict)
    if len(rows) < MIN_INNER_FIXTURES or len({r['gameweek'] for r in rows}) < MIN_INNER_WEEKS:
        return 'fixed_challenger', len(rows), {}
    losses = {}
    for name in VARIANTS:
        losses[name] = float(np.mean([
            poisson_loss(r[side+'_goals'], r['variants'][name][side+'_xg'])
            for r in rows for side in ('home','away')
        ]))
    # Stable ties prefer the existing fixed challenger.
    return min(VARIANTS, key=lambda name: (losses[name], name != 'fixed_challenger', name)), len(rows), losses


def rate_uncertainty(state, home, away):
    """Conditional parameter-only log-rate interval; not predictive goal coverage."""
    design = state.design(home, away)
    eta = design @ state.theta
    variance = np.diag(design @ state.covariance @ design.T)
    if not np.isfinite(eta).all() or not np.isfinite(variance).all() or (variance < -1e-10).any():
        raise ValueError('Invalid conditional strength uncertainty')
    delta = 1.96 * np.sqrt(np.maximum(variance, 0.0))
    bounds = np.exp(np.stack([eta-delta, eta+delta], axis=1))
    if not np.isfinite(bounds).all():
        raise ValueError('Nonfinite conditional strength interval')
    return {side: [float(v) for v in bounds[i]] for i, side in enumerate(('home','away'))}


def run(records, baseline_rows, team_ids, season, config, *, strict=False):
    """Nested chronological ablations; output is research only, never promotes."""
    if not baseline_rows or not team_ids:
        raise ValueError('Need a nonempty matched evaluation and team identity list')
    if len({r['fixture_id'] for r in baseline_rows}) != len(baseline_rows):
        raise ValueError('Duplicate evaluation fixture')
    ids = sorted(set(team_ids))
    if any(r['home_team_id'] == r['away_team_id']
           or r['home_team_id'] not in ids or r['away_team_id'] not in ids
           or instant(r['cutoff']) >= instant(r['kickoff']) for r in baseline_rows):
        raise ValueError('Invalid matched fixture identity or cutoff')
    folds = defaultdict(list)
    week_cutoffs = {}
    for row in baseline_rows:
        cutoff = instant(row['cutoff'])
        previous = week_cutoffs.setdefault(row['gameweek'], cutoff)
        if previous != cutoff:
            raise ValueError('Mixed information cutoffs within a gameweek')
        folds[cutoff].append(row)
    rows, decisions = [], []
    buffer = config['strength']['completion_buffer_hours']
    # Strict mode controls both training rows and prior evaluation labels.
    if strict:
        for row in baseline_rows:
            if not row.get('outcome_available_at_utc'):
                raise ValueError('Missing original outcome availability')
            if instant(row['outcome_available_at_utc']) < instant(row['kickoff']) + timedelta(hours=buffer):
                raise ValueError('Outcome availability precedes configured completion buffer')
    for cutoff, fold in sorted(folds.items()):
        choice, n, losses = select_variant(rows, cutoff, buffer, strict=strict)
        known = training_rows(records, cutoff, strict=strict)
        # Fit all declared candidates on the same admissible training rows.
        states = {name:fit(known, cutoff, ids, {**config['strength'], **changes}, season)
                  for name, changes in VARIANTS.items()}
        decisions.append({'cutoff':cutoff.isoformat(), 'gameweek':fold[0]['gameweek'],
                          'selected_for_outer_fold':choice, 'inner_fixtures':n, 'inner_losses':losses})
        for old in fold:
            r = {k:old[k] for k in ('fixture_id','gameweek','kickoff','home_team_id','away_team_id','home_goals','away_goals')}
            if 'outcome_available_at_utc' in old:
                r['outcome_available_at_utc'] = old['outcome_available_at_utc']
            base = summary(score_matrix(old['baseline_home_xg'],old['baseline_away_xg'],0.,config['probability']))
            r['variants'] = {}
            for name, state in states.items():
                rates = state.rates(r['home_team_id'],r['away_team_id'])
                r['variants'][name] = summary(score_matrix(*rates,state.rho,config['probability']))
            r['selected'] = choice
            r['conditional_rate_95_interval'] = rate_uncertainty(states[choice],r['home_team_id'],r['away_team_id'])
            for prefix,values in (('base_',base),('new_',r['variants'][choice])):
                r.update({prefix+k:v for k,v in values.items()})
            rows.append(r)
    scores = {}
    for name in VARIANTS:
        matched = [{**r, **{'candidate_'+k:v for k,v in r['variants'][name].items()}} for r in rows]
        scores[name] = metrics(matched,'candidate_',config)
    model_digest = hashlib.sha256(json.dumps({'strength':config['strength'],'variants':VARIANTS,
                    'min_inner_fixtures':MIN_INNER_FIXTURES,'min_inner_weeks':MIN_INNER_WEEKS},
                    sort_keys=True,separators=(',',':')).encode()).hexdigest()
    return {'status':'research only; no production selection', 'model_research_fingerprint':model_digest,
            'historical_timing':'supplied timestamp checks only; provenance still requires independent certification' if strict else 'uncertified reconstructed development sample',
            'independent_confirmation':False,'production_promotion_allowed':False,
            'fixtures':len(rows),'decisions':decisions,'fixed_variant_metrics':scores,
            'baseline':metrics(rows,'base_',config),'nested_candidate':metrics(rows,'new_',config),
            'paired_cs_interval_development_only':paired_interval(rows,config),'rows':rows,
            'limitations':['Earlier-fold tuning is not an independent forward test.',
                           'Legacy completion buffers are not original availability evidence.',
                           'Conditional rate intervals are not calibrated predictive intervals.',
                           'Manager, transfers, finishing persistence and event-level effects require verified additional feeds.']}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--records',type=Path,required=True)
    parser.add_argument('--baseline',type=Path,required=True)
    parser.add_argument('--bootstrap',type=Path,required=True)
    parser.add_argument('--season',required=True,help='Full season ID, e.g. 2026-2027')
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--strict',action='store_true')
    args = parser.parse_args()
    boot = json.loads(args.bootstrap.read_text())
    result = run(json.loads(args.records.read_text()),json.loads(args.baseline.read_text()),
                 [t['id'] for t in boot['teams']],args.season,load(),strict=args.strict)
    with args.output.open('x') as handle:
        json.dump(result,handle,indent=2,allow_nan=False)


if __name__=='__main__':
    main()
