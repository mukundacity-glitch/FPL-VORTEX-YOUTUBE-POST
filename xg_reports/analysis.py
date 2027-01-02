"""Next-GW editorial boards; canonical verified draft forecasts, official observations."""
from __future__ import annotations
import hashlib
import json
import math
import os
import re
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

NAVY="#142943"
GREEN="#17633E"
RED="#A62C40"
MUTED="#42536A"
ROOT=Path(__file__).resolve().parent

class EditionPending(ValueError):
    """The published forecast has not caught up with official time yet."""

def stamp(v):
    t=datetime.fromisoformat(v.replace("Z","+00:00"))
    if t.utcoffset() is None:
        raise ValueError("Missing timezone")
    return t

def valid_number(v, lo, hi):
    if type(v) not in (int,float) or not math.isfinite(v) or not lo<=v<=hi:
        raise ValueError("Invalid forecast number")
    return float(v)

def load_edition(edition, boot, fixtures, now):
    raw=(edition/"current-predictions.json").read_bytes()
    receipt=json.loads((edition/"receipt.json").read_text())
    if receipt["forecast_sha256"]!=hashlib.sha256(raw).hexdigest():
        raise ValueError("Edition digest mismatch")
    doc=json.loads(raw)
    m=doc["metadata"]
    if receipt["scope"]!="verified_live_draft_no_consumer_activation" or m["scope"]!="fresh_draft_forecast_no_model_promotion":
        raise ValueError("Wrong edition scope")
    for k in ("season","start_gameweek","target_deadline","calculated_at","selected_math"):
        if receipt[k]!=m[k]:
            raise ValueError("Edition receipt mismatch: "+k)
    event=min((e for e in boot["events"] if stamp(e["deadline_time"])>now and not e.get("finished")),
              key=lambda e:stamp(e["deadline_time"]),default=None)
    if event is None:
        raise ValueError("No official upcoming gameweek")
    if event["id"]!=m["start_gameweek"] or stamp(event["deadline_time"])!=stamp(m["target_deadline"]):
        raise EditionPending(f"Edition is for the wrong official upcoming GW: published GW{m['start_gameweek']} "
                             f"({m['target_deadline']}), required GW{event['id']} ({event['deadline_time']})")
    if stamp(m["calculated_at"])>now:
        raise ValueError("Edition calculation is in the future")
    if now-stamp(m["calculated_at"])>timedelta(hours=12):
        raise EditionPending(f"Edition stale or post-deadline: GW{event['id']}, calculated {m['calculated_at']}")
    season_year=stamp(next(e["deadline_time"] for e in boot["events"] if e["id"]==1)).year
    if m["season"]!=f"{season_year}-{(season_year+1)%100:02d}":
        raise ValueError("Edition season differs from official FPL")
    roster={r["player_id"]:(r["player_code"],r["team_id"]) for r in doc["roster"]}
    official={p["id"]:(p["code"],p["team"]) for p in boot["elements"]}
    if roster!=official or len(roster)!=len(doc["roster"]):
        raise ValueError("Official player identities changed")
    target=m["start_gameweek"]
    fpl={f["id"]:(f["event"],f["team_h"],f["team_a"]) for f in fixtures if f.get("event")==target}
    selected=[r for r in doc["tables"]["team_fixture"] if r["gameweek"]==target]
    if not fpl or {r["fixture_id"]:(r["gameweek"],r["home_team_id"],r["away_team_id"]) for r in selected}!=fpl or len(selected)!=len(fpl):
        raise ValueError("Official next GW fixtures differ or unresolved")
    return doc,receipt

def observed(fixtures, teams, gw):
    """Only settled official results; no unplayed fixture enters evidence."""
    data=defaultdict(list)
    for f in fixtures:
        if not f.get("finished") or not f.get("event") or f["event"]>=gw:
            continue
        h,a=f["team_h"],f["team_a"]
        hg,ag=f.get("team_h_score"),f.get("team_a_score")
        if not isinstance(hg,int) or not isinstance(ag,int) or hg<0 or ag<0:
            raise ValueError("Invalid settled score")
        data[h].append((f.get("kickoff_time") or "",True,hg,ag))
        data[a].append((f.get("kickoff_time") or "",False,ag,hg))
    return data

def average(rows,index):
    return sum(r[index] for r in rows)/len(rows) if rows else None

