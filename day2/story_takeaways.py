"""Additional editorial cards for the existing renderer, no media or upload changes."""
from collections import defaultdict
from pathlib import Path
from PIL import ImageDraw

from .broadcast_card import BroadcastCard, WIDTH, HEIGHT, MUTED, TEAL, RED, ease
from .voice import speak_delivery
from .zero_stats import numeric, observed_number


def _metric(value, decimals=1):
    value=observed_number(value,decimals)
    if value and "." in value:
        value=value.rstrip("0").rstrip(".")
    return value


def _verdict(c):
    return c.get("decision_verdict",c["category"])


def _row(c):
    return {"id":c["player"]["id"],"name":c["display_name"],"spoken_name":c["research_note"]["name"],
            "portrait":c["portrait"],"crest":c["crest"],"position":c["position_name"],
            "club":c["club_name"],"price":c["price_m"],"minutes":c["next_projection"].get("expected_minutes"),
            "five_xpts":c["next_five_xpts"],"gw_xpts":c["next_projection"].get("gameweek_expected_points"),
            "verdict":_verdict(c),"reason":c.get("decision_kind","unconfirmed"),
            "avg_fdr":c["research_note"]["facts"].get("avg_fdr"),
            "xgi":c["research_note"]["facts"].get("last5_xgi"),
            "ownership":c.get("ownership_pct"),"starts":c["research_note"]["facts"].get("last5_starts")}


def _sort(row):
    return (numeric(row["five_xpts"]) or -1,numeric(row["minutes"]) or -1,-row["price"],-row["id"])


def _reason(row):
    cause={"unavailable":"Availability concern","minutes":"Minutes risk","fixtures":"Tough fixture run",
           "form":"Weak current form","overperformance":"Returns ahead of underlying numbers",
           "yellow":"One booking from a ban","doubt":"Fitness doubt","unconfirmed":"Evidence incomplete",
           "underlying":"Underlying returns need context","baseline":"No confirmed sale trigger"}
    if row["verdict"]=="BUY":
        if row.get("ownership") is not None and row["ownership"]<10:
            return f"{row['ownership']:.1f}% owned • differential"
        if row.get("starts") is not None and row["starts"]>=4:
            return f"{int(row['starts'])} starts in last five appearances"
        if row.get("xgi") is not None and row["xgi"]>=2:
            return f"{row['xgi']:.1f} recent expected goals + assists"
        return "Strong five-gameweek outlook"
    return cause.get(row["reason"],"Review the role and fixtures")


def _safe_buy(rows):
    return [r for r in rows if r["verdict"]=="BUY" and numeric(r["minutes"]) is not None and r["minutes"]>=70 and numeric(r["five_xpts"]) is not None and r["five_xpts"]>0]


def grouped_takeaways(cards):
    groups=defaultdict(list)
    for c in cards:
        groups[c["position_name"]].append(_row(c))
    # Position ids are official FPL ids, not specific player identities.
    order={c["position_name"]:c["player"]["element_type"] for c in cards}
    output=[]
    for position,rows in sorted(groups.items(),key=lambda p:order[p[0]]):
        buys=sorted(_safe_buy(rows),key=_sort,reverse=True)
        holds=sorted([r for r in rows if r["verdict"]=="HOLD"],key=_sort,reverse=True)
        avoid=sorted([r for r in rows if r["verdict"]=="SELL"],key=_sort)
        watch=sorted([r for r in rows if r["verdict"]=="WATCH"],key=_sort,reverse=True)
        recommendation=buys[0] if buys else holds[0] if holds else None
        alternatives=[r for r in buys if r!=recommendation]
        # Prefer a price-comparable runner-up; if no BUY, keep a hold alternative.
        if recommendation:
            alternative=min(alternatives,key=lambda r:(abs(r["price"]-recommendation["price"]),-_sort(r)[0])) if alternatives else next((r for r in holds if r!=recommendation),None)
        else:
            alternative=None
        compare=[r for r in (recommendation,alternative,avoid[0] if avoid else watch[0] if watch else None) if r is not None]
        if not compare:
            compare=rows[:3]
        # Distinct portraits and actual verdicts, never turn a WATCH into a BUY.
        featured=list({r["id"]:r for r in compare}.values())
        pair = None
        if recommendation and recommendation["verdict"]=="BUY" and avoid:
            sale = avoid[0]
            gain=recommendation["five_xpts"]-sale["five_xpts"]
            pair={"sell_id":sale["id"],"buy_id":recommendation["id"],
                  "gain":gain,"extra_list_price":recommendation["price"]-sale["price"],
                  "covers_four_point_hit":gain>=4}
        if recommendation and recommendation["verdict"]=="BUY":
            name=recommendation["spoken_name"]; xpts=_metric(recommendation["five_xpts"])
            script=f"For {position.lower()}s, {name} leads my buy list over the next five gameweeks with {xpts} projected points."
            if alternative and alternative["verdict"]=="BUY":
                a=alternative
                delta=recommendation["price"]-a["price"]
                if delta>0:
                    script+=f" {a['spoken_name']} saves {_metric(delta)} million at list prices."
                elif delta<0:
                    script+=f" He's {_metric(-delta)} million cheaper than {a['spoken_name']}."
                elif recommendation["minutes"]>a["minutes"]:
                    script+=f" {name} projects more minutes than {a['spoken_name']}."
                else:
                    script+=f" {a['spoken_name']} is another option at the same price."
            if avoid:
                script+=f" I'd move on from {avoid[0]['spoken_name']}: {_reason(avoid[0]).lower()}."
        elif recommendation:
            script=f"For {position.lower()}s, there's no confirmed buy in this group. I'd keep {recommendation['spoken_name']} if you already own him."
            if avoid:
                script+=f" Review {avoid[0]['spoken_name']} for a sale: {_reason(avoid[0]).lower()}."
            elif watch:
                script+=f" Keep an eye on {watch[0]['spoken_name']}: {_reason(watch[0]).lower()}."
        else:
            script=f"For {position.lower()}s, there is no confirmed buy or hold from this shortlist. Wait for better evidence."
            if avoid:
                script+=f" I'd avoid {avoid[0]['spoken_name']}: {_reason(avoid[0]).lower()}."
        compact=(f"My {position.lower()} pick is {recommendation['spoken_name']}." if recommendation and recommendation["verdict"]=="BUY" else
                 f"Hold {recommendation['spoken_name']} if owned." if recommendation else "There's no confirmed transfer target in this group.")
        if avoid:
            compact+=f" Avoid {avoid[0]['spoken_name']}: {_reason(avoid[0]).lower()}."
        output.append({"scene_type":"takeaway","heading":f"{position.upper()}  /  TRANSFER TAKEAWAY",
                       "position":position,"rows":featured,"all_players":rows,
                       "script_variants":[speak_delivery(script),speak_delivery(compact)],
                       "limit":25,"winner_id":recommendation["id"] if recommendation else None,
                       "transfer_comparison":pair})
    return output


