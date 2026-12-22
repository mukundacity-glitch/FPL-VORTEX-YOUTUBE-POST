"""Narrate verified missing/zero recent stats without fabricating an explanation."""
from datetime import datetime, timezone
import math
import re

FIELDS=("total_points","expected_goal_involvements","minutes","starts")

def numeric(value):
    if isinstance(value,bool) or value in (None,""):return None
    try:
        result=float(value)
        return result if math.isfinite(result) else None
    except (TypeError,ValueError):return None

def observed_number(value,digits=0):
    value=numeric(value)
    if value is None or value==0:return None
    # Never round a real, positive small underlying number down to "zero".
    while digits<5 and round(value,digits)==0:digits+=1
    return f"{value:.{digits}f}" if round(value,digits)!=0 else None

def ordinal(minute):
    from .voice import number
    words=number(int(minute)).split()
    last=words[-1]
    special={"one":"first","two":"second","three":"third","five":"fifth","eight":"eighth","nine":"ninth","twelve":"twelfth"}
    words[-1]=special.get(last,last[:-1]+"ieth" if last.endswith("y") else last+"th")
    return " ".join(words)

def qualitative_news(card, official):
    """Current frozen FPL news is qualitative only; numeric card inputs remain hub-only."""
    if not isinstance(official,dict):return {}
    player=card["player"]
    if any(player.get(k) is None or official.get(k)!=player.get(k) for k in ("id","code","team")):return {}
    return {"news":str(official.get("news") or ""),"status":official.get("status"),"news_added":official.get("news_added")}

def status_evidence(c,p):
    raw=c.get("player",{})
    news=c.get("availability_evidence",{})
    text=str(news.get("news") or raw.get("news") or "").casefold()
    current=news.get("status") or p.get("squad_status")
    issued=news.get("news_added") or raw.get("news_added")
    window=c.get("recent_window_start")
    if text and issued and window and current=="a":
        try:
            dt=datetime.fromisoformat(str(issued).replace("Z","+00:00"))
            cutoff=datetime.fromisoformat(str(window).replace("Z","+00:00"))
            if dt.utcoffset() is None:dt=dt.replace(tzinfo=timezone.utc)
            if cutoff.utcoffset() is None:cutoff=cutoff.replace(tzinfo=timezone.utc)
            if dt<cutoff:text=""
        except (ValueError,TypeError):
            text=""
    previous=raw.get("status_history",[])
    target=c["next_gameweek"]
    if not isinstance(previous,list):previous=[]
    recent=[r.get("status") for r in previous if isinstance(r,dict) and type(r.get("gameweek")) is int and target-5<=r["gameweek"]<target]
    return text,current,recent

def reason(c,p):
    obs=p.get("last_appearance_totals",{})
    minutes=numeric(obs.get("minutes"));starts=numeric(obs.get("starts"))
    n=len(p.get("last_appearances",[]))
    text,status,history=status_evidence(c,p)
    low=(minutes is not None and minutes<90) or starts==0
    injury_words=re.search(r"\b(injur\w*|knock|hamstring|ankle|knee|calf|groin|muscle|fitness doubt)\b",text)
    explicit_return=re.search(r"\b(returned|back from|recovered|back in training|fit again)\b",text)
    # Current injury/doubt is not evidence of an already completed return.
    if low and (injury_words or any(x in ("i","d") for x in history) or status in ("i","d")):
        if status=="a" and (explicit_return or (any(x in ("i","d") for x in history) and minutes is not None and minutes>0)):
            return "He's only just back from injury, so his recent numbers don't show what he can do."
        return "He's had an injury or fitness concern, so his recent numbers need context."
    if minutes is not None and minutes>0 and starts==0:
        actual=[m.get("substitution_minute") for m in p.get("last_appearances",[]) if m.get("starts")==0 and type(m.get("substitution_minute")) is int and 0<m["substitution_minute"]<=130]
        if actual:
            pre="He's just returned and came off the bench" if explicit_return and status=="a" else "He came off the bench"
            return f"{pre} in the {ordinal(actual[-1])} minute, so he's still building his minutes."
        return "He's been coming off the bench, so he's still building his minutes."
    if re.search(r"\b(suspension|suspended|ban|banned)\b",text) or status=="s":
        if re.search(r"\b(missed|served|returned|back from|completed)\b",text) or ("s" in history and status=="a"):
            return "He missed recent games through suspension, so his form isn't a fair test."
        return "He has a suspension concern, so check when he's available again."
    if status=="a" and low and starts==0:
        if n and minutes is not None:
            return "He's been rotated out of the starting eleven lately, so the recent numbers are thin."
        return "He hasn't been starting recently, so the recent numbers are thin."
    season_mins=numeric(p.get("settled_totals",{}).get("minutes"))
    if re.search(r"\b(joined|new signing|signed for)\b",text) and (low or (season_mins is not None and season_mins<90)):
        return "He's new to the side and still working his way in."
    if (minutes is not None and minutes<90) or (season_mins is not None and season_mins<90):
        return "He's had very little game time lately."
    if minutes is None:
        return "His recent match evidence is incomplete."
    # For established players, a zero xGI or points tally is not evidence of lost minutes.
    return "He's been getting game time, but the recent returns need context."

def return_note(c,p):
    _,status,_=status_evidence(c,p)
    chance=numeric(p.get("availability_flag_pct"))
    pr=c.get("next_projection",{})
    minutes=numeric(pr.get("expected_minutes"));prob=numeric(pr.get("start_any_probability"))
    if status=="d" or (status not in ("i","s","u") and chance is not None and chance<100):return "He's a doubt, so wait for team news."
    if status=="i":return "He's currently injured, so wait for team news."
    if status=="s":return "Check the suspension return date before making a move."
    if status=="u":return "He's currently unavailable, so wait for confirmation."
    if status=="a" and minutes is not None and minutes>=60 and prob is not None and prob>=0.7:return "He's available and expected to start."
    return "Check the latest team news before making a decision."

def recent_line(c,p,wording="scored",xgi_label="expected goal involvements"):
    obs=p.get("last_appearance_totals",{})
    vals=[observed_number(obs.get(k),1 if k=="expected_goal_involvements" else 0) for k in FIELDS]
    n=len(p.get("last_appearances",[]))
    if n and all(v is not None for v in vals):
        points,xgi,minutes,starts=vals
        if wording=="delivered":
            return f"Over his last {n} completed {'game' if n==1 else 'games'} he's delivered {points} points and {xgi} {xgi_label}, across {minutes} minutes and {starts} starts."
        return f"Over his last {n} completed {'game' if n==1 else 'games'} he's scored {points} points, with {xgi} {xgi_label}, across {minutes} minutes and {starts} starts."
    season=p.get("settled_totals",{})
    points=observed_number(season.get("total_points"))
    xgi=observed_number(season.get("expected_goal_involvements"),1)
    totals=[]
    if points is not None:totals.append(f"{points} points")
    if xgi is not None:totals.append(f"{xgi} {xgi_label}")
    fallback="Across the full season he has "+" and ".join(totals)+"." if totals else "His settled season returns are too limited to give a useful comparison."
    return " ".join((reason(c,p),fallback,return_note(c,p)))