def team_observations(data,team,home):
    all_rows=sorted(data[team],reverse=True)
    venue=[r for r in all_rows if r[1]==home]
    return {"venue_matches":len(venue),"venue_gf":average(venue,2),"venue_gc":average(venue,3),
            "last5_gc":sum(r[3] for r in all_rows[:5]) if len(all_rows)>=5 else None,
            "season_cs":sum(r[3]==0 for r in all_rows),"season_matches":len(all_rows)}

def make_plan(doc,boot,fixtures,club_xg=None):
    gw=doc["metadata"]["start_gameweek"]
    teams={t["id"]:t for t in boot["teams"]}
    data=observed(fixtures,teams,gw)
    club_xg=club_xg or {}
    def evidence(team,home):
        result=team_observations(data,team,home)
        result.update(club_xg.get((team,home),{"venue_xg":None,"venue_xgc":None}))
        return result
    if len(teams)!=20:
        raise ValueError("Expected all 20 clubs")
    sides=[]; totals=defaultdict(lambda:{"goals":0.0,"cs":0.0,"matches":0})
    for r in doc["tables"]["team_fixture"]:
        w=r["gameweek"]
        if not gw<=w<=min(gw+4,38):
            continue
        for side,other,home in (("home","away",True),("away","home",False)):
            t,o=r[side+"_team_id"],r[other+"_team_id"]
            goals=valid_number(r["model_lambda_"+side],0,40)
            cs=valid_number(r[side+"_clean_sheet_probability"],0,1)
            totals[t]["goals"]+=goals
            totals[t]["cs"]+=cs
            totals[t]["matches"]+=1
            if w==gw:
                sides.append({"team_id":t,"opp_id":o,"fixture_id":r["fixture_id"],"team":teams[t]["short_name"],
                    "opponent":teams[o]["short_name"]+" ("+("H" if home else "A")+")",
                    "home":home,"goals":goals,"cs":cs,"win":valid_number(r[side+"_win_probability"],0,1),
                    "attack_fdr":valid_number(r["attack_fdr_"+side],1,5),
                    "defence_fdr":valid_number(r["defence_fdr_"+side],1,5),
                    "own_observed":evidence(t,home),
                    "opponent_observed":evidence(o,not home)})
    if not sides:
        raise ValueError("No resolved forecast fixtures")
    by_team=defaultdict(lambda:{"goals":0.0,"cs":0.0,"fixtures":[]})
    for s in sides:
        t=by_team[s["team_id"]];t["goals"]+=s["goals"];t["cs"]+=s["cs"];t["fixtures"].append(s)
    a_rank=sorted(by_team,key=lambda t:(-by_team[t]["goals"],t))
    d_rank=sorted(by_team,key=lambda t:(-by_team[t]["cs"],t))
    balanced=min(a_rank,key=lambda t:(a_rank.index(t)+d_rank.index(t),a_rank.index(t)))
    roster={p["id"]:p for p in boot["elements"]}
    players=[]
    for row in doc["tables"]["player_gameweek"]:
        if row["gameweek"]!=gw or row["coverage"]!="complete":
            continue
        p=roster[row["player_id"]]
        xp=valid_number(row["analytical_xpts"],-20,400)
        minutes=valid_number(row["expected_minutes"],0,90*row["fixture_count"])
        if p.get("status")!="a" or minutes<60:
            continue
        try:
            obs_xgi90=(float(p["expected_goals"])+float(p["expected_assists"]))*90/int(p["minutes"])
        except (KeyError,ValueError,TypeError,ZeroDivisionError):
            obs_xgi90=None
        players.append({"id":p["id"],"name":p["web_name"],"team_id":p["team"],"team":teams[p["team"]]["short_name"],
                        "position":p["element_type"],"xpts":xp,"xmins":minutes,"price":p["now_cost"]/10,
                        "ownership":float(p["selected_by_percent"]),"xgi90":obs_xgi90})
    players.sort(key=lambda r:(-r["xpts"],-r["xmins"],r["id"]))
    if not players:
        raise ValueError("No available player targets")
    # Long-term ranks use only clubs with every target-week fixture resolved; if
    # any pending fixture could affect a club, omit it from long-term rankings.
    end=min(gw+4,38)
    pending={t for f in doc.get("pending_fixtures",[]) if f.get("event") is None or gw<=f["event"]<=end
             for t in (f["team_h"],f["team_a"])}
    longterm=sorted((dict(v,team=teams[t]["short_name"],team_id=t) for t,v in totals.items() if t not in pending),
                    key=lambda r:(-r["goals"],r["team_id"]))
    return {"gw":gw,"season":doc["metadata"]["season"],"sides":sides,"players":players,
            "attack":a_rank,"defence":d_rank,"balanced":balanced,"by_team":dict(by_team),
            "longterm":longterm,"teams":teams,"end":end}

