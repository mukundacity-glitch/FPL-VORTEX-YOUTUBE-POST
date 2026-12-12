"""Negative-binomial DEFCON challenger, conditional on fixture minutes."""
from math import isfinite
import numpy as np
from scipy.stats import nbinom, poisson
from scipy.optimize import minimize_scalar


def count_tail(mean,alpha,threshold):
    if (not all(isfinite(x) for x in (mean,alpha)) or mean<0 or alpha<0
            or type(threshold) is not int or threshold<1):
        raise ValueError("Invalid count distribution")
    if mean==0:
        return 0.
    if alpha<1e-7:
        return float(poisson.sf(threshold-1,mean))
    r=1/alpha
    return float(nbinom.sf(threshold-1,r,r/(r+mean)))


def fit_dispersion(y,means):
    """Fit on earlier settled fixture counts only; means must be out-of-sample."""
    y,means=np.asarray(y,float),np.asarray(means,float)
    if (y.ndim!=1 or y.shape!=means.shape or len(y)<30
            or not np.isfinite(y).all() or not np.isfinite(means).all()
            or (y<0).any() or (y!=np.floor(y)).any() or (means<0).any()
            or ((means==0)&(y>0)).any() or not (means>0).any()):
        raise ValueError("Insufficient or incompatible count evidence")
    keep=means>0
    y,means=y[keep],means[keep]
    if len(y)<30:
        raise ValueError("Insufficient nonzero-exposure observations")
    baseline=-float(poisson.logpmf(y,means).sum())
    def loss(logalpha):
        r=np.exp(-logalpha)
        return -float(nbinom.logpmf(y,r,r/(r+means)).sum())
    fit=minimize_scalar(loss,bounds=(-14,3),method="bounded")
    if not fit.success or not isfinite(fit.fun):
        raise ValueError("Dispersion fit failed")
    return float(np.exp(fit.x)) if fit.fun<baseline else 0.


def defcon_probability(rate_per90,alpha,threshold,minutes_pmf):
    """Mix conditional count tails over original minutes PMF, including DNP."""
    rows=list(minutes_pmf)
    if (not rows or not isfinite(rate_per90) or rate_per90<0
            or any(not isfinite(m) or not isfinite(p) or not 0<=m<=90 or not 0<=p<=1 for m,p in rows)
            or abs(sum(p for _,p in rows)-1)>1e-9):
        raise ValueError("Invalid minutes distribution")
    return sum(p*count_tail(rate_per90*m/90,alpha,threshold) for m,p in rows)
