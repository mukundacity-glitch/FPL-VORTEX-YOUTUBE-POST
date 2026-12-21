"""Recover market-only coverage from the original odds response, without extra API calls."""
from collections import defaultdict
import math
import numpy as np
from .odds import devig
from .schedule import instant

# Exact aliases only. Do not fuzzy-match clubs or infer a fixture from prices.
ALIASES = {"afc bournemouth":"bournemouth", "brighton and hove albion":"brighton",
           "brighton hove albion":"brighton", "brighton and hove":"brighton",
           "tottenham hotspur":"tottenham", "spurs":"tottenham",
           "manchester united":"man utd", "manchester city":"man city",
           "nottingham forest":"nottm forest", "nottingham":"nottm forest",
           "newcastle united":"newcastle", "leeds united":"leeds",
           "coventry city":"coventry", "ipswich town":"ipswich",
           "hull city":"hull", "sunderland afc":"sunderland"}


def recover(feed, teams, fixtures, observed, cfg, normalise):
    """Independent consensus for 1X2 and any half-goal O/U line. No model prior."""
    if feed is None or feed.stale:
        return {}, {"status":"fresh odds feed unavailable", "fixtures":{}}
    def name(value):
        key=normalise(value)
        return ALIASES.get(key,key)
    index={}
    for t in teams:
        key=name(t["name"])
        if key in index:
            raise ValueError("Ambiguous market club alias")
        index[key]=t["id"]
    quotes, diagnostics = {}, {}
    for event in feed.data:
        h,a=index.get(name(event["home_team"])),index.get(name(event["away_team"]))
        kickoff=instant(event["commence_time"])
        matches=[f for f in fixtures if f["team_h"]==h and f["team_a"]==a and
                 f.get("kickoff_time") and not f.get("started") and not f.get("finished") and
                 abs((instant(f["kickoff_time"])-kickoff).total_seconds())<=cfg["kickoff_tolerance_seconds"]]
        if len(matches)!=1 or kickoff<=observed:
            continue
        fid=matches[0]["id"]
        if fid in diagnostics:
            # Ambiguous duplicate events must not silently overwrite a quote.
            quotes.pop(fid,None)
            diagnostics[fid]={"status":"duplicate market event"}
            continue
        h2h=[]; totals=defaultdict(list)
        for book in event.get("bookmakers",[]):
            for m in book.get("markets",[]):
                try:
                    stamp=instant(m.get("last_update") or book["last_update"])
                    if not 0<=(observed-stamp).total_seconds()<=cfg["max_age_seconds"]:
                        continue
                    if m["key"]=="h2h":
                        prices={name(o["name"]):o["price"] for o in m["outcomes"]}
                        fair=devig([prices[name(event["home_team"])],prices[name("Draw")],prices[name(event["away_team"])]])
                        h2h.append((fair,stamp,book.get("key")))
                    elif m["key"]=="totals":
                        lines=defaultdict(dict)
                        for o in m["outcomes"]:
                            line=float(o["point"])
                            if math.isfinite(line) and 0.5<=line<=8.5 and line%1==.5:
                                lines[line][o["name"].lower()]=o["price"]
                        for line,pair in lines.items():
                            if {"over","under"}<=pair.keys():
                                over=float(devig([pair["over"],pair["under"]])[0])
                                totals[line].append((over,stamp,book.get("key")))
                except (KeyError,ValueError,TypeError,OverflowError):
                    continue
        diag={"status":"no fresh complete 1X2","h2h_books":len(h2h),
              "total_lines":{str(k):len(v) for k,v in totals.items()}}
        diagnostics[fid]=diag
        if not h2h:
            continue
        p=np.median([x[0] for x in h2h],axis=0);p/=p.sum()
        # Select the best-supported line; prefer 2.5 when equally supported.
        line=min(totals,key=lambda k:(-len(totals[k]),abs(k-2.5),k)) if totals else None
        selected=totals[line] if line is not None else []
        q={"probabilities":p.tolist()+([float(np.median([x[0] for x in selected]))] if selected else []),
           "total_line":line,"as_of_utc":min(x[1] for x in h2h+selected).isoformat(),
           "books":len(h2h),"total_books":len(selected),
           "method":"1X2 + O/U" if selected else "1X2 ONLY"}
        quotes[fid]=q
        diag["status"]="accepted";diag["selected_line"]=line
    return quotes,{"status":"fresh original response processed","fixtures":diagnostics}