def opta_rows(payload, plan, now):
    if payload["season"]!=plan["season"] or payload["gameweek"]!=plan["gw"]:
        raise ValueError("Opta edition not for current GW")
    when=stamp(payload["as_of"])
    if not when<=now or now-when>timedelta(days=7):
        raise ValueError("Opta source stale")
    if not payload.get("source"):
        raise ValueError("Opta source provenance required")
    expected={(s["team"],s["opponent"].split()[0]):s for s in plan["sides"] if s["home"]}
    result=[]; seen=set()
    for r in payload["matches"]:
        key=(r["home"],r["away"])
        if key not in expected or key in seen:
            raise ValueError("Opta fixture identity mismatch")
        seen.add(key)
        home=valid_number(r["home_win"],0,1)
        known=[valid_number(r[k],0,1) for k in ("draw","away_win") if r.get(k) is not None]
        if home+sum(known)>1.002 or (len(known)==2 and abs(home+sum(known)-1)>0.002):
            raise ValueError("Opta probability totals invalid")
        s=expected[key]
        result.append({"home":key[0],"away":key[1],"opta":home,"vortex":s["win"],"gap":home-s["win"],
                       "opta_draw":r.get("draw"),"opta_away_win":r.get("away_win"),"source":payload["source"]})
    if seen!=set(expected):
        raise ValueError("Opta fixture coverage incomplete")
    return sorted(result,key=lambda r:-abs(r["gap"]))

def load_opta(plan,now):
    url=os.getenv("OPTA_FORECAST_URL","").strip()
    if url:
        parts=urlsplit(url)
        if parts.scheme!="https" or not parts.hostname or parts.username or parts.password:
            raise ValueError("Unsafe configured Opta feed URL")
        with urlopen(Request(url,headers={"User-Agent":"FPL-VORTEX-report/1"}),timeout=25) as response:
            raw=response.read(1024*1024+1)
        if len(raw)>1024*1024:
            raise ValueError("Opta feed exceeds input limit")
        payload=json.loads(raw)
    else:
        path=ROOT/"opta"/f'{plan["season"]}-gw{plan["gw"]:02}.json'
        if not path.exists():
            return [],"No authorised current Opta feed configured"
        payload=json.loads(path.read_text())
    return opta_rows(payload,plan,now),payload["source"]

def value(v,fmt=".2f"):
    return "N/A" if v is None else format(v,fmt)

def render(n,title,subtitle,columns,rows,notes,footer):
    im,d=n._portrait(title,subtitle)
    # Existing embedded FPL VORTEX header/footer; white content and native portrait output.
    widths=[w for _,w in columns]
    if sum(widths)!=1030 or any(len(row)!=len(columns) for row in rows):
        raise ValueError("Analysis layout columns mismatch")
    x=25
    d.rounded_rectangle((25,264,1055,334),radius=7,fill=NAVY)
    for (label,w) in columns:
        n._txt(d,label,x+4,285,w-8,22,"white",True,"center",minimum=13)
        x+=w
    rh=min(140,1180/max(1,len(rows)))
    for i,row in enumerate(rows):
        y=345+i*rh
        if i%2:
            d.rectangle((25,y,1055,y+rh-3),fill="#F0F5F8")
        x=25
        for j,(cell,w) in enumerate(zip(row,widths)):
            n._txt(d,str(cell),x+6,y+rh/2-17,w-12,28,NAVY if j==0 else GREEN,True,
                   "left" if j==0 else "center",minimum=15)
            x+=w
        d.line((25,y+rh-2,1055,y+rh-2),fill="#CBD5E1")
    y=max(1250,355+len(rows)*rh+24)
    for i,note in enumerate(notes[:4]):
        n._txt(d,note,28,y+i*49,1024,23,MUTED,False,"left",minimum=13)
    n._footer(d,footer)
    return im

def table(n,d,columns,rows,top,height):
    widths=[w for _,w in columns]
    if sum(widths)!=1030 or not rows or any(len(r)!=len(columns) for r in rows):
        raise ValueError("Invalid compact table")
    x=25
    d.rounded_rectangle((25,top,1055,top+57),radius=6,fill=NAVY)
    for (label,w) in columns:
        n._txt(d,label,x+5,top+18,w-10,24,"white",True,"center",minimum=16)
        x+=w
    rh=(height-57)/len(rows)
    for i,row in enumerate(rows):
        y=top+57+i*rh
        d.rectangle((25,y,1055,y+rh-2),fill="#F0F5F8" if i%2 else "#FFFFFF")
        x=25
        for j,(cell,w) in enumerate(zip(row,widths)):
            n._txt(d,str(cell),x+6,y+rh/2-16,w-12,29,NAVY if j==0 else GREEN,True,
                   "left" if j==0 else "center",minimum=18)
            x+=w
        d.line((25,y+rh-2,1055,y+rh-2),fill="#CBD5E1")

