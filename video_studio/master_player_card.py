"""Reference-style player board with independent sequential animation cues.

The renderer accepts only staged data and assets; no network or model calculation.
"""
from math import isfinite
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, ImageOps
from video_studio.player_board import fdr_style, value_text
from video_studio.render_contract import render_profile

BG = '#0B1521'
PANEL = '#152438'
MUTED = '#AAB7C9'
GOLD = '#F5C542'
GREEN = '#77D9AA'
WHITE = '#FFFFFF'
BLUE = '#4688A2'


def reveal_progress(elapsed, start, duration, count):
    """Non-overlapping bar intervals; caller can supply narration-aligned times."""
    if not all(isfinite(v) for v in (elapsed, start, duration)) or duration <= 0 or not 1 <= count <= 6:
        raise ValueError('Invalid reveal timing')
    return tuple(max(0., min(1., (elapsed-start)*count/duration-i)) for i in range(count))


def draw_master_card(row, *, profile, portrait, crest, logo, opponent_crests,
                     name_font, body_font, club_color, club_abbreviation, elapsed,
                     observed=None, bar_start=5., bar_duration=6.,
                     heatmap_start=11., heatmap_duration=6., comparison_price=None,
                     fill_portrait=False, text_scale=1., xpts_decimals=2, palette=None):
    palette = palette or {}
    bg, panel, muted, gold, green, ink, blue = (palette.get(k, default) for k, default in
        (('bg',BG),('panel',PANEL),('muted',MUTED),('gold',GOLD),('green',GREEN),('white',WHITE),('blue',BLUE)))
    if not isfinite(text_scale) or not 1 <= text_scale <= 1.2:
        raise ValueError('Invalid player-card text scale')
    if type(xpts_decimals) is not int or xpts_decimals not in (1, 2):
        raise ValueError('Invalid expected-points precision')
    weeks = row['weeks']
    if not 1 <= len(weeks) <= 6 or len({w['gw'] for w in weeks}) != len(weeks):
        raise ValueError('Invalid verified horizon')
    if any(w['status'] not in ('complete', 'blank') for w in weeks):
        raise ValueError('Unresolved forecast cannot be graphed')
    if observed is not None and observed.get('player_id') != row['player_id']:
        raise ValueError('Observation identity mismatch')
    observed = observed or {}
    for asset in (portrait, crest, logo, name_font, body_font):
        if not Path(asset).is_file():
            raise ValueError('Missing approved player graphic asset')
    for w in weeks:
        if len(w['fixtures']) > 2:
            raise ValueError('More than two fixtures require a separate board')
        for f in w['fixtures']:
            if f['opponent_club_code'] not in opponent_crests or not Path(opponent_crests[f['opponent_club_code']]).is_file():
                raise ValueError('Missing opponent crest')
    profile_spec = render_profile(profile)
    width, height = profile_spec['width'], profile_spec['height']
    X = lambda v: round(v*width/3840)
    Y = lambda v: round(v*height/2160)
    canvas = Image.new('RGB', (width, height), bg)
    d = ImageDraw.Draw(canvas)
    def rect(b, fill, radius=20):
        if b[2] <= b[0] or b[3] <= b[1]:
            return
        d.rounded_rectangle((X(b[0]), Y(b[1]), X(b[2]), Y(b[3])), radius=max(0,Y(radius)), fill=fill)
    def text(x, y, value, size, color=ink, bold=False, anchor='lt', limit=None):
        value = str(value)
        size *= text_scale
        while True:
            font = ImageFont.truetype(str(name_font if bold else body_font), max(1,Y(size)))
            if not limit or d.textlength(value,font=font) <= X(limit):
                break
            size -= 2
            if size < 24:
                raise ValueError('Text does not fit player board')
        d.text((X(x),Y(y)), value, font=font, fill=color, anchor=anchor)
    def asset(path, bounds, *, fill=False):
        x,y,x2,y2 = bounds
        with Image.open(path) as source:
            image = source.convert('RGBA')
        if fill:
            box=image.getchannel('A').point(lambda value:255 if value>8 else 0).getbbox()
            if not box:
                raise ValueError('Official portrait has no visible image')
            image=ImageOps.contain(image.crop(box),(X(x2-x),Y(y2-y)),Image.Resampling.LANCZOS)
        else:
            image.thumbnail((X(x2-x),Y(y2-y)),Image.Resampling.LANCZOS)
        canvas.paste(image,(X(x)+(X(x2-x)-image.width)//2,Y(y)+(Y(y2-y)-image.height)//2),image)
    asset(logo,(85,40,580,145))
    text(3750,75,f"GW{weeks[0]['gw']} ANALYSIS",62,muted,anchor='rt')
    rect((90,175,1350,1720),panel)
    rect((90,175,1350,1350),club_color)
    asset(portrait,(105,190,1335,1340),fill=fill_portrait)
    # The bright crest is above the portrait and stays within its bounds.
    rect((1100,195,1325,420),WHITE,28)
    asset(crest,(1110,205,1315,410))
    text(135,1390,row['name'].upper(),106,bold=True,limit=1160)
    position = row['position']
    if type(position) is int:
        position = ('GK','DEF','MID','FWD')[position-1]
    text(135,1520,f'{club_abbreviation} · {position}',62,muted,limit=1160)
    text(135,1610,'£'+value_text(row['price'])+'m',94,gold,True)
    text(1430,195,'PROJECTED PERFORMANCE',65,muted)
    metric3 = ('Saves / 90', observed.get('saves_per90')) if position == 'GK' else (
        ('DEFCON / 90', observed.get('defensive_contribution_per90')) if position == 'DEF'
        else ('xG / 90',observed.get('expected_goals_per90')))
    metrics = [('xPts / GW',row['avg_xpts'],xpts_decimals),
               (f'{len(weeks)}-GW xMins',row['total_xmins'],0),
               (metric3[0],metric3[1],2),
               ('Mins / appearance',observed.get('average_minutes'),0)]
    for i,(label,val,precision) in enumerate(metrics):
        x=1430+(i%2)*1160; y=300+(i//2)*315
        rect((x,y,x+1110,y+280),panel)
        if elapsed >= 1+i*.65:
            text(x+38,y+35,value_text(val,precision),118,green,True,limit=1000)
            text(x+38,y+190,label,60,muted,limit=1000)
    text(1430,965,f'EXPECTED POINTS — NEXT {len(weeks)} GAMEWEEKS',60,muted,limit=2300)
    n=len(weeks); step=2300/n; bar_base=1310
    values=[w['xpts'] for w in weeks]
    if any(type(v) not in (int,float) or not isfinite(v) for v in values):
        raise ValueError('Invalid weekly xPts')
    # Preserve negative values rather than misrepresenting them as zero.
    lo=min(0.,min(values)); hi=max(1.,max(values)); span=hi-lo
    bar_height = 208 if palette else 240
    zero=bar_base-bar_height*(0-lo)/span
    progress=reveal_progress(elapsed,bar_start,bar_duration,n)
    heat=reveal_progress(elapsed,heatmap_start,heatmap_duration,n)
    text(1430,1400,'FIXTURE DIFFICULTY · OPPONENT / H-A / FDR / xPts',52,muted,limit=2300)
    for i,w in enumerate(weeks):
        x=1430+i*step; cx=x+step/2
        v=values[i]; p=progress[i]
        if p>0:
            tip=zero-bar_height*v*p/span
            if v:
                rect((x+12,min(zero,tip),x+step-12,max(zero,tip)),green if v>=6 else blue,14)
            text(cx, min(zero,tip)-52 if v>=0 else max(zero,tip)+9,value_text(v*p),54,ink,True,anchor='mt')
        text(cx,1340,f"GW{w['gw']}",50,muted,anchor='mt')
        if heat[i] <= 0:
            continue
        fixtures=w['fixtures']
        if not fixtures:
            rect((x+8,1470,x+step-8,1710),panel)
            text(cx,1575,'BGW',56,muted,anchor='mt')
            continue
        tile_width=(step-20)/len(fixtures)
        for j,f in enumerate(fixtures):
            left=x+10+j*tile_width; right=left+tile_width-6; mid=(left+right)/2
            rating,fill,fg=fdr_style(f['fdr'])
            rect((left,1470,right,1710),fill,14)
            asset(opponent_crests[f['opponent_club_code']],(left+10,1480,right-10,1575))
            text(mid,1580,f"{f['opponent']} [{f['venue']}]",42,fg,True,anchor='mt',limit=tile_width-15)
            text(mid,1635,f"{rating} · {value_text(f['xpts'])}",44,fg,True,anchor='mt',limit=tile_width-15)
    rect((90,1780,3750,1970),panel)
    if comparison_price is not None:
        difference=comparison_price-row['price']
        text(130,1830,'BUDGET DIFFERENCE',64,green,True)
        text(3700,1830,('£'+value_text(abs(difference))+'m '+('saved' if difference>=0 else 'extra')),84,green,True,anchor='rt')
    else:
        text(130,1830,'CANONICAL FORECAST',64,green,True)
        text(3700,1830,value_text(row['total_xpts'])+' total xPts',84,green,True,anchor='rt')
    text(90,2040,'FPL VORTEX · PREMIER LEAGUE ANALYTICS',54,muted)
    text(3750,2040,'Forecast estimates · observed rates labelled',46,muted,anchor='rt')
    return canvas
