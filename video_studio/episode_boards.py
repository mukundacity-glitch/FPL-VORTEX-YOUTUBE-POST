"""Studio scene layouts. Display only bound values; missing evidence stays visible."""
from pathlib import Path
import json
from functools import lru_cache
from PIL import Image, ImageDraw, ImageFont
from video_studio.production_preflight import approved_font, checked_asset
from video_studio.master_player_card import draw_master_card
from vortex.day1_club_palette import club_colour
from video_studio.player_board import value_text

TITLES={'intro':'INTRO & HOOK','intro_brief':'INTRO BRIEF / WHY?','review':'MY GAMEWEEK REVIEW',
'team_stats':'TEAM STATISTICS','xg':'TOP xG PLAYERS','defcon':'DEFCON MONSTERS',
'game_state':'GAME STATE ANALYSIS','opponent_exploit':'OPPONENT EXPLOIT MATRIX',
'ownership':'TRANSFER MARKET & OWNERSHIP','next6_xpts':'TOP xPts – NEXT 6 GAMEWEEKS',
'chip_strategy':'CHIP STRATEGY','final':'FINAL THOUGHTS'}
REPORTS={'review':'MANAGER_REVIEW','team_stats':'TEAM_STATS','xg':'xG','defcon':'DEFCON',
'game_state':'GAME_STATE','opponent_exploit':'OPPONENT_EXPLOIT','ownership':'OWNERSHIP',
'next6_xpts':'NEXT6_XPTS','chip_strategy':'CHIP_STRATEGY'}
FIELDS={'TEAM_STATS':[('matches_played','MP',0),('fpl_points_per_match','FPL PTS / MATCH',2),('goals_per_match','GOALS / MATCH',2),('xg_per_match','xG / MATCH',2),('clean_sheets','CS',0),('clean_sheet_pct','CS %',1),('defcon_hits_per_match','DC HITS / MATCH',2)],
'xG':[('expected_goals_per90','xG / 90',2),('average_minutes','MIN / APP',0),('points_per90','PTS/90',2),('goals_per90','G/90',2),('expected_assists_per90','xA/90',2),('chances_created_per90','CC/90',2),('penalties_scored','PENS',0)],
'DEFCON':[('defcon_hit_pct','DC HIT %',1),('defcon_threshold_hits','HITS',0),('average_minutes','MIN / APP',0),('points_per90','PTS/90',2),('defensive_contribution_per90','DC / 90',2),('clean_sheets','CS',0)],
'GAME_STATE':[('winning','WINNING %',1),('drawing','DRAWING %',1),('losing','LOSING %',1),('matches','MATCHES',0)],
'OPPONENT_EXPLOIT':[('npxg_per90','npxG / 90',2),('vulnerability_pct','VULNERABILITY %',1),('opportunity_score','OPPORTUNITY',2)],
'OWNERSHIP':[('ownership_pct','OWNERSHIP %',1),('price','PRICE £m',1),('transfers_in','IN',0),('net_transfers','NET',0)],
'NEXT6_XPTS':[('avg_xpts','xPts / GW',2),('total_xpts','TOTAL xPts',1),('total_xmins','xMins',0),('price','PRICE £m',1)]}
OPTIONAL_FIELDS={'xG':{'chances_created_per90','penalties_scored'}}
BG='#070D1F'; PANEL='#0B1B3A'; GOLD='#F5C542'; GREEN='#22C55E'; WHITE='#FFFFFF'; MUTED='#CBD5E1'
BOARD_ROWS=16
SHORT_LABELS={'FPL PTS / MATCH':'FPL PTS','GOALS / MATCH':'G/M','xG / MATCH':'xG/M','DC HITS / MATCH':'DC/M','OWNERSHIP %':'OWN %','VULNERABILITY %':'VULN %','OPPORTUNITY':'SCORE','TOTAL xPts':'xPts','PRICE £m':'£m','WINNING %':'WIN %','DRAWING %':'DRAW %','LOSING %':'LOSS %','DC HIT %':'DC %','MIN / APP':'MIN/APP','DC / 90':'DC/90','xG / 90':'xG/90','npxG / 90':'npxG/90','xPts / GW':'xPts/GW','MATCHES':'M'}