def heading(n,d,text,y):
    n._txt(d,text,25,y,1030,34,NAVY,True,"left",minimum=23)

def notes(n,d,lines,y):
    for i,line in enumerate(lines):
        n._txt(d,line,25,y+i*43,1030,25,MUTED,False,"left",minimum=17)

def write_board(n,out,i,im,caption,rows,gw):
    n._portrait_save(im,out/f"Analysis {i}.png",{"data":rows})
    text=n.human_caption(caption,["FPL",f"FPLGW{gw}","FPLVORTEX"])
    if n.x_len(text)>280 or len(re.findall(r"(?<!\w)#\w+",text))!=3:
        raise ValueError("Analysis caption violates X contract")
    (out/f"Analysis {i}.txt").write_text(text+"\n",encoding="utf-8")

def render_boards(n,out,p,receipt,comparison,source,xg_source):
    gw=p["gw"]; season=p["season"]; t=p["teams"]; captain=p["players"][0]
    short=lambda team_id:t[team_id]["short_name"]
    side_a=sorted(p["sides"],key=lambda s:(-s["goals"],s["fixture_id"],s["team_id"]))
    side_d=sorted(p["sides"],key=lambda s:(-s["cs"],s["fixture_id"],s["team_id"]))
    best_a=short(p["attack"][0]);best_d=short(p["defence"][0]);balance=short(p["balanced"])
    sub=f"Premier League {season} | GW{gw} | Pre-deadline estimates"
    footer=["VORTEX live forecast draft • official FPL observations",
            "Forecast "+receipt["calculated_at"][:16].replace("T"," ")+" UTC",
            "Predictions are not guarantees. Ownership is not EO."]
    out.mkdir(parents=True,exist_ok=True)
    # Analysis 1: attacking and defensive evidence in one readable native 4K board.
    im,d=n._portrait("TEAM TARGETS",sub)
    heading(n,d,"ATTACK | PROJECTED GOALS",250)
    ca=[("CLUB / FIXTURE",290),("PROJ xG",185),("OWN xG",185),("OPP xGC",185),("OPP L5 GC",185)]
    ra=[(s["team"]+" "+s["opponent"],value(s["goals"]),value(s["own_observed"]["venue_xg"]),
         value(s["opponent_observed"]["venue_xgc"]),value(s["opponent_observed"]["last5_gc"],".0f")) for s in side_a[:6]]
    table(n,d,ca,ra,303,600)
    heading(n,d,"DEFENCE | CLEAN SHEET PROBABILITY",934)
    cd=[("CLUB / FIXTURE",290),("CS%",185),("OWN GC",185),("OWN xGC",185),("OPP GF",185)]
    rd=[(s["team"]+" "+s["opponent"],f'{s["cs"]:.1%}',value(s["own_observed"]["venue_gc"]),
         value(s["own_observed"]["venue_xgc"]),value(s["opponent_observed"]["venue_gf"])) for s in side_d[:6]]
    table(n,d,cd,rd,987,565)
    notes(n,d,[f"Balanced target: {balance} | Attack: {best_a} | Defence: {best_d}",
       "Observed xG/xGC and GF/GC are venue averages; L5 GC is total.",xg_source],1583)
    n._footer(d,footer)
    write_board(n,out,1,im,f"GW{gw}: {balance} is the balanced target. {best_a} leads team projected goals; {best_d} leads expected clean sheets. Data-led targets, not guarantees.",{"attack":ra,"defence":rd},gw)
    # Analysis 2: top eligible player estimates, no independent-model substitution.
    im,d=n._portrait("PLAYER TARGETS",sub)
    heading(n,d,"CAPTAINCY & AVAILABLE PLAYERS",250)
    n._txt(d,f'{captain["name"]}  |  {captain["xpts"]:.2f} xPts  |  {captain["xmins"]:.0f} xMins',
           25,308,1030,40,GREEN,True,"left",minimum=26)
    cp=[("PLAYER / CLUB",310),("£M",125),("xPTS",160),("xMINS",150),("xGI/90",150),("OWN%",135)]
    rp=[(r["name"]+" "+r["team"],f'{r["price"]:.1f}',value(r["xpts"],".2f"),value(r["xmins"],".0f"),
          value(r["xgi90"]),value(r["ownership"],".1f")) for r in p["players"][:10]]
    table(n,d,cp,rp,389,1070)
    notes(n,d,["VORTEX xPts/xMins; official observed season xGI/90 and ownership.",
       "Available players with at least 60 projected minutes; no flagged-player override.",
       f"Top eligible captain candidate: {captain['name']}. Check deadline news."],1495)
    n._footer(d,footer)
    write_board(n,out,2,im,f"GW{gw}: {captain['name']} leads eligible VORTEX player projections with {captain['xpts']:.2f} xPts. Availability, minutes and underlying threat matter.",rp,gw)
    # Analysis 3: model disagreement, not proof of accuracy; no stale external feed.
    im,d=n._portrait("MODEL COMPARISON",sub)
    heading(n,d,"HOME WIN PROBABILITY | OPTA VS VORTEX",250)
    cc=[("FIXTURE",325),("OPTA",230),("VORTEX",235),("GAP PP",240)]
    rc=[(r["home"]+" v "+r["away"],f'{r["opta"]:.1%}',f'{r["vortex"]:.1%}',f'{r["gap"]*100:+.1f}') for r in comparison]
    if not rc:
        rc=[("Current Opta","N/A","N/A","N/A")]
    table(n,d,cc,rc,303,990 if comparison else 230)
    largest=comparison[0] if comparison else None
    heading(n,d,"GW VERDICT",1330 if comparison else 600)
    y=1384 if comparison else 660
    notes(n,d,[f"Balanced: {balance} | Attack: {best_a} | Defence: {best_d}",
       f"Captain candidate: {captain['name']}",
       (f"Largest gap: {largest['home']} v {largest['away']} ({largest['gap']*100:+.1f} pp)." if largest else "No verified current Opta comparison."),
       "Gap = Opta minus VORTEX, percentage points; not an accuracy ranking.",
       source[:105]],y)
    n._footer(d,footer)
    write_board(n,out,3,im,(f"GW{gw}: largest home-win forecast disagreement is {largest['home']} vs {largest['away']} ({largest['gap']*100:+.1f} pp). Model disagreement is not proof of accuracy." if largest else f"GW{gw}: current VORTEX forecasts; Opta data unavailable. No external prediction has been substituted."),rc,gw)

