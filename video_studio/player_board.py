"""Native-pixel VORTEX player board. Inputs must come from a verified snapshot.

No downloads or forecasting. Stage exact logo, crest, official portrait and fonts
before calling. A missing required asset or unsupported layout fails explicitly.
"""
from __future__ import annotations
import math
from pathlib import Path
from decimal import Decimal, ROUND_HALF_DOWN
from PIL import Image, ImageDraw, ImageFont, ImageOps
from video_studio.render_contract import render_profile

NAVY='#070D1F'; PANEL='#0B1B3A'; GOLD='#F5C542'; CYAN='#22D3EE'; WHITE='#FFFFFF'; MUTED='#AAB7C9'


def fdr_style(value):
    if isinstance(value,bool) or not isinstance(value,(int,float)) or not math.isfinite(value) or not 1<=value<=5:
        raise ValueError('Invalid fixture difficulty')
    rating=Decimal(str(value)).quantize(Decimal('.1'), rounding=ROUND_HALF_DOWN)
    fill='#47df81' if rating<=Decimal('2.6') else '#61d9f1' if rating<=Decimal('3.5') else '#d8dee9' if rating<=Decimal('4.0') else '#da265c'
    return str(rating),fill,WHITE if fill=='#da265c' else '#000000'


def value_text(value, decimals=1):
    if value is None: return 'N/A'
    if isinstance(value,bool) or not isinstance(value,(int,float)) or not math.isfinite(value):
        raise ValueError('Invalid numeric graphic value')
    return f'{value:,.{decimals}f}'


def build_card(player, forecast, observed):
    """Join a NEXT6_XPTS row to official roster and season observation by ID/code."""
    if forecast['player_id']!=player['id'] or forecast['player_code']!=player['code'] or forecast['team_id']!=player['team']:
        raise ValueError('Player identity mismatch')
    if observed is not None and observed['player_id']!=player['id']:
        raise ValueError('Historical identity mismatch')
    obs=observed or {}
    pos=player['element_type']
    if pos not in (1,2,3,4): raise ValueError('Unknown FPL position')
    metrics=[('OWN %',float(player['selected_by_percent']),1),('xPts / GW',forecast['avg_xpts'],1),('xMins • horizon',forecast['total_xmins'],0)]
    relevant=[('Saves / 90','saves_per90'),('CS','clean_sheets')] if pos==1 else ([('DEFCON / 90','defensive_contribution_per90'),('CS','clean_sheets'),('xGI / 90','expected_goal_involvements_per90')] if pos==2 else [('xG / 90','expected_goals_per90'),('xA / 90','expected_assists_per90'),('xGI / 90','expected_goal_involvements_per90')])
    metrics.extend((label,obs.get(key),1) for label,key in relevant)
    return {'name':player['web_name'],'player_id':player['id'],'player_code':player['code'],
            'club_code':forecast['club_code'],'position':('GK','DEF','MID','FWD')[pos-1],
            'price':forecast['price'],'metrics':metrics,'weeks':forecast['weeks']}


