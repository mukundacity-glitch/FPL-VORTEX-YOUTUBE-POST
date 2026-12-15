"""Studio scene layouts. Display only bound values; missing evidence stays visible."""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
from video_studio.production_preflight import approved_font, checked_asset
from video_studio.master_player_card import draw_master_card
from vortex.day1_club_palette import club_colour
from video_studio.player_board import value_text

TITLES={'intro':'INTRO & HOOK','intro_brief':'TRANSFER ANALYSIS','review':'MY GAMEWEEK REVIEW',
'team_stats':'TEAM STATISTICS','xg':'TOP xG PLAYERS','defcon':'DEFCON MONSTERS',
'game_state':'GAME STATE ANALYSIS','opponent_exploit':'OPPONENT EXPLOIT MATRIX',
'ownership':'TRANSFER MARKET & OWNERSHIP','next6_xpts':'TOP xPts · NEXT 6 GAMEWEEKS',
'chip_strategy':'CHIP STRATEGY','final':'FINAL THOUGHTS'}
REPORTS={'review':'MANAGER_REVIEW','team_stats':'TEAM_STATS','xg':'xG','defcon':'DEFCON',
'game_state':'GAME_STATE','opponent_exploit':'OPPONENT_EXPLOIT','ownership':'OWNERSHIP',
'next6_xpts':'NEXT6_XPTS','chip_strategy':'CHIP_STRATEGY'}
FIELDS={'TEAM_STATS':[('fpl_points_per_match','FPL PTS / MATCH',2),('goals_per_match','GOALS / MATCH',2),('xg_per_match','xG / MATCH',2),('clean_sheet_pct','CS %',1),('defcon_hits_per_match','DC HITS / MATCH',2)],
'xG':[('expected_goals_per90','xG / 90',2),('average_minutes','MIN / APP',0),('matches_played','APPS',0)],
'DEFCON':[('defcon_hit_pct','DC HIT %',1),('defensive_contribution_per90','DC / 90',2),('matches_played','APPS',0)],
'GAME_STATE':[('winning','WINNING %',1),('drawing','DRAWING %',1),('losing','LOSING %',1),('matches','MATCHES',0)],
'OPPONENT_EXPLOIT':[('npxg_per90','npxG / 90',2),('vulnerability_pct','VULNERABILITY %',1),('opportunity_score','OPPORTUNITY',2)],
'OWNERSHIP':[('ownership_pct','OWNERSHIP %',1),('price','PRICE £m',1)],
'NEXT6_XPTS':[('avg_xpts','xPts / GW',2),('total_xpts','TOTAL xPts',1),('total_xmins','xMins',0),('price','PRICE £m',1)]}
BG='#0B1521'; PANEL='#152438'; GOLD='#F5C542'; GREEN='#77D9AA'; WHITE='#FFFFFF'; MUTED='#CBD5E1'


def scene_panels(episode, bindings):
    scenes={r['section']:r for r in bindings['scenes']}
    if len(scenes)!=len(bindings['scenes']) or set(scenes)!=set(episode['script_order']):
        raise ValueError('Scene identity/order mismatch')
    reports=bindings['reports']
    output=[]
    for section in episode['script_order']:
        scene=scenes[section]
        sources=list(dict.fromkeys(([REPORTS[section]] if section in REPORTS else [])+scene['sources']))
        panels=[]
        for source in sources:
            report=bindings['next6_xpts'] if source=='NEXT6_XPTS' else reports.get(source)
            if report is None:
                panels.append({'type':'unavailable','title':source,'reason':bindings.get('blocked_reports',{}).get(source,'Verified source not available')})
            else:
                panels.append({'type':'report','source':source,'data':report})
        for row in scene['player_cards']:
            panels.append({'type':'player','row':row})
            if row.get('shot_heatmap'):
                panels.append({'type':'shot_heatmap','row':row})
        if scene['missing_player_ids'] or scene['ambiguous_players']:
            panels.append({'type':'unavailable','title':'PLAYER IDENTITY','reason':'Unresolved player or missing verified forecast'})
        if not panels:
            panels.append({'type':'editorial'})
        output.append({'section':section,'panels':panels})
    return output


