"""Studio-only distinct intro popup and full analysis board.

All data comes from bound official observations and canonical predictions.
Shot density is not represented as a positional movement heatmap.
"""
from math import isfinite
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
from video_studio.render_contract import render_profile
from video_studio.player_board import value_text


def draw_studio_card(row, *, profile, portrait, crest, logo, opponent_crests,
                     name_font, body_font, club_color, club_abbreviation,
                     progress=1., intro=False, colors=None, title=''):
    spec=render_profile(profile);w,h=spec['width'],spec['height']
    X=lambda x:round(x*w/3840);Y=lambda y:round(y*h/2160)
    colors=colors or {};bg=colors.get('navy','#070D1F')
    panel=colors.get('navy_end','#0B1B3A');gold=colors.get('gold','#F5C542')
    white='#FFFFFF';muted='#CBD5E1';green='#77D9AA'
    im=Image.new('RGB',(w,h),bg);d=ImageDraw.Draw(im)
    def box(x,y,x2,y2,fill):
        d.rounded_rectangle((X(x),Y(y),X(x2),Y(y2)),radius=max(1,Y(18)),fill=fill)
    def text(x,y,s,size=62,fill=white,bold=True,anchor='lt',limit=None):
        s=str(s);path=name_font if bold else body_font
        font=ImageFont.truetype(str(path),max(1,Y(size)))
        while limit and d.textlength(s,font=font)>X(limit) and size>24:
            size-=2;font=ImageFont.truetype(str(path),max(1,Y(size)))
        if limit and d.textlength(s,font=font)>X(limit):raise ValueError('Studio card text overflow')
        d.text((X(x),Y(y)),s,font=font,fill=fill,anchor=anchor)
    def paste(path,x,y,x2,y2,alpha=1,upscale=False):
        with Image.open(path) as src:pic=src.convert('RGBA')
        tw,th=max(1,X(x2-x)),max(1,Y(y2-y))
        ratio=min(tw/pic.width,th/pic.height)
        if upscale or ratio<1:pic=pic.resize((max(1,round(pic.width*ratio)),max(1,round(pic.height*ratio))),Image.Resampling.LANCZOS)
        if alpha<1:pic.putalpha(pic.getchannel('A').point(lambda a:round(a*alpha)))
        im.paste(pic,(X(x)+(tw-pic.width)//2,Y(y)+(th-pic.height)//2),pic)
    obs=row.get('observed') or {}
    if obs and obs.get('player_id')!=row['player_id']:raise ValueError('Mismatched observed player')
    weeks=row['weeks']
    if not 1<=len(weeks)<=6 or any(q['status'] not in ('complete','blank') for q in weeks):
        raise ValueError('Unverified fixture horizon')
    pos=row['position'];pos=('GK','DEF','MID','FWD')[pos-1] if type(pos) is int else pos
    # Intro is a centered single portrait popup. Analysis reserves right half for evidence.
    l,r=(980,2860) if intro else (110,1880)
    span=r-l
    text(1920,80,title or ('INTRO & HOOK' if intro else 'PLAYER ANALYSIS'),90,gold,True,'mt',limit=3500)
    box(l,210,r,990,club_color)
    paste(crest,l+span*.38,240,r-80,940,alpha=.20,upscale=True)
    paste(portrait,l+20,225,l+span*.53,980,upscale=True)
    paste(logo,r-500,235,r-30,410,upscale=True)
    text(l+span*.51,575,row.get('full_name') or row['name'].upper(),104,white,True,limit=span*.46)
    text(l+span*.51,755,f'{pos}  /  {club_abbreviation}',67,white,True,limit=span*.46)
    paste(crest,l+span*.51,845,l+span*.51+110,960)
    box(l,1010,r,1280,panel)
    metrics=([('PRICE','£'+value_text(row['price'])+'m'),('OWN %',value_text(row.get('ownership_pct'),1)),
              ('TOP 10K OWN %',value_text(row.get('top10k_ownership_pct'),1)),
              ('xGI / 90',value_text(obs.get('expected_goal_involvements_per90'),2)),
              ('xG / 90',value_text(obs.get('expected_goals_per90'),2)),
              ('xA / 90',value_text(obs.get('expected_assists_per90'),2))] if intro else
             [('PRICE','£'+value_text(row['price'])+'m'),('EO %',value_text(row.get('effective_ownership_pct'),1)),
              ('xG / 90',value_text(obs.get('expected_goals_per90'),2)),
              ('xA / 90',value_text(obs.get('expected_assists_per90'),2)),
              ('NEXT GW xMINS',value_text(weeks[0].get('xmins'),0)),
              ('DEFCON / 90',value_text(obs.get('defensive_contribution_per90'),2))])
    for i,(label,val) in enumerate(metrics):
        cell=span/6;cx=l+(i+.5)*cell
        text(cx,1045,label,47,muted,True,'mt',limit=cell-12)
        text(cx,1125,val,77,green,True,'mt',limit=cell-12)
    # Four centered rows as in the reference, retaining canonical per-fixture colors.
    label_width=180;step=(span-label_width)/len(weeks)
    for idx,label in enumerate(('GW','FIXTURE','FDR','xPts')):
        text(l+label_width/2,1390+idx*140,label,58,muted,True,'mt',limit=label_width-12)
    for i,week in enumerate(weeks):
        xx=l+label_width+i*step
        text(xx+step/2,1390,f"GW{week['gw']}",53,white,True,'mt',limit=step-8)
        fs=week['fixtures']
        if not fs:
            text(xx+step/2,1530,'BGW',54,muted,True,'mt',limit=step-8);continue
        if len(fs)>2:raise ValueError('Too many fixtures for card')
        sub=step/len(fs)
        for j,f in enumerate(fs):
            left=xx+j*sub;mid=left+sub/2
            paste(opponent_crests[f['opponent_club_code']],left+5,1455,left+sub-5,1522)
            text(mid,1530,f"{f['opponent']}[{f['venue']}]",45,white,True,'mt',limit=sub-8)
            box(left+3,1640,left+sub-3,1768,f['fill'])
            text(mid,1665,f['fdr_text'],68,f['foreground'],True,'mt',limit=sub-12)
            text(mid,1810,value_text(f['xpts'],1),70,white,True,'mt',limit=sub-8)
    if not intro:
        left,right=1980,3730
        text((left+right)/2,240,'LAST 6 GAMEWEEKS · FPL POINTS',76,gold,True,'mt',limit=right-left)
        history=row.get('historical_points',[])
        if len(history)>6 or len({p['gw'] for p in history})!=len(history):raise ValueError('Invalid historical chart')
        values=[p['points'] for p in history if p['points'] is not None]
        if any(type(v) is not int for v in values):raise ValueError('Invalid historical points value')
        lo=min([0,*values]);hi=max([1,*values]);top,bottom=410,990
        yy=lambda v:bottom-(bottom-top)*(v-lo)/(hi-lo)
        for n in range(5):
            v=lo+(hi-lo)*n/4;y=yy(v)
            d.line((X(left+100),Y(y),X(right),Y(y)),fill='#365169',width=max(1,Y(2)))
            text(left+80,y,value_text(v,0),42,muted,False,'rm')
        if history:
            cell=(right-left-100)/len(history)
            for i,p in enumerate(history):
                x=left+100+i*cell;v=p['points'];cx=x+cell/2
                reveal=max(0,min(1,progress*len(history)-i))
                if v is None:text(cx,yy(0)-65,'N/A',52,muted,True,'mt',limit=cell-8)
                elif reveal>0:
                    y=yy(v*reveal);zero=yy(0)
                    if abs(y-zero)>1:box(x+cell*.15,min(y,zero),x+cell*.85,max(y,zero),green if v>=8 else gold if v>=4 else '#E4576B')
                    text(cx,min(y,zero)-55 if v>=0 else max(y,zero)+5,str(v) if reveal==1 else value_text(v*reveal,1),60,white,True,'mt',limit=cell-8)
                text(cx,1050,f"GW{p['gw']}",50,muted,True,'mt',limit=cell-8)
        else:text((left+right)/2,680,'HISTORICAL POINTS N/A',64,muted,True,'mt')
        text((left+right)/2,1190,'VERIFIED SHOT DENSITY',78,gold,True,'mt',limit=right-left)
        px,py,pr,pb=left+50,1330,right-50,1910
        box(px,py,pr,pb,'#143E30')
        d.rectangle((X(px+12),Y(py+12),X(pr-12),Y(pb-12)),outline='#B5E5D3',width=max(1,Y(4)))
        mid=(px+pr)/2;cy=(py+pb)/2
        d.line((X(mid),Y(py),X(mid),Y(pb)),fill='#B5E5D3',width=max(1,Y(4)))
        d.ellipse((X(mid-125),Y(cy-125),X(mid+125),Y(cy+125)),outline='#B5E5D3',width=max(1,Y(4)))
        data=row.get('shot_heatmap')
        if data and data.get('bins'):
            peak=max(b[2] for b in data['bins'])
            for bx,by,n in data['bins']:
                if not 0<=bx<10 or not 0<=by<7 or n<=0:raise ValueError('Invalid shot-density evidence')
                if progress<.65:continue
                xx=px+(pr-px)*(bx+.5)/10;yy0=py+(pb-py)*(by+.5)/7
                rad=20+45*n/peak
                d.ellipse((X(xx-rad),Y(yy0-rad),X(xx+rad),Y(yy0+rad)),fill=gold if n<peak else '#EF4444')
                text(xx,yy0,str(n),42,bg,True,'mm')
        else:text(mid,cy,'SHOT DATA N/A',70,white,True,'mm',limit=pr-px-40)
        text((left+right)/2,1950,'Shot locations only · not player tracking',48,muted,False,'mt',limit=right-left)
    text(1920,2070,'FPL VORTEX · VERIFIED HISTORICAL DATA / CANONICAL FORECAST',55,muted,True,'mt',limit=3500)
    return im
