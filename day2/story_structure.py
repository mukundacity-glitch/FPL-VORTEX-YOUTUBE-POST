"""Day 2 opening question, comparison payoff, and CTA content.

Use the same original renderer and voice; no publishing metadata is changed.
"""
from datetime import datetime, timezone
from PIL import ImageDraw

from .broadcast_card import WIDTH, HEIGHT, MUTED, TEAL, RED, ease
from .story_takeaways import TakeawayCard, _row, _sort, _safe_buy, _metric
from .voice import speak_delivery


def _speech(options, limit):
    return {"script_variants":[speak_delivery(s) for s in dict.fromkeys(options)],"limit":limit}


def _date(value):
    if not value:
        return None
    d=datetime.fromisoformat(value.replace("Z","+00:00"))
    if d.utcoffset() is None:
        raise ValueError("Deadline must carry its timezone")
    return d.astimezone(timezone.utc)


def structure(cards, manifest, sections):
    rows=[_row(c) for c in cards]
    buys=sorted(_safe_buy(rows),key=_sort,reverse=True)
    differentials=[r for r in buys if next(c for c in cards if c["player"]["id"]==r["id"]).get("ownership_pct") is not None and
                   next(c for c in cards if c["player"]["id"]==r["id"])["ownership_pct"]<10]
    # Prefer an actual differential with a same-position comparator so the
    # opening question has a real answer at the end.
    def peers(row):
        return sorted([r for r in rows if r["id"]!=row["id"] and r["position"]==row["position"] and r["verdict"] in ("BUY","HOLD","WATCH")],key=_sort,reverse=True)
    leader=next((r for r in differentials if peers(r)),None) or next((r for r in buys if peers(r)),None) or (buys[0] if buys else None)
    if leader is None:
        leader=next((r for r in sorted(rows,key=_sort,reverse=True) if r["verdict"]=="HOLD"),None)
    alt=peers(leader)[0] if leader and peers(leader) else None
    # The hook is a question, never an unsupported prediction of popularity.
    gw=manifest["next_gameweek"];season=manifest["season"]
    common={"next_gameweek":gw,"season":season}
    if leader:
        name=leader["spoken_name"];position=leader["position"].lower()
        source=next(c for c in cards if c["player"]["id"]==leader["id"])
        own=source.get("ownership_pct")
        hook=(f"Is {name} your gameweek {gw} differential? Only {_metric(own)} percent own him."
              if own is not None and 0<own<10 and leader["verdict"]=="BUY"
              else f"Is {name} the {position} to back in gameweek {gw}? Let's find out.")
        short=(f"Is {name} your differential this week?" if own is not None and own<10 and leader["verdict"]=="BUY" else
               f"Is {name} the {position} to back?")
        head=f"IS {leader['name'].upper()} YOUR {position.upper()} PICK?"
        detail=(f"{own:.1f}% OWNED" if own is not None and own<10 and leader["verdict"]=="BUY" else
                f"{leader['five_xpts']:.1f} PROJECTED POINTS / 5 GW")
        hook_scene={**common,"scene_type":"hook","heading":f"GAMEWEEK {gw}  /  THE QUESTION",
                    "headline":head,"detail":detail,"rows":[leader],**_speech([hook,short],8)}
    else:
        hook_scene={**common,"scene_type":"hook","heading":f"GAMEWEEK {gw}  /  THE QUESTION",
                    "headline":"WHICH TRANSFER REALLY HELPS?", "detail":"WAIT FOR CONFIRMED EVIDENCE","rows":[],
                    **_speech(["Which transfer actually improves your team this week?"],8)}
    urgent=next((r for r in rows if r["verdict"]=="SELL" and r["reason"]=="unavailable"),None)
    if urgent:
        hook_scene["urgent_note"]=f"URGENT REVIEW: {urgent['name']} — availability concern"
    deadline=_date(manifest.get("target_deadline"))
    if deadline:
        stamp=deadline.strftime("%a %d %b • %H:%M UTC").upper()
        speech=(f"Gameweek {gw} locks {deadline.strftime('%A')} at {deadline.hour}"
                + (f" {deadline.minute:02d}" if deadline.minute else "")+" UTC.")
        fallback=f"Deadline: {deadline.strftime('%A')} at {deadline.hour}" + (f" {deadline.minute:02d}" if deadline.minute else "")+" UTC."
        deadline_scene={**common,"scene_type":"deadline","heading":"DEADLINE CHECK",
                        "headline":stamp,"detail":f"GAMEWEEK {gw}","rows":[],**_speech([speech,fallback],6)}
    else:
        deadline_scene={**common,"scene_type":"deadline","heading":"DEADLINE CHECK","headline":"CHECK THE OFFICIAL DEADLINE",
                        "detail":"TIME NOT CONFIRMED","rows":[],**_speech(["Check the official deadline before transferring."],6)}
    final_pick=buys[0] if buys else None
    compare_rows=[r for r in (leader,alt) if r]
    if leader and alt:
        a,b=leader,alt
        # Same-position, honest trade-off. No guaranteed safety or personal budget assumptions.
        gain=a["five_xpts"]-b["five_xpts"]
        if gain>0:
            factor=f"{a['name']} leads by {gain:.1f} five-gameweek xPts"
        elif gain<0:
            factor=f"{b['name']} leads by {-gain:.1f} five-gameweek xPts"
        else:
            factor="Five-gameweek projections are level"
        if a["price"]!=b["price"]:
            cheaper=a if a["price"]<b["price"] else b
            condition=f"{cheaper['name']} costs £{abs(a['price']-b['price']):.1f}m less at list prices"
        elif a["minutes"] is not None and b["minutes"] is not None and a["minutes"]!=b["minutes"]:
            safer=a if a["minutes"]>b["minutes"] else b
            condition=f"{safer['name']} projects more minutes this gameweek"
        else:
            condition="Check team news and your budget"
        cta=f"Which {a['position'].lower()} are you backing, {a['spoken_name']} or {b['spoken_name']}? Drop your pick below."
        short=f"{a['name']} or {b['name']}? Tell me below."
        question=f"{a['name'].upper()} OR {b['name'].upper()}?"
    elif leader:
        factor=f"{leader['name']} is a {leader['verdict'].lower()} candidate, not a guaranteed return"
        condition="Check the budget and latest team news."
        cta=f"Would you back {leader['spoken_name']} this week? Tell me below."
        short=f"{leader['name']}: would you back him?"
        question=f"WOULD YOU BACK {leader['name'].upper()}?"
    else:
        factor="No confirmed transfer target"
        condition="Wait for confirmed news."
        cta="Which player are you deciding between? Tell me below."
        short="Who's your biggest transfer dilemma?"
        question="WHAT IS YOUR TRANSFER DILEMMA?"
    action=(f"One move? Prioritize {final_pick['name']} if he fits your squad."
            if final_pick else "No confirmed buy? Bank the transfer.")
    close={**common,"scene_type":"close","heading":"YOUR CALL  /  THE TAKEAWAY",
           "headline":question,"detail":factor,"condition":condition,"action":action,
           "data_time":manifest.get("source_snapshot_at"),"rows":compare_rows,
           **_speech([cta,short],8)}
    close["transfer_rule"]="A four-point hit needs at least four additional projected points over five gameweeks."
    return [hook_scene,deadline_scene],close