def generate(n,output,edition):
    now=datetime.now(timezone.utc)
    boot=n.fpl_bootstrap(); fixtures=n.fpl_fixtures()
    doc,receipt=load_edition(edition,boot,fixtures,now)
    from xg_reports.club_observations import verified_venue_xg
    try:
        club_xg=verified_venue_xg(edition.parent/"club-observations.json",fixtures,
                                   doc["metadata"]["season"],doc["metadata"]["start_gameweek"],now)
        xg_source="MY-FPL-DATA observed match xG; matched to settled FPL scores"
    except (ValueError,KeyError,TypeError,OSError) as exc:
        club_xg={}
        xg_source="Observed venue xG unavailable: "+type(exc).__name__
    p=make_plan(doc,boot,fixtures,club_xg)
    try:
        comparison,source=load_opta(p,now)
    except (ValueError,KeyError,TypeError,OSError) as exc:
        comparison=[];source="Opta comparison unavailable: "+type(exc).__name__
    out=output/"GW_TARGETS"
    n.load_fonts(output/"_assets"/"fonts")
    render_boards(n,out,p,receipt,comparison,source,xg_source)
    metadata={"gameweek":p["gw"],"season":p["season"],"forecast_sha256":receipt["forecast_sha256"],
              "engine_commit":receipt["engine_commit"],"calculated_at":receipt["calculated_at"],
              "scope":receipt["scope"],"observed_xg_source":xg_source,"opta_source":source,"opta_available":bool(comparison),
              "opta_comparison":comparison,"team_fixtures":p["sides"],"players":p["players"][:20],
              "captain":p["players"][0],"balanced":p["teams"][p["balanced"]]["short_name"],
              "publication":"private draft only"}
    (out/"metadata.json").write_text(json.dumps(metadata,indent=2,allow_nan=False)+"\n")
    (out/"status.json").write_text(json.dumps({"current":True,"gameweek":p["gw"],"analyses":3,
             "opta_available":bool(comparison)},indent=2)+"\n")
