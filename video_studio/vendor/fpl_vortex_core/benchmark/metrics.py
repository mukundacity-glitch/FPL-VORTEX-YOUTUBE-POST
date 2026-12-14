"""Paired metrics on matched outcomes, never imputing missing forecasts."""
import math
import random
from statistics import mean

def mae(pairs):
    return mean(abs(p-y) for p,y in pairs)

def rmse(pairs):
    return math.sqrt(mean((p-y)**2 for p,y in pairs))

def brier(pairs):
    return mean((p-y)**2 for p,y in pairs)

def log_loss(pairs):
    def loss(p,y):
        if not 0 <= p <= 1 or y not in (0,1):
            raise ValueError("Invalid probability/outcome")
        p = min(1-1e-12,max(1e-12,p))
        return -(y*math.log(p)+(1-y)*math.log1p(-p))
    return mean(loss(p,y) for p,y in pairs)

def poisson_deviance(pairs):
    def dev(p,y):
        if not p > 0 or y < 0:
            raise ValueError("Invalid Poisson inputs")
        return 2*(p-y+(y*math.log(y/p) if y else 0))
    return mean(dev(p,y) for p,y in pairs)

def block_ci(blocks, replicates=2000, seed=271828):
    """Each block is a gameweek of paired loss differences (incumbent - candidate)."""
    if len(blocks)<2 or any(not b for b in blocks) or replicates<100:
        raise ValueError("Insufficient paired blocks")
    rng = random.Random(seed)
    n = len(blocks)
    draws = sorted(mean(x for _ in range(n) for x in blocks[rng.randrange(n)]) for _ in range(replicates))
    return draws[int(.025*(replicates-1))], draws[int(.975*(replicates-1))]


def moving_block_ci(blocks, *, horizon=1, replicates=2000, seed=271828):
    """Paired losses by (season, forecast-origin GW); never cross season/gap.

    Resample contiguous overlapping blocks within each season, preserving the
    number of origins per season and all correlated observations per origin.
    Inputs must contain actual finite incumbent-minus-challenger loss values.
    Return None when a season cannot support at least two nonoverlapping blocks.
    """
    if type(horizon) is not int or horizon < 1 or type(replicates) is not int or replicates < 100:
        raise ValueError("Invalid block length or replicates")
    from collections import defaultdict
    seasons = defaultdict(list)
    for (season, gw), losses in sorted(blocks.items()):
        vals = tuple(losses)
        if (not isinstance(season, str) or type(gw) is not int or not 1 <= gw <= 38
                or not vals or any(type(x) not in (int,float) or not math.isfinite(x) for x in vals)):
            raise ValueError("Invalid paired origin block")
        seasons[season].append((gw, sum(vals), len(vals)))
    if not seasons:
        raise ValueError("No paired origins")
    samples = []
    for rows in seasons.values():
        if len(rows) < 2*horizon:
            return None
        windows = [rows[i:i+horizon] for i in range(len(rows)-horizon+1)
                   if rows[i+horizon-1][0]-rows[i][0] == horizon-1]
        covered = {row[0] for window in windows for row in window}
        if covered != {row[0] for row in rows}:
            return None
        # Require two disjoint eligible windows, not merely two overlapping ones.
        if windows[-1][0][0] <= windows[0][-1][0]:
            return None
        samples.append((len(rows), windows))
    rng = random.Random(seed)
    draws = []
    for _ in range(replicates):
        total = count = 0
        for n, windows in samples:
            picked = 0
            while picked < n:
                window = rng.choice(windows)
                for _, loss, size in window[:n-picked]:
                    total += loss
                    count += size
                    picked += 1
        draws.append(total/count)
    draws.sort()
    return draws[int(.025*(replicates-1))], draws[int(.975*(replicates-1))]


def calibration(pairs, *, bins=10):
    """Binary reliability table and sample-weighted expected calibration error."""
    if type(bins) is not int or bins < 2:
        raise ValueError("Invalid calibration bin count")
    buckets = [[] for _ in range(bins)]
    for p,y in pairs:
        if type(p) not in (int,float) or not math.isfinite(p) or not 0 <= p <= 1 or y not in (0,1):
            raise ValueError("Invalid probability/outcome")
        buckets[min(bins-1,int(p*bins))].append((p,y))
    n = sum(map(len,buckets))
    if not n:
        raise ValueError("No calibration observations")
    curve = []
    for i, bucket in enumerate(buckets):
        if bucket:
            curve.append(dict(lower=i/bins, upper=(i+1)/bins, count=len(bucket),
                              predicted=mean(p for p,_ in bucket),
                              observed=mean(y for _,y in bucket)))
    return dict(rows=n, ece=sum(r["count"]*abs(r["predicted"]-r["observed"]) for r in curve)/n,
                reliability=curve)


def multiclass_scores(pairs):
    """H/D/A log loss, unnormalized multiclass Brier and classwise calibration."""
    rows = [(tuple(p),y) for p,y in pairs]
    if not rows or any(type(y) is not int or y not in (0,1,2) or len(p)!=3
                       or any(type(v) not in (int,float) or not math.isfinite(v) or not 0<=v<=1 for v in p)
                       or not math.isclose(sum(p),1.,abs_tol=1e-9,rel_tol=0) for p,y in rows):
        raise ValueError("Invalid match-result distribution")
    return dict(log_loss=mean(-math.log(max(1e-12,p[y])) for p,y in rows),
                brier=mean(sum((v-int(i==y))**2 for i,v in enumerate(p)) for p,y in rows),
                calibration={name:calibration((p[i],int(i==y)) for p,y in rows)
                             for i,name in enumerate(("home","draw","away"))})