def section_transitions(cards,manifest):
    rows=[_row(c) for c in cards]
    buyers=_safe_buy(rows)
    sellers=[r for r in rows if r["verdict"]=="SELL"]
    pairs=[(s,b) for s in sellers for b in buyers if s["position"]==b["position"]]
    pair=max(pairs,key=lambda x:x[1]["five_xpts"]-x[0]["five_xpts"],default=None)
    if pair:
        s,b=pair
        headline=f"REVIEW {s['name'].upper()} BEFORE BUYING {b['name'].upper()}"
        spoken=f"Before buying {b['spoken_name']}, review {s['spoken_name']}."
    else:
        headline="WHICH SQUAD SPOTS NEED A CHANGE?"
        spoken="Before making a move, review the weaker squad spots."
    common={"scene_type":"transition","next_gameweek":manifest["next_gameweek"],"season":manifest["season"],"rows":[]}
    sell={**common,"section":"SELL","heading":"SELL REVIEW","headline":headline,
          "detail":"CHECK THE REPLACEMENT • DON'T FORCE A TRANSFER",**_speech([spoken,"First, review the squad spots you could improve."],6)}
    hold={**common,"section":"HOLD","heading":"HOLD REVIEW","headline":"NOT EVERY BLANK MEANS SELL",
          "detail":"KEEP THE PLAYERS WHO STILL JUSTIFY A PLACE",
          **_speech(["Some players still justify patience. Here is why.", "Patience can be a good move."],6)}
    return [sell,hold]


