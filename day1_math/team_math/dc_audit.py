"""Constrained Dixon–Coles research candidate. Does not replace any selected model."""
from datetime import date
from math import isfinite
import numpy as np
from scipy.linalg import helmert
from scipy.optimize import minimize, minimize_scalar
from scipy.stats import poisson, skellam

EPS=1e-9


def rho_bounds(h,a):
    return max(float(np.max(-1/h)),float(np.max(-1/a)),-.15)+EPS, min(float(np.min(1/(h*a))),.15)-EPS


def factors(h,a,rho,x,y):
    return np.select([(x==0)&(y==0),(x==0)&(y==1),(x==1)&(y==0),(x==1)&(y==1)],
                     [1-h*a*rho,1+h*rho,1+a*rho,1-rho],default=1.0)


def probabilities(h,a,rho):
    """Infinite-support Poisson marginals; exact Skellam H/D/A plus DC correction."""
    h,a=np.broadcast_arrays(np.asarray(h,dtype=float),np.asarray(a,dtype=float))
    if not np.all(np.isfinite(h+a)&(h>0)&(a>0)) or not isfinite(rho):
        raise ValueError("Need positive finite goal rates and finite rho")
    lower=np.maximum(np.maximum(-1/h,-1/a),-.15)+EPS
    upper=np.minimum(1/(h*a),.15)-EPS
    effective=np.clip(rho,lower,upper)
    shift=h*a*effective*np.exp(-h-a)
    wdl=np.stack([skellam.sf(0,h,a)+shift,skellam.pmf(0,h,a)-2*shift,skellam.cdf(-1,h,a)+shift],axis=-1)
    if (not np.all(np.isfinite(wdl)&(wdl>=0))
            or not np.allclose(wdl.sum(axis=-1),1,atol=1e-10,rtol=0)):
        raise ValueError("Dixon–Coles outcome probabilities fail conservation")
    return wdl,np.stack([np.exp(-a),np.exp(-h)],axis=-1),effective


def score_probability(h,a,rho,home,away):
    if type(home) is not int or type(away) is not int or min(home,away)<0:
        raise ValueError("Impossible score")
    _,_,rho=probabilities(h,a,rho)
    return float(poisson.pmf(home,h)*poisson.pmf(away,a)*factors(h,a,rho,np.array(home),np.array(away)))


def fit(history, cutoff, clubs, *, half_life_days, penalty, complexity, previous_clubs):
    if (not isfinite(half_life_days) or half_life_days<=0 or not isfinite(penalty) or penalty<=0
            or complexity not in ("pooled","venue")):
        raise ValueError("Invalid team-model settings")
    # Match date only: embargo the whole cutoff date. Use the preceding seasons with decay.
    # A Helmert basis makes each team block sum exactly to zero and leaves venue intercepts free.
    rows=[m for m in history if date.fromisoformat(m["date_local"])<cutoff]
    if len(rows)<100:
        raise ValueError("Insufficient strictly earlier match results")
    clubs=sorted(set(clubs).union(m[k] for m in rows for k in ("home_club_id","away_club_id")))
    idx={t:i for i,t in enumerate(clubs)}
    contrast=helmert(len(clubs),full=False).T
    width=contrast.shape[1]
    blocks=2 if complexity=="pooled" else 4
    def design(matches):
        home=np.array([idx[m["home_club_id"]] for m in matches])
        away=np.array([idx[m["away_club_id"]] for m in matches])
        h=np.zeros((len(matches),2+blocks*width)); a=h.copy()
        h[:,0]=a[:,1]=1
        h[:,2:2+width]=contrast[home]
        if blocks==2:
            a[:,2:2+width]=contrast[away]
            h[:,2+width:]=contrast[away]; a[:,2+width:]=contrast[home]
        else:
            a[:,2+width:2+2*width]=contrast[away]
            h[:,2+2*width:2+3*width]=contrast[away]
            a[:,2+3*width:]=contrast[home]
        return h,a
    # Clubs absent from the immediately preceding PL season get conservative priors.
    # This uses PL participation only, not unadjusted Championship goal totals.
    current=set(previous_clubs["current"])
    promoted=current-set(previous_clubs["prior"])
    prior=np.zeros(2+blocks*width)
    prior[:2]=np.log([1.55,1.25])
    for j in range(blocks):
        strength=.82 if j<blocks//2 else 1.18
        c=np.array([np.log(strength) if t in promoted else 0 for t in clubs])
        prior[2+j*width:2+(j+1)*width]=contrast.T @ c
    reg=np.diag([12,12]+[penalty]*(blocks*width))
    if blocks==4:
        for j,k in ((0,1),(2,3)):
            for i in range(width):
                a,b=2+j*width+i,2+k*width+i
                reg[a,a]+=20; reg[b,b]+=20; reg[a,b]-=20; reg[b,a]-=20
    h,a=design(rows)
    w=np.array([2**(-(cutoff-date.fromisoformat(m["date_local"])).days/half_life_days) for m in rows])
    x,y=np.array([(m["home_goals"],m["away_goals"]) for m in rows],dtype=int).T
    matrix=np.vstack((h,a)); actual=np.r_[x,y]; weights=np.r_[w,w]
    def objective(theta):
        eta=matrix@theta
        rates=np.exp(eta)
        delta=theta-prior
        return np.sum(weights*(rates-actual*eta))+.5*delta@reg@delta, matrix.T@(weights*(rates-actual))+reg@delta
    sol=minimize(objective,prior,method="L-BFGS-B",jac=True,bounds=[(-4,4)]*len(prior),options={"maxiter":250})
    if not sol.success:
        raise ValueError("Constrained Poisson fit did not converge")
    hg,ag=np.exp(h@sol.x),np.exp(a@sol.x)
    low,high=rho_bounds(hg,ag)
    def dc_loss(rho):
        values=factors(hg,ag,rho,x,y)
        return float(-np.sum(w*np.log(values))+12.5*rho*rho)
    fitted=minimize_scalar(dc_loss,bounds=(low,high),method="bounded")
    if not fitted.success:
        raise ValueError("Dixon–Coles rho did not converge")
    def forecast(matches):
        hs,as_=design(matches)
        return np.exp(hs@sol.x),np.exp(as_@sol.x)
    blocks_decoded=tuple(contrast@sol.x[2+j*width:2+(j+1)*width] for j in range(blocks))
    return forecast,float(fitted.x),dict(fit_rows=len(rows), promoted_prior=sorted(promoted),
                                        block_center_max=max(abs(float(v.sum())) for v in blocks_decoded))