def draw_player_board(card, *, profile, portrait, crest, logo, title_font, name_font, body_font, club_color, season, reveal=3):
    """Draw directly at selected native resolution, with staged reveal 0..3.

    All layout coordinates are a 3840x2160 design grid transformed before drawing.
    No resized final raster. Caller binds reveals to measured speech cues.
    """
    if reveal not in (0,1,2,3): raise ValueError('Invalid reveal stage')
    p=render_profile(profile); w,h=p['width'],p['height']; scale=h/2160
    X=lambda v:round(v*w/3840); Y=lambda v:round(v*scale)
    im=Image.new('RGB',(w,h),NAVY); d=ImageDraw.Draw(im)
    def rect(bounds,fill):d.rectangle(tuple((X(v) if i%2==0 else Y(v)) for i,v in enumerate(bounds)),fill=fill)
    def font(path,size):return ImageFont.truetype(str(path),max(1,round(size*scale)))
    def label(x,y,text,size=56,color=WHITE,face=body_font,max_width=None,anchor='lt'):
        f=font(face,size); text=str(text)
        if max_width and d.textlength(text,font=f)>X(max_width):raise ValueError('Graphic text exceeds reserved width: '+text[:40])
        d.text((X(x),Y(y)),text,font=f,fill=color,anchor=anchor)
    def place(path,bounds,opacity=1):
        x,y,x2,y2=bounds; canvas=Image.open(path).convert('RGBA'); canvas.thumbnail((X(x2-x),Y(y2-y)),Image.Resampling.LANCZOS)
        if opacity<1:canvas.putalpha(canvas.getchannel('A').point(lambda v:round(v*opacity)))
        im.paste(canvas,(X(x)+(X(x2-x)-canvas.width)//2,Y(y)+(Y(y2-y)-canvas.height)//2),canvas)
    for asset in (portrait,crest,logo,title_font,name_font,body_font):
        if not Path(asset).is_file():raise ValueError('Missing required approved graphic asset')
    # Brand and title rail. Identity and analysis are separate content regions.
    place(logo,(160,100,990,380)); label(3680,180,season,65,MUTED,max_width=1000,anchor='rt')
    label(160,410,'PLAYER ANALYSIS',220,WHITE,title_font,max_width=3520)
    rect((160,670,3680,680),GOLD)
    rect((160,730,1450,1840),PANEL); rect((1510,730,3680,1840),PANEL)
    # Team color and crest watermark are confined to the portrait block.
    rect((160,730,1450,1280),club_color); place(crest,(450,750,1160,1260),.18)
    place(portrait,(380,735,1260,1280)); place(crest,(200,760,360,920)); place(logo,(1130,760,1410,875))
    label(205,1310,card['name'],110,WHITE,name_font,max_width=1190)
    label(205,1435,f"{card['position']}  •  £{value_text(card['price'])}m",64,GOLD,max_width=1190)
    if reveal>=1:
        for i,(key,val,decimals) in enumerate(card['metrics'][:6]):
            col=i%3; row=i//3; x=205+col*405; y=1545+row*138
            label(x,y,key,48,MUTED,max_width=385)
            label(x,y+56,value_text(val,decimals),68,CYAN,name_font,max_width=385)
    label(1570,780,'NEXT GAMEWEEKS',100,WHITE,name_font,max_width=2050)
    label(1570,900,'FDR  •  projected points per fixture',56,MUTED,max_width=2050)
    if reveal>=2:
        columns=(1580,1950,2650,3550)
        for x,key in zip(columns,('GW','OPPONENT','FDR','xPts')):label(x,1000,key,56,GOLD,anchor='rt' if key=='xPts' else 'lt')
        rows=[]
        for week in card['weeks']:
            fixtures=week['fixtures']
            if fixtures:
                for f in fixtures: rows.append((week['gw'],f"{f['opponent']} [{f['venue']}]",f['fdr'],f['xpts']))
            else:rows.append((week['gw'],'BGW' if week['status']=='blank' else 'TBC',None,0 if week['status']=='blank' else None))
        if not rows or len(rows)>8:raise ValueError('Split dense fixture horizon across separate boards')
        step=min(105,720//len(rows))
        for i,(gw,opp,fdr,xpts) in enumerate(rows):
            y=1090+i*step
            if i%2==0:rect((1550,y-12,3640,y+step-15),'#112447')
            label(columns[0],y,f'GW{gw}',56,WHITE,max_width=330)
            label(columns[1],y,opp,56,WHITE,max_width=620)
            if fdr is not None:
                val,fill,fg=fdr_style(fdr); rect((2610,y-8,2910,y+65),fill);label(2760,y,val,56,fg,anchor='mt')
            else:label(columns[2],y,'—',56,MUTED)
            if reveal>=3:label(columns[3],y,value_text(xpts),62,CYAN,name_font,anchor='rt')
    rect((160,1890,3680,1896),'#253550')
    label(160,1940,'VORTEX  •  Official observations / model projections',48,MUTED,max_width=2700)
    label(3680,1940,'xPts are estimates',48,MUTED,max_width=800,anchor='rt')
    return im
