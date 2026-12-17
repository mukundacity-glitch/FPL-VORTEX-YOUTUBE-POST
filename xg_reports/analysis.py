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
    doc=json.loads(raw)
    m=doc["metadata"]
    if receipt["forecast_sha256"]!=hashlib.sha256(raw).hexdigest():
        raise ValueError("Edition digest mismatch")
    if receipt["scope"]!="verified_live_draft_no_consumer_activation" or m["scope"]!="fresh_draft_forecast_no_model_promotion":
        raise ValueError("Wrong edition scope")
    for k in ("season","start_gameweek","target_deadline","calculated_at","selected_math"):
        if receipt[k]!=m[k]:
            raise ValueError("Edition receipt mismatch: "+k)
    event=min((e for e in boot["events"] if stamp(e["deadline_time"])>now and not e.get("finished")),
              key=lambda e:stamp(e["deadline_time"]),default=None)
    if not event or event["id"]!=m["start_gameweek"] or stamp(event["deadline_time"])!=stamp(m["target_deadline"]):
        raise ValueError("Edition is for the wrong official upcoming GW")
    if not stamp(m["calculated_at"])<=now<stamp(m["target_deadline"]) or now-stamp(m["calculated_at"])>timedelta(hours=12):
        raise ValueError("Edition stale or post-deadline")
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