class TakeawayCard(BroadcastCard):
    """Delegates original player cards unchanged; only draws additional editorial scenes."""
    def draw(self, card, time, *, chart_time=None):
        if card.get("scene_type")!="takeaway":
            return super().draw(card,time,chart_time=chart_time)
        im=self.base.copy(); d=ImageDraw.Draw(im)
        im.paste(self.logo,(63,35),self.logo)
        self.text(d,(1918,69),card["heading"],112,title=True,anchor="mt",max_width=2250)
        self.text(d,(3780,90),f"GW{card['next_gameweek']}",88,self.gold,title=True,anchor="rt")
        rows=card["rows"]; count=len(rows)
        w=min(1180,(3650-(count-1)*55)//count)
        left=(WIDTH-(count*w+(count-1)*55))//2
        for i,row in enumerate(rows):
            y=350+round((1-ease((time-i*.22)/.65))*150)
            x=left+i*(w+55)
            self.box(d,(x,y,x+w,y+1230))
            portrait=self.asset(row["portrait"],min(680,w-90),640)
            im.paste(portrait,(x+(w-portrait.width)//2,y+55),portrait)
            crest=self.asset(row["crest"],170,170)
            im.paste(crest,(x+45,y+55),crest)
            color=TEAL if row["verdict"]=="BUY" else RED if row["verdict"]=="SELL" else self.gold
            self.text(d,(x+w//2,y+722),row["name"].upper(),112,title=True,anchor="mt",max_width=w-70)
            self.text(d,(x+w//2,y+850),row["verdict"],85,color,title=True,anchor="mt")
            self.text(d,(x+w//2,y+955),f"£{row['price']:.1f}m   •   {row['five_xpts']:.1f} xPts / 5 GW",66,anchor="mt",max_width=w-65)
            self.text(d,(x+w//2,y+1070),_reason(row),60,MUTED,anchor="mt",max_width=w-70)
        total=len(card["all_players"])
        pair=card.get("transfer_comparison")
        if pair:
            lookup={r["id"]:r["name"] for r in card["all_players"]}
            cost=pair["extra_list_price"]
            cost_text=f"£{abs(cost):.1f}m {'more' if cost>0 else 'less'} at list prices" if cost else "same list price"
            # A projected four-point gain is only a necessary condition; never
            # claim a hit is warranted without the viewer's actual squad.
            text=(f"{lookup[pair['sell_id']]} to {lookup[pair['buy_id']]}  |  {pair['gain']:+.1f} xPts / 5 GW  |  {cost_text}"
                  + ("  |  Check transfer cost" if pair["covers_four_point_hit"] else "  |  AVOID A -4"))
            self.text(d,(WIDTH//2,1710),text,68,self.gold,anchor="mt",max_width=3650)
        self.text(d,(WIDTH//2,1835),f"Reviewed {total} {card['position'].lower()} candidates • projected points, not guarantees",66,MUTED,anchor="mt",max_width=3650)
        self.text(d,(70,2070),"FPL VORTEX   /   DAY 2",62,self.gold,title=True)
        self.text(d,(3780,2070),"MY-FPL-DATA   /   VORTEX RESEARCH",54,MUTED,anchor="rt")
        return im


def prepare_takeaways(cards, gameweek, season):
    scenes=grouped_takeaways(cards)
    for scene in scenes:
        scene.update(next_gameweek=gameweek,season=season)
    return scenes


async def speak_supplements(scenes, root, synthesize):
    """The same existing Ryan synthesizer; no change to voice or renderer."""
    import asyncio
    import edge_tts
    from aiohttp import ClientConnectionError
    output=[]
    for i,scene in enumerate(scenes):
        target=Path(root)/"MP3"/f"editorial-{i:02d}.mp3"
        for version in scene["script_variants"]:
            for retry in range(2):
                try:
                    rec=await synthesize(version,target,category=None);break
                except (TimeoutError,edge_tts.exceptions.NoAudioReceived,ClientConnectionError):
                    target.unlink(missing_ok=True)
                    if retry: raise
                    await asyncio.sleep(2)
            if rec["duration"]<=scene["limit"]:
                # No player-card highlight region applies to a comparison slide.
                rec["cues"]=[]
                output.append((scene,target,rec,version));break
            target.unlink(missing_ok=True)
        else:
            raise RuntimeError(f"Editorial narration exceeds the approved limit: {scene['scene_type']}")
    return output
