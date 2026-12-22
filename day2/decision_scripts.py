"""Owner's ordered SELL/HOLD rules and concise, independently timed narration."""
from .zero_stats import numeric, observed_number, status_evidence
from .voice import speak_delivery
import re

LIVE_FIELDS=("status","news","news_added","chance_of_playing_next_round","minutes","starts","form","ep_next",
             "now_cost","cost_change_event","price_change_percent","transfers_out_event","selected_by_percent",
             "yellow_cards","scout_risks","expected_goal_involvements","goals_scored","assists","total_points")

def live_fields(card, official):
    """Use the existing frozen FPL API payload, identity-bound; no new request."""
    if not isinstance(official,dict):return {}
    row=card["player"]
    if any(row.get(k) is None or official.get(k)!=row.get(k) for k in ("id","code","team")):return {}
    return {k:official[k] for k in LIVE_FIELDS if k in official and official[k] is not None}

def last_three(data,manifest,pid):
    recent=[]
    for gw in manifest["finished_gameweeks"][-3:]:
        row=next((r for r in data["history"].get(str(gw),[]) if r["id"]==pid),None)
        if row is None:return {}
        recent.append(row["stats"])
    if len(recent)<3:return {}
    result={}
    for key in ("minutes","starts"):
        v=[numeric(r.get(key)) for r in recent]
        if all(x is not None for x in v):result[key]=sum(v)
    return result

def facts(c,p):
    official=c.get("live_sell_fields",{})
    hub=c.get("player",{})
    observed=p.get("last_appearance_totals",{})
    n=len(p.get("last_appearances",[]))
    status=official.get("status") or hub.get("status") or p.get("squad_status")
    chance=numeric(official.get("chance_of_playing_next_round",hub.get("chance_of_playing_next_round",p.get("availability_flag_pct"))))
    rates=[m.get("fpl_fdr") for w in c.get("upcoming",[]) for m in w.get("matches",[])][:5]
    avg=(sum(rates)/5 if len(rates)==5 and all(type(r) is int and 1<=r<=5 for r in rates) else None)
    goals,assists=numeric(observed.get("goals_scored")),numeric(observed.get("assists"))
    ga=goals+assists if n==5 and goals is not None and assists is not None else None
    xgi=numeric(observed.get("expected_goal_involvements")) if n==5 else None
    forms=numeric(official.get("form",hub.get("form")));ep=numeric(official.get("ep_next",hub.get("ep_next")))
    risk_records=official.get("scout_risks",hub.get("scout_risks",[]))
    risktext=str(risk_records).lower()
    news=str(official.get("news",c.get("availability_evidence",{}).get("news",hub.get("news",""))) or "").strip()
    yellow=numeric(official.get("yellow_cards",hub.get("yellow_cards")))
    risk_confirmed=yellow in (4,9,14) and (
        (isinstance(risk_records,list) and any(isinstance(x,dict) and x.get("property")=="suspension_risk" and "suspension" in str(x.get("notes","")).lower() and "next" in str(x.get("notes","")).lower() for x in risk_records))
        or bool(re.search(r"(one|1|next).*(card|booking|yellow).*(ban|suspension)|(ban|suspension).*(one|1|next).*(card|booking|yellow)",risktext+" "+news.lower())))
    recent=c.get("last_three",{})
    return {"status":status,"chance":chance,"news":news,"avg_fdr":avg,"form":forms,"ep_next":ep,
            "last3_minutes":numeric(recent.get("minutes")),"last3_starts":numeric(recent.get("starts")),
            "last5_starts":numeric(observed.get("starts")) if n==5 else None,"last5_ga":ga,"last5_xgi":xgi,
            "yellow_risk":risk_confirmed,"cost_change":numeric(official.get("cost_change_event",hub.get("cost_change_event"))),
            "price_percent":numeric(official.get("price_change_percent",hub.get("price_change_percent"))),
            "ownership":numeric(p.get("ownership_pct")),"gw_points":numeric(c["next_projection"].get("gameweek_expected_points")),
            "next5_xpts":numeric(c.get("next_five_xpts"))}

def fmt(n,digits=1):
    return f"{n:.{digits}f}"

def decision(verdict,kind,reason,short=None):
    return {"verdict":verdict,"kind":kind,"reason":reason,"short_reason":short or reason}

