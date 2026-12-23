"""The single native UHD Day 2 player dashboard layout."""
from __future__ import annotations

from collections import Counter
from functools import lru_cache
import json
import re

from PIL import Image, ImageDraw, ImageFont

WIDTH, HEIGHT, FPS = 3840, 2160, 30
CREAM = "#F8F8F3"
MUTED = "#ABC0CF"
GOLD = "#DBB96F"
TEAL = "#5DE1D1"
RED = "#FF9D97"
NAVY = "#0D2033"
EDGE = "#34566E"
PANEL = "#10283E"


def ease(value):
    t = max(0, min(1, value))
    return 1 - (1-t)**3


def value_text(number, digits=0):
    return "—" if number is None else f"{number:,.{digits}f}"


def bar_domain(values):
    valid = [v for v in values if v is not None]
    low = min(0, min(valid, default=0))
    high = max(1, max(valid, default=1))
    return low, high


def fixture_label(matches):
    return [f"{f['opponent_short']} ({'H' if f['home'] else 'A'})" for f in matches]


class BroadcastCard:
    """Reference layout: portrait/latest GW, season, form/transfers, fixtures."""
    def __init__(self, assets):
        self.assets = assets
        tokens = json.loads((assets/"tokens.json").read_text(encoding="utf-8"))
        colors = tokens["colors"]
        raw_palette = tokens.get("fdr", {})
        self.fdr_palette = {
            int(key): tuple(raw_palette[key]) for key in ("1","2","3","4","5")
            if isinstance(raw_palette.get(key), list) and len(raw_palette[key]) == 2
            and all(isinstance(color, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", color)
                    for color in raw_palette[key])
        }
        self.white = colors.get("white", CREAM)
        self.gold = colors.get("gold", GOLD)
        self.base = self._backdrop()
        self.logo = self.asset("logo.png", 566, 170)

    @lru_cache(maxsize=96)
    def font(self, size, condensed=False):
        return ImageFont.truetype(self.assets / ("Bebas.ttf" if condensed else "Barlow.ttf"), size)

    def text(self, draw, position, text, size, color=None, *, title=False, max_width=None, anchor="lt"):
        text = str(text)
        font = self.font(size, title)
        if max_width is not None:
            while font.getlength(text) > max_width and size > 22:
                size -= 2
                font = self.font(size, title)
            if font.getlength(text) > max_width:
                while text and font.getlength(text + "…") > max_width:
                    text = text[:-1]
                text += "…"
        draw.text(position, text, fill=color or self.white, font=font, anchor=anchor)

    @lru_cache(maxsize=42)
    def asset(self, name, width, height):
        with Image.open(self.assets/name) as original:
            rgba = original.convert("RGBA")
        rgba.thumbnail((width, height), Image.Resampling.LANCZOS)
        if rgba.width < width and rgba.height < height:
            ratio = min(width/rgba.width, height/rgba.height)
            rgba = rgba.resize((round(rgba.width*ratio), round(rgba.height*ratio)), Image.Resampling.LANCZOS)
        return rgba

    def box(self, draw, bounds, fill=PANEL, edge=EDGE, radius=36):
        draw.rounded_rectangle(bounds, radius=radius, fill=fill, outline=edge, width=4)

    def _backdrop(self):
        im = Image.new("RGB", (WIDTH, HEIGHT))
        d = ImageDraw.Draw(im)
        for y in range(HEIGHT):
            k = y/HEIGHT
            d.line((0,y,WIDTH,y), fill=(int(7+10*k), int(16+23*k), int(29+24*k)))
        for x in range(50, WIDTH, 196):
            d.line((x,250,x,2024), fill="#13283A", width=2)
        for line in range(15):
            y = 620+line*48
            d.arc((-1250,y-565,2670,y+445), start=25, end=155,
                  fill=("#1A3E54" if line % 3 == 0 else "#143147"), width=4)
        for r in range(8):
            for c in range(17):
                x = 40 + c*95
                y = 672 + r*52 + int(0.00029*(x-800)**2)
                d.ellipse((x-3,y-3,x+3,y+3), fill="#255368")
        d.line((60,256,3780,256), fill=self.gold, width=5)
        d.line((60,2022,3780,2022), fill=self.gold, width=4)
        return im

    def _portrait(self, im, draw, card, t):
        p = ease(t/.80)
        if not p:
            return
        logo = self.asset(card["crest"], 192, 192)
        draw.ellipse((108,340,330,562), fill="#E7EEF0")
        im.paste(logo, (123, 355), logo)
        cutout = self.asset(card["portrait"], 1270, 1080)
        x, y = (1645-cutout.width)//2+105, 396+round(46*(1-p))
        im.paste(cutout, (x, y), cutout)
        if t < .28:
            return
        d = ImageDraw.Draw(im)
        d.rectangle((75,1243,1676,1547), fill="#0B1C2B")
        d.line((75,1243,1676,1243), fill="#234B5A", width=3)
        self.text(d, (110,1250), card["display_name"].upper(), 155, title=True, max_width=1510)
        self.text(d, (117,1390), f"{card['club_name']}  •  {card['position_name']}".upper(),
                  58, MUTED, max_width=1410)
        d.line((110,1471,1590,1471), fill=EDGE, width=4)
        self.text(d, (112,1487), f"PRICE  £{value_text(card['price_m'],1)}m", 55, TEAL)
        own = card["ownership_pct"]
        self.text(d, (620,1487), "OWNERSHIP  " + ("—" if own is None else f"{value_text(own,1)}%"),
                  55, MUTED, max_width=510)
        self.text(d, (1608,1487), card.get("decision_verdict",card["category"]), 55, self.gold, anchor="rt", max_width=420)

    def _head(self, im, card):
        im.paste(self.logo, (63, 35), self.logo)
        d = ImageDraw.Draw(im)
        self.text(d, (1918,66), "THE NUMBERS BEHIND THE POINTS", 119, title=True,
                  anchor="mt", max_width=2250)
        self.box(d, (3273,62,3782,196), "#152C3F", self.gold, 26)
        self.text(d, (3527,82), f"GW{card['next_gameweek']}  {card['category']}" + (" REVIEW" if card.get("decision_verdict",card["category"])!=card["category"] else ""), 73, self.gold,
                  title=True, anchor="mt", max_width=470)
        self.text(d, (66,2069), f"FPL VORTEX  /  DAY 2  •  {card['season']}", 57, self.gold,
                  title=True, max_width=1470)
        self.text(d, (3780,2075), "MY-FPL-DATA   /   VORTEX RESEARCH", 49, MUTED,
                  anchor="rt", max_width=1550)

    def _week(self, d, card, t):
        if t < .48:
            return
        self.box(d, (67,1567,1680,1992), "#123149", "#3A6C82")
        observed = card["settled_week"]
        self.text(d,(110,1608),f"GW{card['settled_gameweek']}  •  LAST SETTLED ROUND",63, MUTED,
                  title=True, max_width=1510)
        self.text(d,(112,1690), value_text(observed["total_points"]) + "  FPL POINTS",110, TEAL,
                  title=True,max_width=1500)
        d.line((111,1817,1635,1817),fill=EDGE,width=3)
        keys = (("MIN","minutes",0),("GOALS","goals_scored",0),("ASSISTS","assists",0),
                ("BONUS","bonus",0),("xG","expected_goals",2),("xA","expected_assists",2))
        for i,(label,key,digits) in enumerate(keys):
            x = 126 + i*251
            if i:
                d.line((x-20,1845,x-20,1948),fill=EDGE,width=3)
            self.text(d,(x,1845),value_text(observed[key],digits),62)
            self.text(d,(x,1920),label,47,MUTED)

    def _season(self, d, card, t):
        if t < .25:
            return
        self.box(d,(1740,318,2690,1524))
        self.text(d,(1784,357),"SEASON STATS",88,title=True)
        self.text(d,(2642,373),f"TO GW{card['settled_gameweek']}",47,MUTED,anchor="rt")
        stats = card["season_stats"]
        self.box(d,(1781,461,2645,642),"#213747",self.gold,28)
        self.text(d,(1814,482),value_text(stats["total_points"]),112,TEAL,title=True)
        self.text(d,(2615,526),"TOTAL POINTS",53,self.gold,anchor="rt")
        tiles = (
            ("APPEARANCES","appearances",0),("STARTS","starts",0),("MINUTES","minutes",0),
            ("BONUS","bonus",0),("GOALS","goals_scored",0),("ASSISTS","assists",0),
            ("xG","expected_goals",2),("xA","expected_assists",2),
            ("CLEAN SHEETS","clean_sheets",0),("PTS / MATCH","points_per_match",1),
        )
        for i,(label,k,digits) in enumerate(tiles):
            if t < .43 + .055*i:
                continue
            x, y = 1780+(i%2)*443, 675+(i//2)*154
            self.box(d,(x,y,x+421,y+134),"#17334B","#355C74",22)
            self.text(d,(x+24,y+13),value_text(stats[k],digits),73,max_width=373)
            self.text(d,(x+24,y+89),label,46,MUTED,max_width=373)

    def _chart(self, d, card, t):
        if t < .37:
            return
        self.box(d,(2730,318,3774,1118))
        self.text(d,(2775,355),"RECENT FPL POINTS",87,title=True)
        self.text(d,(2780,453),"LAST FIVE COMPLETED APPEARANCES",46,MUTED,max_width=950)
        samples = card["recent_matches"]
        lo, hi = bar_domain([r["total_points"] for r in samples])
        left,right,top,bottom = 2798,3708,545,934
        unit=(bottom-top)/(hi-lo)
        baseline=top+hi*unit
        for ratio in (0,.25,.5,.75,1):
            y=round(top+(bottom-top)*ratio)
            d.line((left,y,right,y),fill="#2A4C62",width=3)
        d.line((left,baseline,right,baseline),fill="#507B8F",width=4)
        if not samples:
            self.text(d,(3250,709),"No completed appearances",58,MUTED,anchor="mt")
        gameweeks = Counter(s["gameweek"] for s in samples)
        seen = Counter()
        for i,sample in enumerate(samples):
            gw=sample["gameweek"]
            seen[gw]+=1
            label=f"GW{gw}" + (f"·{seen[gw]}" if gameweeks[gw]>1 else "")
            x=left+(i+.5)*((right-left)/5)
            self.text(d,(x,1000),label,43,MUTED,anchor="mt",max_width=160)
            progress=ease((t-.64-i*.15)/.55)
            if not progress:
                continue
            value=sample["total_points"]
            color = (self.gold if i==len(samples)-1 else TEAL) if value is None or value>=0 else RED
            if value is None:
                self.text(d,(x,baseline-20),"—",60,MUTED,anchor="mb")
                continue
            tip=baseline-value*unit*progress
            y1,y2=sorted((tip,baseline))
            if y2-y1>3:
                d.rounded_rectangle((x-48,y1,x+48,y2),radius=16,fill=color)
                if y2-y1>24:
                    d.line((x-39,y1+12,x-39,y2-12),fill="#C3EFE9" if value>=0 else "#FFD4CB",width=4)
            elif progress>.98:
                d.line((x-40,baseline,x+40,baseline),fill=color,width=6)
            if progress>.80:
                label_y = tip+8 if value<0 else max(top-10,tip-16)
                self.text(d,(x,label_y),value_text(value),54,color,anchor="mt" if value<0 else "mb")

        if t>=1.9 and samples:
            def total(key):
                values=[r.get(key) for r in samples]
                return sum(values) if all(v is not None for v in values) else None
            recent=f"{value_text(total('total_points'))} PTS  ·  {value_text(total('minutes'))} MIN"
            if card.get("decision_kind")=="role":
                recent+=f"  ·  {value_text(total('starts'))} STARTS"
            elif card["player"]["element_type"] in (3,4):
                recent+=f"  ·  {value_text(total('expected_goal_involvements'),1)} xGI"
            self.text(d,(3253,1061),recent,43,MUTED,anchor="mt",max_width=940)

    def _market(self, d, card, t):
        if t<.68:
            return
        self.box(d,(2730,1154,3774,1524))
        transfers=card["transfers"]
        topic = "TRANSFERS" if transfers is not None else "FORECAST"
        self.text(d,(2774,1190),f"GW{card['next_gameweek']}  {topic}",76,title=True)
        if transfers is None:
            self.text(d,(2779,1302),f"xPTS {value_text(card['next_projection']['gameweek_expected_points'],1)}   xMIN {value_text(card['next_projection']['expected_minutes'])}",93,TEAL,title=True,max_width=940)
            supporting=f"NEXT {len(card['upcoming'])} GWs  {value_text(card['next_five_xpts'],1)} xPTS"
            if card.get("decision_kind") in ("form","fixtures","baseline"):
                from .zero_stats import numeric
                points=numeric(card.get("last_three",{}).get("total_points"))
                form=points/3 if points is not None else None
                ep=numeric(card["next_projection"].get("gameweek_expected_points"))
                terms=[f"LAST 3 PPG {value_text(form,1)}" for _ in [0] if form is not None]+[f"VORTEX xPTS {value_text(ep,1)}" for _ in [0] if ep is not None]
                if terms:supporting="  /  ".join(terms)
            self.text(d,(2780,1426),supporting,52,MUTED,max_width=943)
        else:
            net=transfers["in"]-transfers["out"]
            self.text(d,(2779,1302),f"NET  {net:+,}",108,TEAL if net>=0 else RED,title=True,max_width=938)
            self.text(d,(2780,1426),f"{transfers['in']:,} IN / {transfers['out']:,} OUT  •  {value_text(card['next_five_xpts'],1)} xPTS / 5",43,MUTED,max_width=938)

    def _fixtures(self, d, card, t):
        if t<.8:
            return
        self.box(d,(1740,1567,3774,1992))
        self.text(d,(1782,1607),"UPCOMING FIXTURES",80,title=True)
        known = any(f.get("fpl_fdr") in self.fdr_palette for week in card["upcoming"] for f in week["matches"])
        banner = "FPL FDR  /  MODEL xPTS" if known else "FDR UNAVAILABLE  /  MODEL xPTS"
        self.text(d,(3730,1630),banner,45,MUTED,anchor="rt",max_width=1000)
        for i,week in enumerate(card["upcoming"]):
            u=ease((t-.93-.13*i)/.34)
            if not u:
                continue
            x=1784+i*385
            y=1727+int(21*(1-u))
            frame = self.gold if not i else "#3E667A"
            self.box(d,(x,y,x+364,1947),"#18354A",frame,24)
            self.text(d,(x+182,y+18),f"GW{week['gameweek']}",53,self.gold if not i else MUTED,
                      title=True,anchor="mt")
            labels=fixture_label(week["matches"])
            if not labels:
                self.text(d,(x+182,y+111),"BLANK",66,MUTED,title=True,anchor="mt")
                continue
            for j,(label,match) in enumerate(zip(labels,week["matches"],strict=True)):
                rating=match.get("fpl_fdr")
                tier=self.fdr_palette.get(rating)
                # Per-fixture colours, not a blended color for double gameweeks.
                fill,ink=tier if tier is not None else ("#203D52",self.white)
                h=min(82,96//len(labels))
                top=y+74+j*(h+4)
                self.box(d,(x+11,top,x+353,top+h),fill,fill,18)
                self.text(d,(x+27,top+max(4,(h-52)//2)),label,64 if len(labels)==1 else 50,
                          ink,title=True,max_width=245)
                if tier is not None:
                    self.text(d,(x+329,top+max(4,(h-51)//2)),str(rating),62 if len(labels)==1 else 48,
                              ink,title=True,anchor="rt")
            self.text(d,(x+182,y+177),f"xPTS {value_text(week.get('xpts'),1)}",46,TEAL,anchor="mt")

    def _fade(self, im, bounds, time, start, paint, length=.3):
        """Paint a panel, easing it in instead of letting it pop onto the frame."""
        if time >= start + length:
            paint()
            return
        before = im.crop(bounds)
        paint()
        alpha = ease((time - start) / length)
        im.paste(Image.blend(before, im.crop(bounds), alpha), bounds[:2])

    def draw(self, card, time, *, chart_time=None):
        im=self.base.copy()
        self._head(im, card)
        d=ImageDraw.Draw(im)
        self._portrait(im,d,card,time)
        self._fade(im,(1740,318,2691,1525),time,.25,lambda: self._season(d,card,time))
        # The chart fades on the scene clock; its bars still follow chart_time.
        self._fade(im,(2730,318,3775,1119),time,.37,
                   lambda: self._chart(d,card,time if chart_time is None else chart_time))
        self._fade(im,(2730,1154,3775,1525),time,.68,lambda: self._market(d,card,time))
        self._fade(im,(67,1567,1681,1993),time,.48,lambda: self._week(d,card,time))
        self._fade(im,(1740,1567,3775,1993),time,.80,lambda: self._fixtures(d,card,time))
        return im
