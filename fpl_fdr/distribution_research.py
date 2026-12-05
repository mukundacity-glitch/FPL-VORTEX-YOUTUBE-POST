"""Research-only goal distributions and predeclared ensemble comparisons.

All outputs are normalized joint score distributions. No production caller.
"""
from __future__ import annotations

import math
import numpy as np
from scipy.special import gammaln
from scipy.stats import nbinom

from .probabilities import score_matrix, summary, calibrated, calibrator
from .temporal import instant
from datetime import timedelta


def matrix(home, away, kind, config, dispersion=None):
    if min(home,away)<=0 or not np.isfinite([home,away]).all():
        raise ValueError('Positive finite rates required')
    if kind=='poisson':
        return score_matrix(home,away,0.,config)
    if kind not in ('independent_gamma','shared_gamma') or dispersion is None or not math.isfinite(dispersion) or dispersion<=0:
        raise ValueError('Unknown distribution or invalid gamma shape')
    k=float(dispersion)
    tail=config['tail_tolerance']
    limit=max(config['min_grid_goals'],int(nbinom.ppf(1-tail/2,k,k/(k+max(home,away))))+1)
    if limit>config['max_grid_goals']:
        raise ValueError('Goal grid tail exceeds configured cap')
    g=np.arange(limit+1)
    if kind=='independent_gamma':
        out=np.outer(nbinom.pmf(g,k,k/(k+home)),nbinom.pmf(g,k,k/(k+away)))
    else:
        x,y=np.meshgrid(g,g,indexing='ij')
        t=k+home+away
        out=np.exp(gammaln(k+x+y)-gammaln(k)-gammaln(x+1)-gammaln(y+1)
                   +k*np.log(k/t)+x*np.log(home/t)+y*np.log(away/t))
    if not np.isfinite(out).all() or out.min()<0 or abs(out.sum()-1)>tail:
        raise ValueError('Invalid or excessively truncated probability mass')
    return out/out.sum()


def mixture(matrices, weights):
    if not matrices or len(matrices)!=len(weights):
        raise ValueError('Need one weight per distribution')
    weights=np.asarray(weights,dtype=float)
    if not np.isfinite(weights).all() or (weights<0).any() or not np.isclose(weights.sum(),1,rtol=0,atol=1e-12):
        raise ValueError('Ensemble weights must be nonnegative and sum to one')
    shapes=[np.asarray(m,dtype=float) for m in matrices]
    if any(m.ndim!=2 or m.shape[0]!=m.shape[1] or not np.isfinite(m).all() or (m<0).any() or not np.isclose(m.sum(),1,rtol=0,atol=1e-9) for m in shapes):
        raise ValueError('Invalid candidate matrix')
    n=max(m.shape[0] for m in shapes)
    result=np.zeros((n,n))
    for m,w in zip(shapes,weights):
        result[:m.shape[0],:m.shape[1]]+=w*m
    return result/result.sum()


def log_score(m, home, away, epsilon=1e-12):
    if any(isinstance(v,bool) or not isinstance(v,int) or v<0 for v in (home,away)):
        raise ValueError('Invalid observed score')
    p=m[home,away] if home<m.shape[0] and away<m.shape[1] else 0.
    return -math.log(max(float(p),epsilon))


def simulations(m, draws, seed):
    if isinstance(draws,bool) or not isinstance(draws,int) or not 1<=draws<=1000000:
        raise ValueError('Invalid simulation count')
    m=mixture([m],[1.])
    rng=np.random.default_rng(seed)
    h,a=np.unravel_index(rng.choice(m.size,size=draws,p=m.ravel()),m.shape)
    return {'draws':draws,'seed':seed,'home_goal_mean':float(h.mean()),
            'away_goal_mean':float(a.mean()),'home_win':float((h>a).mean()),
            'draw':float((h==a).mean()),'away_win':float((h<a).mean()),
            'home_goal_quantiles':[float(x) for x in np.quantile(h,[.05,.5,.95])],
            'away_goal_quantiles':[float(x) for x in np.quantile(a,[.05,.5,.95])]}


VARIANTS={'poisson':('poisson',None),'nb_10':('independent_gamma',10),
          'nb_4':('independent_gamma',4),'shared_10':('shared_gamma',10),
          'shared_4':('shared_gamma',4)}


def evaluate(rows, config):
    """Use matched incumbent rates; calibrate and choose weights on earlier completed folds only."""
    from .backtest import metrics, paired_interval
    if not rows or len({r['fixture_id'] for r in rows})!=len(rows):
        raise ValueError('Need unique matched fixtures')
    folds={}
    for r in rows:
        cutoff=instant(r['cutoff'])
        if instant(r['kickoff'])<=cutoff:
            raise ValueError('Forecast cutoff must precede kickoff')
        folds.setdefault(cutoff,[]).append(r)
    result=[]; decisions=[]
    buffer=config['strength']['completion_buffer_hours']
    for cutoff,fold in sorted(folds.items()):
        prior=[r for r in result if instant(r['kickoff'])+timedelta(hours=buffer)<cutoff]
        # Fixed inverse-loss softmax weights learned only on earlier matched folds.
        if len(prior)>=30 and len({r['gameweek'] for r in prior})>=3:
            losses=np.array([np.mean([r['log_scores'][n] for r in prior]) for n in VARIANTS])
            weights=np.exp(-5*(losses-losses.min()));weights/=weights.sum()
        else:
            weights=np.array([1.,0.,0.,0.,0.])
        probs=[p for r in prior for p in (r['ensemble_raw']['home_cs'],r['ensemble_raw']['away_cs'])]
        outcomes=[y for r in prior for y in (int(r['away_goals']==0),int(r['home_goals']==0))]
        platt=calibrator(probs,outcomes,config['calibration'],config['probability']['epsilon'])
        decisions.append({'cutoff':cutoff.isoformat(),'inner_fixtures':len(prior),
                          'weights':dict(zip(VARIANTS,map(float,weights))),
                          'calibration_observations':platt['observations']})
        for old in fold:
            r=dict(old); h,a=r['baseline_home_xg'],r['baseline_away_xg']
            matrices={n:matrix(h,a,k,config['probability'],d) for n,(k,d) in VARIANTS.items()}
            r['variants']={n:summary(m) for n,m in matrices.items()}
            r['log_scores']={n:log_score(m,r['home_goals'],r['away_goals']) for n,m in matrices.items()}
            joint=mixture(list(matrices.values()),weights)
            r['ensemble_raw']=summary(joint)
            final=calibrated(joint,platt,config['probability'])
            r['ensemble_score_log_loss']=log_score(final,r['home_goals'],r['away_goals'])
            r.update({'base_'+k:v for k,v in r['variants']['poisson'].items()})
            r.update({'new_'+k:v for k,v in summary(final).items()})
            result.append(r)
    variants={}
    for n in VARIANTS:
        data=[{**r,**{'alt_'+k:v for k,v in r['variants'][n].items()}} for r in result]
        variants[n]={**metrics(data,'alt_',config),'joint_score_log_loss':float(np.mean([r['log_scores'][n] for r in result]))}
    return {'status':'reconstructed development research only','production_promotion_allowed':False,
            'fixtures':len(result),'variants':variants,'decisions':decisions,
            'ensemble':{**metrics(result,'new_',config),'joint_score_log_loss':float(np.mean([r['ensemble_score_log_loss'] for r in result]))},
            'paired_cs_interval':paired_interval(result,config),
            'limitations':['Historical rates are reconstructed, not independent evidence.',
                           'No market, lineup or tactical effects are inferred from missing data.']}