def sell_decision(f,context=None):
    """First matching trigger. No known personal transfer -> conditional hit advice."""
    if context and context.get("hit_points")==4:
        alt=numeric(context.get("replacement_next5_xpts"))
        if alt is not None and f["next5_xpts"] is not None and alt-f["next5_xpts"]<4:
            return decision("HOLD","hit","The gain doesn't cover the four-point hit.")
    s,ch,news=f["status"],f["chance"],f["news"]
    form,ep,avg=f["form"],f["ep_next"],f["avg_fdr"]
    if s in ("i","s","u") or (ch is not None and ch<=50):
        short={"i":"He's flagged injured; he may not play.","s":"He's suspended. Check his return.","u":"He's unavailable; he may not play."}.get(s)
        if short is None:short=f"He's only got a {fmt(ch,0)} percent chance of playing."
        return decision("SELL","unavailable",f"He's flagged: {news}. He may not play." if news else short,short)
    if s=="a" and f["last3_starts"]==0 and f["last3_minutes"] is not None and f["last3_minutes"]<90:
        text=(f"He's lost his starting place, with {fmt(f['last3_minutes'],0)} minutes over three settled gameweeks." if f["last3_minutes"] else "He hasn't played in the last three settled gameweeks.")
        return decision("SELL","minutes",text,"He's not starting and has limited recent minutes.")
    if avg is not None and ep is not None and avg>=4 and ep<4:
        return decision("SELL","fixtures",f"His next five average {fmt(avg)} difficulty, and FPL projects only {fmt(ep)} next round.")
    if form is not None and ep is not None and form<=2 and ep<=3:
        return decision("SELL","form",f"His form is {fmt(form)} and the FPL projection is only {fmt(ep)}.")
    ga,xgi=f["last5_ga"],f["last5_xgi"]
    if ga is not None and xgi is not None and ga-xgi>=2:
        underlying=observed_number(xgi,1)
        text=f"He's scored or set up {fmt(ga,0)} goals but has {underlying} expected goal involvements. Sell high." if underlying else f"He's scored or set up {fmt(ga,0)} goals despite limited underlying chances. Sell high."
        return decision("SELL","overperformance",text,"Recent goals and assists are ahead of his underlying chances.")
    if f["yellow_risk"]:
        return decision("WATCH","yellow","He's one yellow card from a suspension. Keep him unless the ban risk bothers you.","One booking from a ban; wait.")
    if ch==75:
        return decision("WATCH","doubt","He has a 75 percent chance of playing, so wait for team news.","75 percent chance of playing; wait.")
    if s=="a" and f["last3_starts"] is not None and f["last3_starts"]>0 and form is not None and ep is not None:
        return decision("HOLD","baseline",f"He's fit, starting, form is {fmt(form)}, and FPL projects {fmt(ep)}. No data says to sell.","He's starting; no confirmed sell trigger.")
    return decision("HOLD","unconfirmed","No confirmed sell trigger. Wait for team news if evidence is missing.","No confirmed sell trigger.")

def hold_decision(f,context=None):
    s,ch,starts,avg,ep,form=f["status"],f["chance"],f["last5_starts"],f["avg_fdr"],f["ep_next"],f["form"]
    # A known adverse trigger disqualifies HOLD; a missing field cannot establish
    # that both of the user's exclusion rules passed.
    complete=(avg is not None and ep is not None and form is not None)
    gate=s=="a" and ch in (None,100) and starts is not None and starts>=3 and complete and not(avg>=4 and ep<4) and not(form<=2 and ep<=3)
    if not gate:
        d=sell_decision(f,context)
        if d["kind"] in ("baseline","unconfirmed") and not complete:
            return decision("WATCH","unconfirmed","Hold evidence is incomplete. Wait for team news.","Wait for team news.")
        return d
    if starts>=4:return decision("HOLD","role",f"he's started {fmt(starts,0)} of the last five")
    if avg<=3:return decision("HOLD","fixtures",f"his next five average only {fmt(avg)} difficulty")
    if f["last5_xgi"] is not None and f["last5_ga"] is not None and f["last5_xgi"]>0 and f["last5_xgi"]>=f["last5_ga"]:
        return decision("HOLD","underlying",f"his {observed_number(f['last5_xgi'],1)} expected goal involvements back up the returns")
    if form>=4 or ep>=4:return decision("HOLD","form",f"his form is {fmt(form)} and the FPL projection is {fmt(ep)}")
    if f["cost_change"] is not None and f["cost_change"]>0:return decision("HOLD","price","his price is rising")
    if f["ownership"] is not None and f["ownership"]<10:return decision("HOLD","differential",f"only {fmt(f['ownership'])} percent own him")
    return sell_decision(f,context)

