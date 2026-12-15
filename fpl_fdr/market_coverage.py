"""Market-only coverage from the existing single odds response.

Independent bookmaker aggregation, with alternative totals lines or a
three-way-only fit if no fresh total is available. Never use VORTEX priors.
The incumbent odds collector and model weights remain unchanged.
"""
from datetime import datetime
from collections import defaultdict
from math import isfinite
import numpy as np
from .odds import devig
from .schedule import instant

ALIASES={
    "afc bournemouth":"bournemouth",
    "brighton hove albion":"brighton and hove albion",
    "brighton and hove":"brighton and hove albion",
    "coventry":"coventry city",
    "hull":"hull city",
    "ipswich":"ipswich town",
    "manchester utd":"manchester united",
    "aston villa fc":"aston villa",
}

def collect_board(feed, teams, events, fixtures, now, config, normalise):
    """Use the same fetched payload, never a second billable request."""
    future=[e["id"] for e in events if not e.get("finished") and e.get("deadline_time")
            and instant(e["deadline_time"])>now]
    gw=min(future,default=None)
    targets={f["id"]:f for f in fixtures if f.get("event")==gw and not f.get("started") and not f.get("finished")}
    status={fid:"event_not_matched" for fid in targets}
    if feed is None or feed.stale:
        return {},{fid:"fresh_feed_unavailable" for fid in targets}
    observed=max(now,instant(feed.as_of_utc))
    def norm(name):
        value=normalise(name)
        return ALIASES.get(value,value)
    clubs={}
    for team in teams:
        key=norm(team["name"])
        if key in clubs:raise ValueError("Ambiguous official market team identity")
        clubs[key]=team["id"]
    matched=defaultdict(list)
    for event in feed.data:
        try:
            h,a=clubs.get(norm(event["home_team"])),clubs.get(norm(event["away_team"]))
            kickoff=instant(event["commence_time"])
            hits=[fid for fid,f in targets.items() if f["team_h"]==h and f["team_a"]==a
                  and f.get("kickoff_time") and abs((instant(f["kickoff_time"])-kickoff).total_seconds())<=config["kickoff_tolerance_seconds"]]
            if len(hits)==1 and kickoff>observed:
                matched[hits[0]].append(event)
        except (KeyError,ValueError,TypeError):
            continue
    result={}
    for fid,evs in matched.items():
        if len(evs)!=1:
            status[fid]="ambiguous_provider_events";continue
        event=evs[0];h2h={};totals=defaultdict(dict)
        for book in event["bookmakers"]:
            key=book.get("key") or book.get("title")
            if not key:continue
            for market in book.get("markets",[]):
                try:
                    stamp=instant(market.get("last_update") or book["last_update"])
                    if not 0<=(observed-stamp).total_seconds()<=config["max_age_seconds"]:continue
                    if market["key"]=="h2h":
                        prices={norm(x["name"]):x["price"] for x in market["outcomes"]}
                        probs=devig([prices[norm(event["home_team"])],prices[norm("Draw")],prices[norm(event["away_team"])]])
                        if key not in h2h or stamp>h2h[key][1]:h2h[key]=(probs,stamp)
                    elif market["key"]=="totals":
                        by_line=defaultdict(dict)
                        for x in market["outcomes"]:
                            point=float(x["point"])
                            if not isfinite(point) or not .5<=point<=8.5 or point%1!=.5:continue
                            by_line[point][x["name"].lower()]=x["price"]
                        for point,prices in by_line.items():
                            if not {"over","under"}<=prices.keys():continue
                            over=float(devig([prices["over"],prices["under"]])[0])
                            if key not in totals[point] or stamp>totals[point][key][1]:
                                totals[point][key]=(over,stamp)
                except (KeyError,ValueError,TypeError):
                    continue
        if not h2h:
            status[fid]="no_fresh_three_way_market";continue
        p=np.median([v[0] for v in h2h.values()],axis=0)
        p/=p.sum()
        stamps=[v[1] for v in h2h.values()]
        line=None;total_books=0;method="1X2_ONLY"
        if totals:
            # Prefer the standard 2.5 line. Otherwise admit only half-goal
            # lines, not Asian push/quarter-line markets.
            line=min(totals,key=lambda x:(abs(x-config["total_line"]),-len(totals[x]),x))
            p=np.append(p,np.median([v[0] for v in totals[line].values()]))
            stamps.extend(v[1] for v in totals[line].values())
            total_books=len(totals[line])
            method="1X2_AND_TOTALS"
        result[fid]={"probabilities":p.tolist(),"as_of_utc":min(stamps).isoformat(),
                     "books":len(h2h),"total_books":total_books,"total_line":line,
                     "method":method}
        status[fid]="accepted_"+method.lower()
    return result,status