def ranked_rows(data):
    return data['rows'][:BOARD_ROWS]


def row_slot(index):
    if not 0<=index<BOARD_ROWS:raise ValueError('Invalid ranked row index')
    return (160+1800*(index//8), 650+160*(index%8))


def scene_panels(episode, bindings):
    scenes={r['section']:r for r in bindings['scenes']}
    if len(scenes)!=len(bindings['scenes']) or set(scenes)!=set(episode['script_order']):
        raise ValueError('Scene identity/order mismatch')
    reports=bindings['reports']
    output=[]
    for section in episode['script_order']:
        scene=scenes[section]
        sources=[REPORTS[section]] if section in REPORTS else list(dict.fromkeys(scene['sources']))
        panels=[]
        for source in sources:
            report=bindings['next6_xpts'] if source=='NEXT6_XPTS' else reports.get(source)
            if report is None:
                panels.append({'type':'unavailable','title':source,'reason':bindings.get('blocked_reports',{}).get(source,'Verified source not available')})
            else:
                panels.append({'type':'report','source':source,'data':report})
                if source=='CHIP_STRATEGY' and report.get('reference_timing'):
                    panels.append({'type':'chip_timing','data':report['reference_timing']})
                if source=='OWNERSHIP' and section=='ownership' and report.get('transfer_counters_available'):
                    panels.append({'type':'transfer_market','data':report})
                if source=='NEXT6_XPTS' and section=='next6_xpts' and report['rows'] and report['rows'][0].get('weeks'):
                    panels.append({'type':'next6_fixtures','data':report})
        for row in (scene['player_cards'] if section not in REPORTS else []):
            panels.append({'type':'player','row':row})
            if row.get('shot_heatmap'):
                panels.append({'type':'shot_heatmap','row':row})
        if (scene['missing_player_ids'] or scene['ambiguous_players']) and section not in REPORTS:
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
        self.colors=json.loads((Path(design)/'tokens.json').read_bytes())['colors']
        self.player_assets=bindings['official_assets']['players']
        self.player_paths={str(k):{part:checked_asset(v[part]) for part in ('portrait','crest')} for k,v in self.player_assets.items()}
        self.team_codes=bindings.get('team_codes',{})

    @staticmethod
    @lru_cache(maxsize=512)
    def asset_image(path,width,height):
        with Image.open(path) as source:
            image=source.convert('RGBA')
        image.thumbnail((width,height),Image.Resampling.LANCZOS)
        return image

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
            # Preserve the approved hero layout; identify the actual chapter in
            # the otherwise unused header area.
            draw=ImageDraw.Draw(image)
            size=64
            while size>=36:
                font=ImageFont.truetype(str(self.bold),max(1,round(size*self.h/2160)))
                if draw.textlength(TITLES[section],font=font)<=self.w*.62:break
                size-=2
            draw.text((self.w/2,round(82*self.h/2160)),TITLES[section],font=font,fill=GOLD,anchor='mt')
            return image
        im=Image.new('RGB',(self.w,self.h),self.colors['navy']);d=ImageDraw.Draw(im)
        X=lambda x:round(x*self.w/3840);Y=lambda y:round(y*self.h/2160)
        def text(x,y,s,size=72,fill=WHITE,bold=False,anchor='lt',limit=None,min_size=48):
            s=str(s);fontpath=self.bold if bold else self.body
            f=ImageFont.truetype(str(fontpath),max(1,Y(size)))
            while limit and d.textlength(s,font=f)>X(limit) and size>min_size:
                size-=2;f=ImageFont.truetype(str(fontpath),max(1,Y(size)))
            if limit and d.textlength(s,font=f)>X(limit):raise ValueError('Slide text exceeds safe width')
            d.text((X(x),Y(y)),s,font=f,fill=fill,anchor=anchor)
        def rect(b,color,r=24):
            d.rounded_rectangle((X(b[0]),Y(b[1]),X(b[2]),Y(b[3])),radius=Y(r),fill=color)
        def line(x,y,s,limit=3400):
            text(x,y,s,64,MUTED,limit=limit)
        def image_asset(path,x,y,width,height):
            pic=self.asset_image(str(path),max(1,X(width)),max(1,Y(height)))
            im.paste(pic,(X(x)+(X(width)-pic.width)//2,Y(y)+(Y(height)-pic.height)//2),pic)
        def row_identity(row,x,y):
            if 'player_id' in row:
                record=self.player_paths[str(row['player_id'])]
                image_asset(record['portrait'],x,y,130,140)
                image_asset(record['crest'],x+98,y+80,62,62)
                return 175
            code=self.team_codes[str(row['team_id'])]
            image_asset(self.crests[code],x+12,y+12,115,115)
            return 145
        def pitch_board(squad,x,y,w,h):
            if len(squad)!=15 or sorted(p['slot'] for p in squad)!=list(range(1,16)):
                raise ValueError('Expected official eleven plus four bench players')
            pos={1:'GK',2:'DEF',3:'MID',4:'FWD','GKP':'GK','GK':'GK','DEF':'DEF','MID':'MID','FWD':'FWD'}
            starters=sorted((p for p in squad if p['slot']<=11),key=lambda p:p['slot'])
            groups=[[p for p in starters if pos.get(p['position'])==role] for role in ('GK','DEF','MID','FWD')]
            if sum(map(len,groups))!=11 or not all(groups):
                raise ValueError('Missing verified pitch positions')
            field_h=h*.76
            rect((x,y,x+w,y+field_h),'#123B33',20)
            pitch='#6A9D87'
            d.rectangle((X(x+20),Y(y+20),X(x+w-20),Y(y+field_h-20)),outline=pitch,width=max(1,Y(4)))
            d.line((X(x+20),Y(y+field_h/2),X(x+w-20),Y(y+field_h/2)),fill=pitch,width=max(1,Y(4)))
            cx=x+w/2;cy=y+field_h/2;rad=min(w,field_h)*.12
            d.ellipse((X(cx-rad),Y(cy-rad),X(cx+rad),Y(cy+rad)),outline=pitch,width=max(1,Y(4)))
            def player(p,center,top,space,band_h):
                if progress < p['slot']/15*.65:return
                pic=self.player_paths[str(p['player_id'])]
                face=min(150,band_h*.58,space*.48)
                image_asset(pic['portrait'],center-face/2,top,face,face)
                image_asset(pic['crest'],center+face*.14,top+face*.57,face*.43,face*.43)
                text(center,top+face+3,p['name'],56,WHITE,True,'mt',limit=space-16,min_size=34)
                tag='C' if p.get('captain') else 'VC' if p.get('vice_captain') else ''
                if p.get('xpts') is not None:tag=(tag+' · ' if tag else '')+value_text(p['xpts'],1)+' xPts'
                if tag:text(center,top+face+61,tag,46,GOLD,True,'mt',limit=space-16,min_size=34)
            band=field_h/4
            for row,group in enumerate(groups):
                cell=w/len(group)
                for k,p in enumerate(group):player(p,x+(k+.5)*cell,y+row*band+8,cell,band)
            bench=sorted((p for p in squad if p['slot']>11),key=lambda p:p['slot'])
            by=y+field_h+8
            rect((x,by,x+w,y+h),self.colors['navy_end'])
            text(x+18,by+6,'BENCH',46,MUTED,True)
            cell=w/4
            for k,p in enumerate(bench):player(p,x+(k+.5)*cell,by+54,cell,h-field_h-60)
        image_asset(self.logo,160,65,340,125)
        text(530,82,'FPL VORTEX',102,GOLD,True)
        text(3680,90,f"GAMEWEEK {self.episode['target_gameweek']}",82,GOLD,True,'rt')
        d.line((X(160),Y(220),X(3680),Y(220)),fill=self.colors['gold'],width=max(1,Y(5)))
        text(160,275,TITLES[section],145,WHITE,True,limit=3520)
        text(160,2020,'@FPLVORTEX  ·  @FPLVORTEXM',58,MUTED)
        text(3680,2020,'DRAFT · REVIEW' if self.profile['name']=='draft' else 'PRIVATE REVIEW',58,GOLD,anchor='rt')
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
            record=self.player_paths[str(row['player_id'])]
            image_asset(record['portrait'],2720,780,920,550)
            image_asset(record['crest'],3450,810,180,180)
            text(2750,1370,data['count'],140,GREEN,True)
            line(2750,1520,'LOCATED SHOTS',950)
            line(2750,1650,'Count per bin',950)
        elif kind=='editorial':
            text(160,730,'FPL VORTEX',220,GOLD,True,limit=3520)
            line(160,1100,'Gameweek analysis • manager decisions • verified model data')
        elif kind=='chip_timing':
            data=panel['data']
            line(160,465,f"REFERENCE SQUAD · GW{data['gameweek']}–GW{data['planning_through']} · EXPECTED GAINS")
            order=(('bboost','BENCH BOOST'),('wildcard','WILDCARD'),('freehit','FREE HIT'),('3xc','TRIPLE CAPTAIN'))
            weeks=list(range(data['gameweek'],min(39,data['gameweek']+5)))
            for i,(chip,label) in enumerate(order):
                y=620+i*315
                rect((160,y,3680,y+290),self.colors['navy_end'])
                text(200,y+23,label,74,GOLD,True,limit=680)
                choices=data['picks_by_window'].get(chip,[])
                for j,pick in enumerate(choices[:2]):
                    text(200,y+112+j*70,f"GW{pick['gw']} · {pick['xpts']:+.1f} xPts",52,WHITE,True,limit=680)
                if not choices:text(200,y+125,'NO JOINT PICK',50,MUTED,True,limit=680)
                by_gw={r['gw']:r for r in data['rows'][chip]}
                for j,w in enumerate(weeks):
                    x=960+j*530
                    row=by_gw.get(w,{})
                    value=row.get('xpts')
                    rect((x,y+32,x+485,y+250),PANEL)
                    text(x+242,y+55,f'GW{w}',53,MUTED,True,'mt')
                    text(x+242,y+130,'TBC' if value is None else f'{value:+.1f}',82,
                         MUTED if value is None else GREEN if value>=0 else self.colors.get('red',MUTED),True,'mt',limit=460)
            line(160,1950,'Standalone weekly gains · left: joint schedule marginal gains · reference squad, not personal advice')
        elif kind=='transfer_market':
            data=panel['data']
            line(160,465,'EVENT TRANSFERS · '+str(data['calculated_at'])[:16].replace('T',' ')+' UTC')
            for column,(key,title,field,color) in enumerate((
                    ('transfer_in_rows','MOST TRANSFERRED IN','transfers_in',GREEN),
                    ('transfer_out_rows','MOST TRANSFERRED OUT','transfers_out',self.colors['red']))):
                x=160+1800*column
                text(x+20,560,title,60,GOLD,True)
                text(x+1110,575,'TRANSFERS',48,MUTED,True,'rt')
                text(x+1430,575,'OWN %',48,MUTED,True,'rt')
                text(x+1700,575,'£m',48,MUTED,True,'rt')
                for j,row in enumerate(data[key][:8]):
                    if progress < (j+1)/8*.65:continue
                    _,y=row_slot(j)
                    rect((x,y,x+1720,y+145),self.colors['navy_end'])
                    if j<5:rect((x,y,x+12,y+145),GOLD,4)
                    text(x+28,y+40,j+1,68,GOLD,True,limit=70)
                    offset=row_identity(row,x+100,y+2)
                    text(x+100+offset,y+45,row['name'],61,WHITE,True,limit=550,min_size=36)
                    text(x+1110,y+42,f"{int(row[field]):,}",63,color,True,'rt',limit=270,min_size=36)
                    text(x+1430,y+42,value_text(row['ownership_pct'],1)+'%',62,GREEN,True,'rt',limit=280)
                    text(x+1700,y+42,value_text(row['price'],1),62,GOLD,True,'rt',limit=230)
            line(160,1950,'Current master market snapshot · overall ownership, not EO')
        elif kind=='next6_fixtures':
            data=panel['data'];weeks=data['weeks'];rows=ranked_rows(data)
            if not 1<=len(weeks)<=6:raise ValueError('Invalid canonical fixture window')
            line(160,465,'FIXTURE DIFFICULTY · OPPONENT / H-A / FDR / xPts')
            tile_w=1110/len(weeks)
            for col in range(2):
                x=160+1800*col
                for j,w in enumerate(weeks):
                    text(x+590+(j+.5)*tile_w,575,f'GW{w}',52,MUTED,True,'mt')
            for i,row in enumerate(rows):
                if progress < (i+1)/max(len(rows),1)*.65:continue
                x,y=row_slot(i)
                rect((x,y,x+1720,y+145),self.colors['navy_end'])
                text(x+25,y+45,i+1,66,GOLD,True,limit=70)
                row_identity(row,x+100,y+2)
                text(x+275,y+45,row['name'],56,WHITE,True,limit=290,min_size=34)
                if [week['gw'] for week in row['weeks']]!=weeks:
                    raise ValueError('Player fixture horizon differs from report')
                for j,week in enumerate(row['weeks']):
                    tx=x+590+j*tile_w
                    fixtures=week['fixtures']
                    if not fixtures:
                        rect((tx+4,y+7,tx+tile_w-4,y+138),PANEL)
                        text(tx+tile_w/2,y+51,'BGW',44,MUTED,True,'mt')
                        continue
                    sub=tile_w/len(fixtures)
                    for k,fixture in enumerate(fixtures):
                        left=tx+k*sub;mid=left+sub/2
                        rect((left+3,y+7,left+sub-3,y+138),fixture['fill'],8)
                        fg=fixture['foreground']
                        label=fixture['opponent']+'['+fixture['venue']+']'
                        text(mid,y+16,label,42,fg,True,'mt',limit=sub-8,min_size=28)
                        text(mid,y+57,fixture['fdr_text'],42,fg,True,'mt',limit=sub-8,min_size=28)
                        text(mid,y+99,value_text(fixture['xpts'],1),42,fg,True,'mt',limit=sub-8,min_size=28)
            line(160,1950,'Canonical fixture xPts · double fixtures remain separate')
        elif kind=='report':
            source=panel['source'];data=panel['data']
            if source in FIELDS:
                rows=ranked_rows(data);fields=FIELDS[source];n=len(fields)
                name_end=600 if n>=6 else 680
                metric_width=(1695-name_end)/n
                title={'xG':'PLAYER xG / 90','DEFCON':'DEFCON HIT RATE',
                    'TEAM_STATS':'CLUB STATISTICS','OWNERSHIP':'OVERALL OWNERSHIP',
                    'NEXT6_XPTS':'CANONICAL EXPECTED POINTS','GAME_STATE':'VERIFIED REGULATION GAME STATE',
                    'OPPONENT_EXPLOIT':'POSITION & VENUE ADJUSTED npxG'}[source]
                scope=title
                if data.get('observed_period') and source!='OWNERSHIP':
                    period=data['observed_period'];scope+=f" · Through GW{period['gameweek']}"
                    if period['provisional']:scope+=' · PROVISIONAL'
                elif data.get('settled_gameweeks'):
                    scope+=f" · Through GW{max(data['settled_gameweeks'])}"
                if source=='NEXT6_XPTS':
                    scope+=' · GWs '+', '.join(str(w) for w in data['weeks'])
                if source=='OWNERSHIP' and not data.get('transfer_counters_available'):
                    scope+=' · Not effective ownership'
                line(160,465,scope)
                for column in range(2):
                    x=160+1800*column
                    rect((x,555,x+1720,635),self.colors['navy_end'])
                    text(x+50,570,'#',54,MUTED,True)
                    text(x+235,570,'PLAYER / CLUB',54,MUTED,True,limit=480)
                    for j,(_,label,_) in enumerate(fields):
                        text(x+name_end+(j+1)*metric_width-16,570,SHORT_LABELS.get(label,label),48,MUTED,True,'rt',limit=metric_width-20,min_size=28)
                for i,row in enumerate(rows):
                    if progress < (i+1)/max(len(rows),1)*.65:continue
                    x,y=row_slot(i)
                    rect((x,y,x+1720,y+145),self.colors['navy_end'])
                    if i==panel.get('active_rank'):
                        d.rounded_rectangle((X(x),Y(y),X(x+1720),Y(y+145)),radius=Y(24),outline=GOLD,width=max(2,Y(7)))
                    elif i<5:
                        rect((x,y,x+12,y+145),GOLD,4)
                    text(x+26,y+37,str(i+1),70,GOLD,True,limit=72)
                    offset=row_identity(row,x+102,y+2)
                    name=str(row['name'])
                    text(x+102+offset,y+42,name,62,WHITE,True,limit=name_end-102-offset-12,min_size=36)
                    for j,(field,_,precision) in enumerate(fields):
                        val=row.get(field)
                        display=value_text(val,precision)
                        if source=='OWNERSHIP' and field in ('transfers_in','net_transfers') and val is not None:
                            display=f'{val:+,d}' if field=='net_transfers' else f'{val:,d}'
                        text(x+name_end+(j+1)*metric_width-16,y+40,display,58 if n>=5 else 65,GREEN if val is not None and val>=0 else self.colors.get('red',MUTED) if val is not None else MUTED,True,'rt',limit=metric_width-20,min_size=32)
                if not rows:
                    line(160,1000,'No eligible verified rows')
                else:
                    footer=f'{len(rows)} verified rows · Top five ranked · Narration focus when matched'
                    if source=='xG':footer='CC = chances created · PENS = penalties scored · N/A = unverified'
                    line(160,1950,footer,3400)
            elif source=='MANAGER_REVIEW':
                line(160,465,f"GW{data['gameweek']} · "+('PROVISIONAL' if data['provisional'] else 'SETTLED'))
                pitch_board(data['squad'],160,580,2350,1320)
                for i,(k,label) in enumerate([('points','GW POINTS'),('overall_rank','OVERALL RANK'),('rank_movement','RANK MOVEMENT'),('bench_points','BENCH POINTS'),('transfer_cost','TRANSFER COST')]):
                    x=2580;y=580+i*256
                    rect((x,y,3680,y+238),self.colors['navy_end'])
                    text(x+40,y+20,value_text(data.get(k),0),110,GREEN,True,limit=1020)
                    text(x+40,y+145,label,58,MUTED,limit=1020)
            elif source=='CHIP_STRATEGY':
                line(160,465,'Canonical model squads · not a personal chip timing recommendation')
                for i,(key,label) in enumerate([('wildcard_view','WILDCARD'),('free_hit_view','FREE HIT')]):
                    x=160+i*1800;view=data.get(key)
                    text(x,555,label,82,GOLD,True)
                    if not view:
                        line(x,800,'Verified squad not supplied',1720)
                        continue
                    text(x+1720,570,view['formation'],62,WHITE,True,'rt')
                    text(x,650,f"£{value_text(view['cost'],1)}m · Bank £{value_text(view['bank'],1)}m",55,MUTED,limit=1720)
                    text(x,718,f"GW{data['gameweek']} captain-adjusted xPts: {value_text(view['captain_adjusted_xpts'],1)}",54,GREEN,True,limit=1720)
                    pitch_board(view['squad'],x,800,1720,1150)
            else:
                line(160,800,'Verified report has no supported visual layout.')
        return im