def price_note(f):
    cost,percent=f["cost_change"],f["price_percent"]
    if cost is not None and cost<0:return "His price has fallen; waiting risks further value."
    if percent is not None and percent<=-90:return "His price-drop risk is high."
    if cost is not None and cost>0:return "His price has risen; check your sale value."
    if percent is not None and percent>=90:return "His price-rise risk is high."
    return ""

def fixture_pair(c):
    labels=[]
    for wk in c.get("upcoming",[]):
        for m in wk["matches"]:
            # Opponent and venue are canonical; no fabricated fixture if absent.
            labels.append(m["opponent"]+(" home" if m["home"] else " away"))
    return labels[:2]

def spoken(text):return speak_delivery(" ".join(text.split()))

def word_count(s):return len(s.replace("-"," ").split())

def budget(versions,target):
    # Limit candidate length before synthesizing; actual provider duration is
    # rechecked by the runner. Shorter variants never change the verdict.
    unique=list(dict.fromkeys(spoken(v) for v in versions if v.strip()))
    short=[v for v in unique if word_count(v)<=target]
    return sorted(short or unique,key=word_count,reverse=True)

SELL_OPEN=(
    "Sell {r}. {name}, {position}, valued at {price} million.",
    "Sell {r} is {name}, currently at {price} million.",
    "Number {r} on the sell list: {name} at {price} million.",
    "Sell {r}. Let's look at {name}, sitting at {price} million.",
    "Sell {r} is {name}, priced at {price} million.",
    "Sell {r}. Checking {name} at {price} million.",
    "Sell {r}: {name}, a {position} at {price} million.",
    "Sell {r}. {name} is up next, at {price} million.",
    "Sell {r} is {name}, valued at {price} million.",
    "Last one, sell {r}: {name} at {price} million.",
)
SELL_VERDICT=("The verdict is","My call is","Verdict:","The data says","The numbers say","Final call:","My verdict is","The call is","The data suggests","The final verdict is")
SELL_FIX=("Next up:","The next two matches:","His schedule starts with","Matches ahead:","Next, he faces","The run starts with","He plays","Fixtures:","The next two:","He faces")
SELL_CLOSE=("If a hit costs more than the gain, hold.","Only move for real projected gains.","Don't pay for a small upgrade.","If the gain doesn't cover a minus four, keep him.","Move only if it upgrades your team.","Skip a swap that costs you points.","The gain must beat the four-point cost.","A sideways swap with a hit isn't worth it.","Sell only for a clear gain.","If the hit outweighs the gain, hold.")
HOLD_OPEN=("Hold {r}: {name}, {price} million.","Hold {r} is {name}, at {price} million.","Number {r} to keep: {name}.","Hold {r}, {name}, valued at {price} million.","Hold {r}: {name}.","Hold {r} is {name}, {price} million.","Hold {r}: {name}, a {position} worth keeping.","Hold {r}, {name}, at {price} million.","Hold {r} is {name}.","Last one, hold {r}: {name}, {price} million.")
HOLD_KEEP=("Keep him, because","Stay with him, since","Roll with him, as","Stick with him, as","Keep him, because","Stay with him, since","Roll with him, as","Stick with him, since","Keep him, as","Stay with him, because")
HOLD_PROJ=("I project","That's","My model says","I'm projecting","Expect around","The model gives","That's","I project","My numbers say","The projection is")
HOLD_CLOSE=("No minus four.","Save the transfer.","Don't pay for a swap.","Skip the minus four.","Bank the transfer.","No points hit.","Don't pay for a lateral move.","Avoid a minus four.","Roll the free transfer.","Save it.")