class StoryCard(TakeawayCard):
    def draw(self, card, time, *, chart_time=None):
        if card.get("scene_type") not in ("hook","deadline","close","transition"):
            return super().draw(card,time,chart_time=chart_time)
        im=self.base.copy();d=ImageDraw.Draw(im)
        im.paste(self.logo,(63,35),self.logo)
        self.text(d,(1918,69),card["heading"],112,title=True,anchor="mt",max_width=2250)
        self.text(d,(3780,90),f"GW{card['next_gameweek']}",88,self.gold,title=True,anchor="rt")
        typ=card["scene_type"]
        self.text(d,(WIDTH//2,352+round((1-ease(time/.65))*80)),card["headline"],142,self.white,title=True,anchor="mt",max_width=3640)
        rows=card.get("rows",[])
        if rows:
            count=len(rows); span=min(1350,(WIDTH-120)//count); left=(WIDTH-count*span)//2
            for i,row in enumerate(rows):
                center=left+i*span+span//2
                y=590+round((1-ease((time-i*.22)/.75))*130)
                portrait=self.asset(row["portrait"],680,650)
                im.paste(portrait,(center-portrait.width//2,y),portrait)
                crest=self.asset(row["crest"],160,160)
                im.paste(crest,(center-min(420,span//2-10),y+55),crest)
                color=TEAL if row["verdict"]=="BUY" else RED if row["verdict"]=="SELL" else self.gold
                self.text(d,(center,y+700),row["name"].upper(),105,title=True,anchor="mt",max_width=min(1200,span-60))
                self.text(d,(center,y+820),row["verdict"],76,color,title=True,anchor="mt")
            dy=1530
        else:
            dy=1000
        self.text(d,(WIDTH//2,dy),card["detail"],92,self.gold,title=True,anchor="mt",max_width=3650)
        if typ=="hook" and card.get("urgent_note"):
            self.text(d,(WIDTH//2,dy+180),card["urgent_note"],72,RED,title=True,anchor="mt",max_width=3650)
        if typ=="close":
            self.text(d,(WIDTH//2,dy+115),card["condition"],65,MUTED,anchor="mt",max_width=3650)
            self.text(d,(WIDTH//2,dy+225),card["action"],75,TEAL,title=True,anchor="mt",max_width=3650)
            self.text(d,(WIDTH//2,dy+330),card["transfer_rule"],56,MUTED,anchor="mt",max_width=3650)
            source_date=_date(card.get("data_time"))
            timestamp=source_date.strftime("%d %b %Y %H:%M UTC") if source_date else "timestamp unavailable"
            footer=f"OFFICIAL FPL DATA / MY-FPL-DATA • {timestamp} • ANALYSIS, NOT A GUARANTEE"
        else:
            footer="FPL VORTEX   /   DAY 2   •   MY-FPL-DATA"
        self.text(d,(WIDTH//2,2070),footer,49,MUTED,anchor="mt",max_width=3670)
        return im


def editorial_cues(receipt):
    """Highlight evidence discussed by the new script using provider word timing.

    This supplies content cues only; the original FFmpeg animation, voice,
    audio timing and render settings are unchanged.
    """
    import re
    words=receipt["words"]
    tokens=[re.sub("[^a-z]","",w["text"].lower()) for w in words]
    panels={
        "chart": {("starts",),("started",),("recent","output"),("recent","expected"),("last","five"),("recent","appearances")},
        "fixtures": {("fixtures",),("schedule",),("forecast",),("projected","points"),("next","up"),("next","match")},
        "season": {("percent","own"),("price",),("million",),("returns",)},
        "portrait": {("booking",),("injured",),("suspended",),("minutes","risk"),("team","news")},
    }
    hits={}
    for panel,phrases in panels.items():
        for phrase in phrases:
            for i in range(len(tokens)-len(phrase)+1):
                if tuple(tokens[i:i+len(phrase)])==phrase:
                    hits.setdefault(words[i]["start"],panel)
                    break
    times=sorted(hits)
    return [{"start":t,"end":min(receipt["duration"],times[i+1] if i+1<len(times) else receipt["duration"]),
             "panel":hits[t]} for i,t in enumerate(times)]


def order_within_sections(cards, profiles):
    """Urgent reviews first in each fixed BUY/SELL/HOLD section.

    The production validation and upload metadata require those three sections
    in that order. The early question can surface an urgent risk across them.
    """
    from .research_stories import pick_verdict
    rank={"unavailable":0,"doubt":1,"yellow":2,"minutes":3,"form":4,"fixtures":5,
          "overperformance":6,"underlying":7,"opportunity":8,"baseline":9,"unconfirmed":10}
    sorted_cards=[]
    for category in ("BUY","SELL","HOLD"):
        items=[]
        for c in cards:
            if c["category"]!=category:
                continue
            p=profiles[c["player"]["id"]]
            verdict,kind=pick_verdict(c,p,c["research_note"])
            items.append((c,kind,rank.get(kind,11)))
        items.sort(key=lambda x:(x[2],-x[0]["next_five_xpts"],x[0]["player"]["id"]))
        previous=None
        while items:
            # Prioritize urgent classes, but vary consecutive equivalent reviews
            # when another candidate of equal urgency is available.
            index=next((i for i,item in enumerate(items) if item[1]!=previous and item[2]<=items[0][2]+1),0)
            selected=items.pop(index)
            sorted_cards.append(selected[0]);previous=selected[1]
    if len(sorted_cards)!=len(cards):
        raise ValueError("Unexpected category while ordering the episode")
    return sorted_cards
