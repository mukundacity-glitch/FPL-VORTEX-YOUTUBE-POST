"""Current-season dynamic attack/defence challenger; no production promotion."""
from math import isfinite, exp
import numpy as np
from .dc_audit import probabilities


class DynamicTeamStrength:
    """Joint latent attack/defence random walk, Poisson extended Kalman update.

    Team identities are stable IDs. Advance by elapsed weeks, never by an
    unplayed fixture. The posterior log-rate mean differs from the mean rate.
    """
    def __init__(self, teams, *, mu=.25, home=.25, q=.002, p0=.25):
        self.teams=tuple(sorted(teams))
        if (not self.teams or len(set(self.teams))!=len(self.teams)
                or not all(isfinite(x) for x in (mu,home,q,p0)) or q<0 or p0<=0):
            raise ValueError("Invalid team state parameters")
        self.index={t:i for i,t in enumerate(self.teams)}
        self.n=len(self.teams)
        self.mu,self.home,self.q=mu,home,q
        self.m=np.zeros(2*self.n)
        self.P=np.eye(2*self.n)*p0

    def advance(self, weeks):
        if not isfinite(weeks) or weeks<0:
            raise ValueError("Elapsed weeks must be nonnegative")
        self.P+=np.eye(2*self.n)*self.q*weeks

    def _design(self,home,away):
        if home==away:
            raise ValueError("Fixture opponents must differ")
        h,a=self.index[home],self.index[away]
        H=np.zeros((2,2*self.n))
        H[0,h]=1; H[0,self.n+a]=-1
        H[1,a]=1; H[1,self.n+h]=-1
        return H

    def update_match(self,home,away,hg,ag):
        if any(type(g) is not int or g<0 for g in (hg,ag)):
            raise ValueError("Expected settled integral score")
        H=self._design(home,away)
        eta=np.array([self.mu+self.home,self.mu])+H@self.m
        rates=np.exp(eta)
        if not np.isfinite(rates).all() or (rates<=0).any():
            raise ValueError("Unstable predicted goal rates")
        R=np.diag(1/rates)
        K=np.linalg.solve(H@self.P@H.T+R,H@self.P).T
        self.m+=K@((np.array([hg,ag])-rates)/rates)
        # Joint update, Joseph covariance form avoids loss of symmetry/PSD.
        I=np.eye(len(self.m))-K@H
        self.P=I@self.P@I.T+K@R@K.T
        self.P=(self.P+self.P.T)/2

    def log_rate_distribution(self,home,away,*,weeks_ahead=0):
        if not isfinite(weeks_ahead) or weeks_ahead<0:
            raise ValueError("Invalid forecast horizon")
        H=self._design(home,away)
        eta=np.array([self.mu+self.home,self.mu])+H@self.m
        cov=H@self.P@H.T+weeks_ahead*self.q*(H@H.T)
        return eta,cov

    def forecast(self,home,away,*,weeks_ahead=0,rho=0.,draws=512,seed=271828):
        """Average conditional DC probabilities over latent-strength uncertainty."""
        if type(draws) is not int or draws<2:
            raise ValueError("At least two parameter draws required")
        eta,cov=self.log_rate_distribution(home,away,weeks_ahead=weeks_ahead)
        rng=np.random.default_rng(seed)
        samples=np.exp(rng.multivariate_normal(eta,cov,draws,check_valid="raise"))
        # Analytic lognormal marginal means, not exp(mean log rate).
        goals=np.exp(eta+.5*np.diag(cov))
        wdl,cs,_=probabilities(samples[:,0],samples[:,1],rho)
        return dict(goals=goals.tolist(),wdl=wdl.mean(axis=0).tolist(),
                    clean_sheets=cs.mean(axis=0).tolist(),
                    rate_interval_80=np.quantile(samples,[.1,.9],axis=0).tolist())