def generate(n,output,edition):
    now=datetime.now(timezone.utc)
    boot=n.fpl_bootstrap(); fixtures=n.fpl_fixtures()
    doc,receipt=load_edition(edition,boot,fixtures,now)
    from club_observations import verified_venue_xg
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
        # Comparison is explicitly absent, never invented or silently replaced.
        comparison=[];source="Opta comparison unavailable: "+type(exc).__name__
    gw=p["gw"]; season=p["season"]; t=p["teams"]; captain=p["players"][0]
    short=lambda team_id:t[team_id]["short_name"]
    side_a=sorted(p["sides"],key=lambda s:(-s["goals"],s["fixture_id"],s["team_id"]))
    side_d=sorted(p["sides"],key=lambda s:(-s["cs"],s["fixture_id"],s["team_id"]))
    by=p["by_team"]
    best_a=short(p["attack"][0]); best_d=short(p["defence"][0]); balance=short(p["balanced"])
    long=p["longterm"][0]["team"] if p["longterm"] else "N/A"
    sub=f"Premier League {season} | FPL GW{gw} | Forecasts, not results"
    footer=["VORTEX verified live forecast draft • official FPL observed scores",
            "Not guaranteed returns; not an Opta or official FPL prediction.",
            "Forecast: "+receipt["calculated_at"][:16].replace("T"," ")+" UTC"]
    boards=[]
    def add(title,columns,rows,notes,caption):
        boards.append((title,columns,rows,notes,caption))
    add("GAMEWEEK TARGETS",[("DECISION",505),("TARGET",525)],
        [("Balanced team",balance),("Most expected goals",best_a),("Most expected clean sheets",best_d),
         ("Top projected captain",captain["name"]),("Five-GW attack",long)],
        ["Balanced = lowest combined attacking and defensive rank.",
         "Team totals include all confirmed fixtures; doubles sum expected returns.",
         "Captain ranking uses available players with at least 60 projected minutes."],
        f"GW{gw} targets: {balance} balanced, {best_a} attack, {best_d} defence. {captain['name']} leads eligible VORTEX xPts.")
    add("MODEL COMPARISON",[("FIXTURE",340),("OPTA H WIN",225),("VORTEX H WIN",240),("GAP PP",225)],
        [(r["home"]+" v "+r["away"],f'{r["opta"]:.1%}',f'{r["vortex"]:.1%}',f'{r["gap"]*100:+.1f}') for r in comparison]
        if comparison else [("Current Opta","N/A","N/A","N/A")],
        ["Home-win probability; gap = Opta minus VORTEX in percentage points.",
         "Forecast disagreement is not evidence of model accuracy.",
         source[:115]],
        f"GW{gw}: biggest home-win forecast gap is {comparison[0]['home']} vs {comparison[0]['away']} ({comparison[0]['gap']*100:+.1f} pp)." if comparison
        else f"GW{gw}: VORTEX forecasts are current; Opta comparison is unavailable. No external forecast has been substituted.")
    add("ATTACKING TARGETS",[("CLUB / FIXTURE",280),("PROJ xG",175),("OWN xG",175),("OPP xGC",175),("OPP L5 GC",225)],
        [(s["team"]+" "+s["opponent"],value(s["goals"]),value(s["own_observed"]["venue_xg"]),
          value(s["opponent_observed"]["venue_xgc"]),value(s["opponent_observed"]["last5_gc"],".0f")) for s in side_a[:10]],
        ["PROJ xG = predicted team goals; OWN xG and OPP xGC = observed venue averages.",
         "L5 GC = goals conceded in opponent's last five settled matches.",
         "Rows ranked per fixture; team summary includes doubles.",
         xg_source],
        f"GW{gw} attack: {side_a[0]['team']} vs {side_a[0]['opponent']} leads fixture xG ({side_a[0]['goals']:.2f}).")
    add("PLAYER TARGETS",[("PLAYER / CLUB",340),("PRICE",135),("xPTS",145),("xMINS",145),("xGI/90",135),("OWN%",130)],
        [(r["name"]+" "+r["team"],f'£{r["price"]:.1f}',value(r["xpts"],".1f"),value(r["xmins"],".0f"),
          value(r["xgi90"]),value(r["ownership"],".1f")) for r in p["players"][:10]],
        ["xPts/xMins: verified VORTEX edition. xGI/90: official season observations.",
         "OWN% = overall ownership, not effective ownership.",
         "£m; available players with at least 60 projected minutes only."],
        f"GW{gw}: {captain['name']} leads eligible players with {captain['xpts']:.1f} xPts and {captain['xmins']:.0f} xMins.")
    add("DEFENSIVE TARGETS",[("CLUB / FIXTURE",280),("CS CHANCE",190),("OWN GC",175),("OWN xGC",190),("OPP GF",195)],
        [(s["team"]+" "+s["opponent"],f'{s["cs"]:.1%}',value(s["own_observed"]["venue_gc"]),
          value(s["own_observed"]["venue_xgc"]),value(s["opponent_observed"]["venue_gf"])) for s in side_d[:10]],
        ["CS = per-fixture clean-sheet probability. GC/GF = actual goals per game.",
         "Observed xGC = venue average; DEFCON is covered in its own report.",
         xg_source],
        f"GW{gw}: {side_d[0]['team']} leads fixture clean-sheet probability ({side_d[0]['cs']:.1%}).")
    add("FINAL VERDICT",[("TARGET / HORIZON",480),("GOALS / EXPECTED CS",550)],
        [(r["team"]+f" GW{gw}-{p['end']}",f'{r["goals"]:.2f} / {r["cs"]:.2f}') for r in p["longterm"][:8]]
        or [("Long-term schedule pending","N/A")],
        [f"Captain: {captain['name']} | Balanced: {balance} | GW attack: {best_a}",
         f"GW defence: {best_d} | Longer-term attack: {long}",
         "Five-GW figures are sums; incomplete schedules are excluded.",
         (f"Biggest model gap: {comparison[0]['home']} {comparison[0]['gap']*100:+.1f} pp" if comparison else "No current Opta gap available.")],
        f"GW{gw} verdict: {balance} balanced, {captain['name']} captain, {long} longer-term attack. Forecasts, not guarantees.")
    out=output/"GW_TARGETS";out.mkdir(exist_ok=True)
    n.load_fonts(output/"_assets"/"fonts")
    for i,(title,columns,rows,notes,caption) in enumerate(boards,1):
        image=render(n,title,sub,columns,rows,notes,footer)
        path=out/f"Analysis {i}.png"
        n._portrait_save(image,path,{"data":rows,"columns":[c[0] for c in columns]})
        text=n.human_caption(caption,["FPL",f"FPLGW{gw}","FPLVORTEX"])
        if len(text)>280 or len(re.findall(r"(?<!\w)#\w+",text))!=3:
            raise ValueError("Analysis caption violates X contract")
        (out/f"Analysis {i}.txt").write_text(text+"\n",encoding="utf-8")
    metadata={"gameweek":gw,"season":season,"forecast_sha256":receipt["forecast_sha256"],
              "engine_commit":receipt["engine_commit"],"calculated_at":receipt["calculated_at"],
              "scope":receipt["scope"],"observed_xg_source":xg_source,"opta_source":source,"opta_available":bool(comparison),
              "opta_comparison":comparison,"team_fixtures":p["sides"],"players":p["players"][:20],
              "longterm":p["longterm"],"captain":captain,"balanced":balance,"publication":"private draft only"}
    (out/"metadata.json").write_text(json.dumps(metadata,indent=2,allow_nan=False)+"\n")
    (out/"status.json").write_text(json.dumps({"current":True,"gameweek":gw,"analyses":6,
             "opta_available":bool(comparison)},indent=2)+"\n")