class BoardRenderer:
    def __init__(self, episode, bindings, design, logo):
        self.profile=episode['render_profile']
        self.episode=episode
        self.bindings=bindings
        self.logo=Path(logo)
        self.bold=approved_font(design,'barlowcondensed/BarlowCondensed-Bold.ttf')
        self.body=approved_font(design,'barlow/Barlow-SemiBold.ttf')
        self.crests={int(k):checked_asset(v) for k,v in bindings['official_assets']['crests'].items()}
        self.w,self.h=self.profile['width'],self.profile['height']

    def render(self, section,panel,progress=1.):
        if panel['type']=='player':
            row=panel['row']
            a=self.bindings['official_assets']['players'][str(row['player_id'])]
            if (a['player_code'],a['team_id'],a['club_code'])!=(row['player_code'],row['team_id'],row['club_code']):
                raise ValueError('Player image identity mismatch')
            # Native preview, never final kit approval.
            image=draw_master_card(row,profile=self.profile['name'],portrait=checked_asset(a['portrait']),
                 crest=checked_asset(a['crest']),logo=self.logo,opponent_crests=self.crests,
                 name_font=self.bold,body_font=self.body,club_color=club_colour(a['club']),club_abbreviation=a['club'],
                 elapsed=max(0,min(20,20*progress)),observed=row.get('observed'))
            return image
        im=Image.new('RGB',(self.w,self.h),BG);d=ImageDraw.Draw(im)
        X=lambda x:round(x*self.w/3840);Y=lambda y:round(y*self.h/2160)
        def text(x,y,s,size=72,fill=WHITE,bold=False,anchor='lt',limit=None):
            s=str(s);fontpath=self.bold if bold else self.body
            f=ImageFont.truetype(str(fontpath),max(1,Y(size)))
            while limit and d.textlength(s,font=f)>X(limit) and size>48:
                size-=2;f=ImageFont.truetype(str(fontpath),max(1,Y(size)))
            if limit and d.textlength(s,font=f)>X(limit):raise ValueError('Slide text exceeds safe width')
            d.text((X(x),Y(y)),s,font=f,fill=fill,anchor=anchor)
        def rect(b,color,r=24):
            d.rounded_rectangle((X(b[0]),Y(b[1]),X(b[2]),Y(b[3])),radius=Y(r),fill=color)
        def line(x,y,s,limit=3400):
            text(x,y,s,64,MUTED,limit=limit)
        text(160,90,'FPL VORTEX',96,GOLD,True)
        text(3680,90,f"GAMEWEEK {self.episode['target_gameweek']}",82,GOLD,True,'rt')
        text(160,290,TITLES[section],140,WHITE,True,limit=3520)
        text(160,2010,'FPL VORTEX  ·  PREMIER LEAGUE ANALYTICS',58,MUTED)
        text(3680,2010,'DRAFT · DATA / TIMING REVIEW' if self.profile['name']=='draft' else 'PRIVATE REVIEW',58,GOLD,anchor='rt')
        kind=panel['type']
        if kind=='unavailable':
            rect((160,650,3680,1500),PANEL)
            text(240,780,'VERIFIED DATA UNAVAILABLE',140,GOLD,True,limit=3350)
            line(240,1030,panel['reason'],3300)
            line(240,1240,'No estimated substitute has been inserted.',3300)
        elif kind=='shot_heatmap':
            row=panel['row'];data=row['shot_heatmap']
            text(160,510,row['name'].upper(),120,GOLD,True,limit=3520)
            line(160,660,'VERIFIED NON-PENALTY SHOT LOCATIONS · NOT TOUCH OR MOVEMENT DATA')
            # Provider coordinate system, shown without an assumed attacking direction.
            left,top,right,bottom=300,830,2600,1810
            rect((left,top,right,bottom),'#133A2C',12)
            pitch='#B5E5D3'
            d.rectangle((X(left),Y(top),X(right),Y(bottom)),outline=pitch,width=max(1,Y(6)))
            mid=(left+right)/2;cy=(top+bottom)/2
            d.line((X(mid),Y(top),X(mid),Y(bottom)),fill=pitch,width=max(1,Y(5)))
            d.ellipse((X(mid-170),Y(cy-170),X(mid+170),Y(cy+170)),outline=pitch,width=max(1,Y(5)))
            for x0,x1 in ((left,left+340),(right-340,right)):
                d.rectangle((X(x0),Y(cy-260),X(x1),Y(cy+260)),outline=pitch,width=max(1,Y(5)))
            peak=max(b[2] for b in data['bins'])
            for x,y,n in data['bins']:
                if n<=0 or not 0<=x<10 or not 0<=y<7:raise ValueError('Invalid shot-density bin')
                if progress<=0:continue
                # Exact count per recorded bin; no synthetic coordinates or Gaussian noise.
                xx=left+(right-left)*(x+.5)/10; yy=top+(bottom-top)*(y+.5)/7
                radius=30+65*(n/peak)*progress
                d.ellipse((X(xx-radius),Y(yy-radius),X(xx+radius),Y(yy+radius)),fill=GOLD)
                text(xx,yy,n,52,BG,True,'mm')
            text(2750,1000,data['count'],160,GREEN,True)
            line(2750,1190,'LOCATED SHOTS',950)
            line(2750,1370,'Count per bin',950)
            line(2750,1530,'Provider pitch coordinates',950)
        elif kind=='editorial':
            text(160,730,'FPL VORTEX',220,GOLD,True,limit=3520)
            line(160,1100,'Gameweek analysis • manager decisions • verified model data')
        elif kind=='report':
            source=panel['source'];data=panel['data']
            if source in FIELDS:
                rows=data['rows'][:5]; fields=FIELDS[source]; n=len(fields)
                width=2050/n
                title={'xG':'SETTLED PLAYER xG','DEFCON':'SETTLED DEFCON HIT RATE',
                    'TEAM_STATS':'SETTLED CLUB STATISTICS','OWNERSHIP':'OVERALL OWNERSHIP',
                    'NEXT6_XPTS':'CANONICAL EXPECTED POINTS','GAME_STATE':'VERIFIED REGULATION GAME STATE',
                    'OPPONENT_EXPLOIT':'POSITION & VENUE ADJUSTED npxG'}[source]
                line(160,520,title)
                if data.get('settled_gameweeks'):
                    line(160,610,f"Settled through GW{max(data['settled_gameweeks'])}")
                if source=='NEXT6_XPTS':
                    line(160,610,'Forecast GWs '+', '.join(str(w) for w in data['weeks']))
                if source=='OWNERSHIP' and not data.get('transfer_counters_available'):
                    line(160,610,'Transfer counters unavailable · not effective ownership')
                text(230,760,'PLAYER / CLUB',56,MUTED,True)
                for i,(_,label,_) in enumerate(fields):
                    text(1600+(i+1)*width-24,760,label,54,MUTED,True,'rt',limit=width-35)
                for i,row in enumerate(rows):
                    y=850+i*200
                    if progress < (i+1)/max(len(rows),1)*.65:continue
                    rect((160,y,3680,y+172),PANEL)
                    text(220,y+46,str(i+1),90,GOLD,True)
                    text(420,y+48,row['name'],94,WHITE,True,limit=1100)
                    for j,(field,_,precision) in enumerate(fields):
                        text(1600+(j+1)*width-24,y+48,value_text(row.get(field),precision),90,GREEN,True,'rt',limit=width-35)
                if not rows:line(160,1000,'No eligible verified rows')
            elif source=='MANAGER_REVIEW':
                line(160,515,f"GW{data['gameweek']} · "+('PROVISIONAL' if data['provisional'] else 'SETTLED'))
                rect((160,650,3680,930),PANEL)
                for i,(k,label) in enumerate([('points','GW POINTS'),('overall_rank','OVERALL RANK'),('rank_movement','RANK MOVEMENT'),('bench_points','BENCH POINTS')]):
                    x=240+i*880
                    text(x,700,value_text(data.get(k),0),112,GREEN,True,limit=800)
                    text(x,835,label,56,MUTED,limit=800)
                # Official pick order; positional identities are not in the
                # legacy review payload. Do not invent formations.
                for i,p in enumerate(data['squad']):
                    x=160+(i%5)*704;y=1010+(i//5)*260
                    rect((x,y,x+666,y+215),PANEL)
                    text(x+25,y+20,p['name'],70,WHITE,True,limit=616)
                    tag='CAPTAIN' if p['captain'] else 'VICE' if p['vice_captain'] else 'BENCH' if p['slot']>11 else 'XI'
                    text(x+25,y+115,tag,54,GOLD)
            elif source=='CHIP_STRATEGY':
                line(160,540,'Generic model squads · not personalized chip timing')
                for i,(key,label) in enumerate([('wildcard','WILDCARD'),('free_hit','FREE HIT')]):
                    x=160+i*1780
                    rect((x,700,x+1700,1700),PANEL)
                    text(x+65,790,label,140,GOLD,True)
                    status=data[key].get('status','unknown')
                    text(x+65,1030,'Model status: '+str(status),78,WHITE,limit=1560)
                    line(x+65,1250,'No personal timing recommendation',1560)
            else:
                line(160,800,'Verified report has no supported visual layout.')
        return im
