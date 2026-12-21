"""Fetch observed club xG, never use the research forecast fields in this export."""
import argparse
import json
import math
import os
from collections import defaultdict
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import quote
from urllib.request import Request, urlopen

def fetch(catalog, output):
    token=os.environ["FPL_DATA_READ_TOKEN"]
    config=json.loads(catalog.read_text())
    ref=config["snapshots"]["ref"]
    path=config["snapshots"]["products"]["clubs"]["file"]
    if path!="exports/team_statistics/latest.json":
        raise ValueError("Unexpected club observations catalog path")
    url="https://api.github.com/repos/mukundacity-glitch/MY-FPL-DATA/contents/"+path+"?ref="+quote(ref,safe="")
    req=Request(url,headers={"Authorization":"Bearer "+token,"Accept":"application/vnd.github.raw+json",
                               "User-Agent":"FPL-VORTEX-report/1","X-GitHub-Api-Version":"2022-11-28"})
    with urlopen(req,timeout=30) as response:
        raw=response.read(8*1024*1024+1)
    if len(raw)>8*1024*1024:
        raise ValueError("Club observations size limit")
    doc=json.loads(raw)
    if not isinstance(doc.get("match_observations"),list):
        raise ValueError("Club observations absent")
    output.write_bytes(raw)

def verified_venue_xg(path, fixtures, season, gw, now):
    doc=json.loads(path.read_text())
    meta=doc["metadata"]
    if meta["season"]!=season or meta["schema_version"]!="content-team-statistics-v1":
        raise ValueError("Club observation season/schema mismatch")
    created=datetime.fromisoformat(meta["generated_at"].replace("Z","+00:00"))
    if not created<=now or now-created>timedelta(hours=30):
        raise ValueError("Club observations stale")
    expected={f["id"]:f for f in fixtures if f.get("finished") and f.get("event") and f["event"]<gw}
    rows=[r for r in doc["match_observations"] if r.get("settlement")=="settled" and r.get("gameweek",99)<gw]
    if not expected or len(rows)!=len(expected) or {r["fixture_id"] for r in rows}!=set(expected):
        raise ValueError("Settled observation coverage mismatch")
    accum=defaultdict(list)
    for r in rows:
        f=expected[r["fixture_id"]]
        if (r["home_team_id"],r["away_team_id"],r["home_goals"],r["away_goals"],r["gameweek"])!=(
            f["team_h"],f["team_a"],f["team_h_score"],f["team_a_score"],f["event"]) or r.get("provider_confirmed") is not True:
            raise ValueError("Observed fixture identity mismatch")
        h,a=r["home_xg"],r["away_xg"]
        if any(type(x) not in (int,float) or not math.isfinite(x) or not 0<=x<=40 for x in (h,a)):
            raise ValueError("Observed xG invalid")
        accum[(f["team_h"],True)].append((h,a))
        accum[(f["team_a"],False)].append((a,h))
    return {key:{"venue_xg":sum(x[0] for x in values)/len(values),
                 "venue_xgc":sum(x[1] for x in values)/len(values)} for key,values in accum.items()}

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--catalog",type=Path,required=True);p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    try:
        fetch(a.catalog,a.output)
    except (ValueError,KeyError,OSError) as exc:
        print("Observed xG not available; board will display N/A:",type(exc).__name__)