def compact_verdict(d,rank):
    v=d["verdict"]
    if v=="SELL":return ("sell","move on","cash out","drop","let go","exit","sell","move on","cash out","let go")[rank-1]
    if v=="WATCH":return ("watch","wait","watch","wait","watch","wait","watch","wait","watch","wait")[rank-1]
    return ("hold","keep","stay patient","stand pat","roll with him","hold","keep","stay patient","stand pat","hold")[rank-1]

def sale_variants(c,p,rank,limit=18,override=None):
    f=facts(c,p);d=override or sell_decision(f);i=rank-1
    price=fmt(p["price_m"]);name=p["spoken_name"];pos=c["position_name"].lower()
    opener=SELL_OPEN[i].format(r=rank,name=name,price=price,position=pos) if c["category"]=="SELL" else f"Hold review {rank}: {name}, {price} million."
    short_open=f"Sell {rank}: {name}, {price} million." if c["category"]=="SELL" else f"Hold review {rank}: {name}."
    minimum_open=f"{c['category'].title()} {rank}, {name}: {compact_verdict(d,rank)}."
    label=compact_verdict(d,rank)
    v=f"{SELL_VERDICT[i]} {label}."
    # Different expressions for the same causal evidence, not different verdicts.
    replacements=[("flagged","flagged"),("flagged","listed with news"),("flagged","carrying an issue"),("flagged","showing a concern")]
    reason=d["reason"].replace("flagged",replacements[i%4][1])
    for src,opts in (("form",("form","recent output","points trend","run of results")),("FPL projection",("FPL projection","FPL forecast","expected points figure","outlook"))):
        reason=reason.replace(src,opts[i%4])
    fixtures=fixture_pair(c)
    fix=f"{SELL_FIX[i]} "+(" then ".join(fixtures))+"." if fixtures else ""
    note=price_note(f)
    close=SELL_CLOSE[i]
    opts=[
        " ".join((opener,v,reason,note,fix,close)),
        " ".join((short_open,v,reason,fix,close)),
        " ".join((short_open,v,d["short_reason"],note,fix,close)),
        " ".join((short_open,v,d["short_reason"],fix,close)),
        " ".join((short_open,v,d["short_reason"],fix,"No hit for a small gain.")),
        " ".join((minimum_open,d["short_reason"],fix,"No hit for a small gain.")),
        " ".join((minimum_open,d["short_reason"],"No hit for a small gain.")),
    ]
    return d,budget(opts,44 if limit==18 else 27)

def hold_variants(c,p,rank):
    f=facts(c,p);d=hold_decision(f);i=rank-1
    if d["kind"] in ("unavailable","hit","minutes","overperformance","yellow","doubt","unconfirmed","baseline") or d["verdict"]!="HOLD":
        return sale_variants(c,p,rank,limit=12,override=d)
    name=p["spoken_name"];price=fmt(p["price_m"]);position=c["position_name"].lower()
    reason=d["reason"]
    if d["kind"]=="role":
        starts=fmt(f["last5_starts"],0)
        reason=(f"he's started {starts} of the last five",f"he's started {starts} of his last five games",f"he's made {starts} starts in five",(f"he has {starts} starts from five"),f"he started {starts} of five")[i%5]
    pts=f["gw_points"]
    projection=""
    if pts is not None:
        x=fmt(pts)
        projection=(f"I project {x} points.",f"That's {x} expected points this week.",f"My model says {x} points.",f"I'm projecting {x} points.",
                    f"Expect around {x} points in gameweek {c['next_gameweek']}.",f"The model gives {x} points.",f"That's {x} projected points.",
                    f"I project {x} points.",f"My numbers say {x} points this week.",f"The projection is {x} points.")[i]
    note="One booking from a ban." if f["yellow_risk"] else ""
    close="" if note else HOLD_CLOSE[i]
    opener=HOLD_OPEN[i].format(r=rank,name=name,price=price,position=position)
    opts=[
        " ".join((opener,f"{HOLD_KEEP[i]} {reason}.",projection,note,close)),
        " ".join((f"Hold {rank}: {name}.",f"{HOLD_KEEP[i]} {reason}.",projection,note,close)),
        " ".join((f"Hold {rank}, {name}: hold, because {reason}.",projection,note,close)),
        " ".join((f"Hold {rank}, {name}: hold, because {reason}.",projection,note)),
        " ".join((f"Hold {rank}, {name}: hold, because {reason}.",note)),
    ]
    return d,budget(opts,28)
