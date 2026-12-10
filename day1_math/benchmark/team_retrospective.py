"""Matched retrospective team model replay; no player accuracy claim."""
from collections import defaultdict
from datetime import timedelta
from math import fsum, log
from statistics import mean
from .metrics import poisson_deviance, moving_block_ci
from ..adapters.day3_team_forecast import calculate_team_forecasts as original
from ..adapters.day3_team_challenger import calculate_team_forecasts as challenger
from ..ingestion.point_in_time import instant


def score(row, home, away):
    p=[float(row[k]) for k in ("home_win_probability","draw_probability","away_win_probability")]
    y=0 if home>away else 2 if away>home else 1
    if any(not 0<=x<=1 for x in p) or abs(fsum(p)-1)>1e-8:
        raise ValueError("Invalid outcome probabilities")
    return dict(log_loss=-log(max(1e-12,p[y])),
        brier=fsum((v-int(i==y))**2 for i,v in enumerate(p)),
        goal_deviance=poisson_deviance([(row["model_lambda_home"],home),
                                       (row["model_lambda_away"],away)]))


def replay(doc, official, *, first_gw=6, models=None):
    """Earlier completed GW observations only; historical corrections may exist."""
    inputs=doc["model_inputs"]
    season,previous=inputs["current_season"],inputs["previous_season"]
    settled=set(inputs["settled_gameweeks"])
    rounds={e["id"]:e for e in official["bootstrap"]["events"]}
    actual=[f for f in official["official_fixtures"] if f["event"] in settled
            and f["finished"] is True and f["kickoff_time"] is not None]
    by_team_date={}
    for f in actual:
        for t in (f["team_h"],f["team_a"]):
            key=(t,instant(f["kickoff_time"]))
            if key in by_team_date:
                raise ValueError("Duplicate official match/team identity")
            by_team_date[key]=f
    blocks={}; losses=defaultdict(list); folds=[]
    models=models or {"original":original,"low_direct_prior":challenger}
    if set(models)!={"original","low_direct_prior"}:
        raise ValueError("Both models required")
    for gw in sorted(g for g in settled if g>=first_gw):
        cutoff=instant(rounds[gw]["deadline_time"])
        training=[]
        for r in inputs["team_match_rows"]:
            when=instant(r["match_date"])
            if when+timedelta(hours=3)>=cutoff:
                continue
            if r["season"]==season:
                f=by_team_date.get((r["team_id"],when))
                if f is None:
                    raise ValueError("Cannot reconcile historical team observation")
                if f["event"]>=gw:
                    continue
            elif r["season"]!=previous:
                raise ValueError("Unexpected historical season")
            training.append(r)
        target=[f for f in actual if f["event"]==gw and instant(f["kickoff_time"])>cutoff]
        if not target:
            continue
        context=[dict(r,context_source_timestamp=cutoff.isoformat())
                 for r in inputs["team_context_rows"]]
        schedule=[dict(id=f["id"],event=gw,team_h=f["team_h"],team_a=f["team_a"],
            kickoff_time=f["kickoff_time"],started=False,finished=False) for f in target]
        paired={}
        for name,fn in models.items():
            result=fn(match_rows=training,context_rows=context,previous_season=previous,
                current_season=season,as_of=cutoff.isoformat(),injuries=[],suspensions=[],
                fixtures=schedule,target_gameweek=gw)
            rows=result["team_probabilities"]
            index={r["fixture_id"]:r for r in rows}
            if len(index)!=len(rows) or set(index)!={f["id"] for f in target}:
                raise ValueError("Unpaired historical predictions")
            paired[name]=[score(index[f["id"]],f["team_h_score"],f["team_a_score"]) for f in target]
            losses[name].extend(paired[name])
        blocks[season,gw]=[a["log_loss"]-b["log_loss"] for a,b in
            zip(paired["original"],paired["low_direct_prior"],strict=True)]
        folds.append(dict(gameweek=gw,fixtures=len(target),training_team_rows=len(training)))
    if not folds:
        raise ValueError("No historical team replay folds")
    summary={name:{k:mean(r[k] for r in rows) for k in rows[0]} for name,rows in losses.items()}
    return dict(scope="retrospective_team_only",folds=folds,fixtures=sum(f["fixtures"] for f in folds),
        scores=summary,paired_log_loss_improvement_ci=moving_block_ci(blocks,horizon=1),
        promotion_allowed=False,limitations=[
            "Historical source may include later corrections; not certified pre-deadline archives.",
            "Three-hour settlement proxy; actual historical publication timestamps unavailable.",
            "Static season roster continuity; historical injuries and news not reconstructed.",
            "No player or decision accuracy claim."])
