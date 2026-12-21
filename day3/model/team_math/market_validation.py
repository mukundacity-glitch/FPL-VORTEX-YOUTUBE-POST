"""Validate complete simple bookmaker markets without initiating a provider request."""
from datetime import timedelta
from math import fsum, isfinite

from ..ingestion.point_in_time import instant


def multiplicative_devig(market, *, home, away, observed_at, max_age=timedelta(minutes=15)):
    """One bookmaker, one timestamp, one mutually exclusive/exhaustive market."""
    observed=instant(observed_at)
    quoted=instant(market["quoted_at"])
    if not all(isinstance(market[k],str) and market[k].strip()
               for k in ("provider","bookmaker","fixture_id")) or not 0<= (observed-quoted).total_seconds() <= max_age.total_seconds():
        raise ValueError("Missing or stale market provenance")
    kind,line=market["market"],market["line"]
    if kind=="h2h" and line is None and home!=away and "Draw" not in (home,away):
        required={home,"Draw",away}
    elif (kind=="totals" and type(line) in (int,float) and isfinite(line)
          and line>=.5 and line%1==.5):
        required={"Over","Under"}
    else:
        raise ValueError("Use settlement-aware methods for integer, Asian or unsupported markets")
    prices={}
    for entry in market["prices"]:
        outcome,price=entry["outcome"],entry["decimal_odds"]
        if (outcome not in required or outcome in prices or type(price) not in (int,float)
                or not isfinite(price) or price<=1):
            raise ValueError("Invalid market outcome or odds")
        prices[outcome]=1/price
    if set(prices)!=required:
        raise ValueError("Market outcomes are incomplete")
    overround=fsum(prices.values())
    return {"method":"basic_multiplicative_not_calibrated",
            "overround":overround-1,
            "probabilities":{name:p/overround for name,p in prices.items()}}
