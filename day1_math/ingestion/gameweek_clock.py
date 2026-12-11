"""Separate official settlement from forecast targets at the gameweek boundary."""
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path

from .official_team_feed import coherent_pair, coherent_schedule, fetch
from .point_in_time import instant
from ..benchmark.fdr_cycle import _write_once, canonical

HORIZONS = (1,3,5,6,8)


def _fixture_state(fixture, clock):
    """Provisional finishes and overdue kickoffs never count as settled."""
    goals=(fixture["team_h_score"],fixture["team_a_score"])
    if fixture["finished"] is True:
        return "final" if all(type(x) is int and x>=0 for x in goals) else "source_conflict"
    if fixture.get("finished_provisional") is True:
        return "provisional"
    if fixture.get("started") is True:
        return "in_progress"
    if fixture["kickoff_time"] is None:
        return "time_unconfirmed"
    return "overdue_unstarted" if instant(fixture["kickoff_time"])<=clock else "scheduled"


def classify(rounds, target, fixtures, *, observed):
    """Use independent observables after coherent_schedule has validated the input."""
    clock=instant(observed) if isinstance(observed,str) else observed
    groups={gw:[] for gw in rounds}
    unassigned=[]
    for f in fixtures:
        if f["event"] is None:
            unassigned.append(f["id"])
        else:
            groups[f["event"]].append(f)
    rows=[]
    for gw,event in sorted(rounds.items()):
        deadline=instant(event["deadline_time"])
        counts={k:0 for k in ("final","provisional","in_progress","time_unconfirmed",
                              "overdue_unstarted","scheduled","source_conflict")}
        for fixture in groups[gw]:
            counts[_fixture_state(fixture,clock)] += 1
        official=event["finished"] is True and event["data_checked"] is True
        assigned=len(groups[gw])
        complete=bool(official and counts["final"]==assigned and deadline<=clock)
        if official and not complete:
            status="conflicting_finalization"
        elif complete:
            status="complete"
        elif deadline<=clock and all(counts[k]==0 for k in ("time_unconfirmed","overdue_unstarted","scheduled","in_progress","source_conflict")):
            status="awaiting_official_settlement"
        elif deadline<=clock:
            status="in_progress_or_awaiting_fixtures"
        else:
            status="next" if gw==target else "upcoming"
        rows.append(dict(gameweek=gw,deadline_utc=deadline.isoformat(),status=status,official_finalization=official,
                         confirmed_complete=complete,assigned_fixtures=assigned,fixture_statuses=counts))
    complete_rounds=[r["gameweek"] for r in rows if r["confirmed_complete"]]
    through=0
    for row in rows:
        if not row["confirmed_complete"]:
            break
        through=row["gameweek"]
    year=instant(rounds[1]["deadline_time"]).year
    windows=[]
    if target is not None:
        for n in HORIZONS:
            subset=rows[target-1:target-1+n]
            windows.append(dict(horizon_gameweeks=n,gameweeks=[x["gameweek"] for x in subset],
                 assigned_fixtures=sum(x["assigned_fixtures"] for x in subset),
                 fixtures_without_kickoff=sum(x["fixture_statuses"]["time_unconfirmed"] for x in subset),
                 truncated_at_season_end=len(subset)<n))
    return dict(season=f"{year}-{(year+1)%100:02}", checked_at=clock.isoformat(),
                last_consecutive_complete=through or None, last_confirmed_complete=max(complete_rounds, default=None),
                completed_gameweeks=complete_rounds,next_gameweek=target,
                next_deadline_utc=instant(rounds[target]["deadline_time"]).isoformat() if target else None,
                unfinished_after_deadline=[r["gameweek"] for r in rows if not r["confirmed_complete"] and
                        instant(r["deadline_utc"])<=clock],
                unassigned_fixture_ids=sorted(unassigned), forecast_windows=windows,rounds=rows,
                note="Windows use only currently assigned fixtures; they are not future-results or player forecasts")


def report(*, load=fetch, destination=None):
    b,f=coherent_pair(load)
    boot,fixtures=json.loads(b[0]),json.loads(f[0])
    observed=max(b[1],f[1])
    rounds,target=coherent_schedule(boot,fixtures,observed=observed)
    data=classify(rounds,target,fixtures,observed=observed)
    data["sources"]={k:dict(sha256=sha256(v[0]).hexdigest(), observed_at=v[1].isoformat(),effective_at=v[2].isoformat())
                     for k,v in (("bootstrap",b),("fixtures",f))}
    if destination is not None:
        _write_once(Path(destination),canonical(data)+b"\n")
    return data


if __name__=="__main__":
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",type=Path)
    args=parser.parse_args()
    result=report(destination=args.output)
    print(json.dumps({k:v for k,v in result.items() if k!="rounds"},indent=2))
