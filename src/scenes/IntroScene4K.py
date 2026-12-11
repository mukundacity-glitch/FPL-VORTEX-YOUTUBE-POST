"""Topic 3: one deterministic 40-second intro; no local forecasts or publication."""
import argparse
import bisect
from collections import Counter
import importlib.util
import json
import math
import os
from pathlib import Path


def load(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def manager_id(config, override=None):
    value = override if override is not None else (os.getenv('FPL_MANAGER_ID') or config['manager_id'])
    if isinstance(value, bool) or not str(value).isdigit() or int(value) <= 0:
        raise ValueError('Invalid manager ID')
    return int(value)


def verified_manager(payload, requested):
    state = payload.get('manager_state')
    if not isinstance(state, dict) or state.get('verified') is not True:
        return None
    meta = payload['meta']
    if state.get('manager_id') != requested:
        raise ValueError('Manager identity mismatch')
    if state.get('season') != meta['season'] or state.get('gameweek') != meta['gameweek']:
        raise ValueError('Manager state season/gameweek mismatch')
    ids = state.get('squad_player_ids')
    if not isinstance(ids, list) or len(ids) != 15 or len(set(ids)) != 15:
        raise ValueError('Verified manager state lacks a valid 15-player squad')
    return state


def fmt(value, digits=1, suffix='', signed=False):
    if value is None:
        return 'N/A'
    if isinstance(value, bool) or not isinstance(value, (int,float)) or not math.isfinite(value):
        raise ValueError('Invalid numeric metric')
    return format(value, ('+' if signed else '')+f',.{digits}f')+suffix


def timeline(config):
    seconds, fps = config['cue_seconds'], config['fps']
    if fps != 60 or config['duration_seconds'] != 40 or seconds != [0,4,9,15,21,28,34,40]:
        raise ValueError('Unexpected intro timeline')
    if not 1 <= config['reveal_frames'] <= 60 or config['candidate_limit'] != 4:
        raise ValueError('Invalid reveal or chart limit')
    return [s*fps for s in seconds]


def ease(frame, start, duration):
    t = max(0, min(1, (frame-start+1)/duration))
    return 1-(1-t)**3


def frame_state(frame, config):
    boundaries = timeline(config)
    if isinstance(frame, bool) or not isinstance(frame,int) or not 0 <= frame < boundaries[-1]:
        raise ValueError('Frame outside intro')
    cue = bisect.bisect_right(boundaries,frame)-1
    return cue, ease(frame,boundaries[cue],config['reveal_frames'])


def text_cues(payload, config, requested, state):
    gw = payload['meta']['gameweek']
    limit = config['differential_ownership_pct']
    captain = payload['captaincy']['ranking'][0]
    lines = [
        f'Gameweek {gw}. Final thoughts. Here is the Vortex plan.',
        f"{captain['player']} leads at {fmt(captain['xPts'])} expected points. Compare the leading options.",
        f'Under {limit:g} percent ownership is our differential threshold. Look for upside, not popularity.',
        'Expected minutes, availability and fixture difficulty reveal who can actually deliver.',
        'Watch price pressure, net transfers and yellow cards. Pressure is not a probability.',
        (('Our last publicly locked squad and deadline allowance guide the plan.' if state.get('state_scope')=='public_last_locked' else 'Our verified squad, bank and transfer situation guide the plan.') if state else
         'Personal squad data is unverified; this is a generic planning preview.'),
        'Transfers: compare options. Captaincy: target upside. Bench: rank options. Finish: choose our eleven.'
    ]
    visuals = ['overview','expected_points','ownership_threshold','minutes_fixtures','market_cards','manager_plan','roadmap']
    groups = [['gameweek','position_bars','coverage_badges'], ['candidate_bars','expected_points','npxgi_ownership_badges'],
        ['differential_bars','ownership_threshold','differential_badges'], ['minutes_bars','availability_fixture_labels','minutes_badges'],
        ['signed_pressure_bars','card_transfer_labels','price_badges'], ['manager_fields','verification_chart','manager_badges'],
        ['transfers','captaincy','bench','final_xi']]
    starts = timeline(config)
    cues, speech = [], []
    def add_event(id, start, end, text, elements):
        speech.append(dict(id=id,start_frame=start,end_frame_exclusive=end,start_seconds=start/60,
            start_sample_48k=start*800,text=text,visual_elements=elements,reveal_frames=config['reveal_frames']))
    for i,line in enumerate(lines):
        cues.append(dict(id=visuals[i],start_seconds=config['cue_seconds'][i],end_seconds=config['cue_seconds'][i+1],
            start_frame=starts[i],end_frame_exclusive=starts[i+1],text=line,visual_elements=groups[i],reveal_frames=config['reveal_frames']))
        if i < 6:
            add_event(visuals[i],starts[i],starts[i+1],line,groups[i])
        else:
            phrases=['Transfers: compare options.','Captaincy: target upside.','Bench: rank options.','Finish: choose our eleven.']
            step=(starts[i+1]-starts[i])//len(phrases)
            for j,phrase in enumerate(phrases):
                add_event(groups[i][j],starts[i]+step*j,starts[i]+step*(j+1),phrase,[groups[i][j]])
    return dict(schema_version=1,gameweek=gw,manager_id=requested,personalized=state is not None,source=payload.get('source_repo'),
        fps=60,duration_seconds=40,frame_count=2400,audio_sample_rate=48000,cues=cues,speech_events=speech,
        end_marker=dict(seconds=40,frame=2400,sample_48k=1920000),audio_verified=False)


class IntroScene4K:
    def __init__(self,payload,config,root,design_root,requested,preview=False):
        self.payload,self.config=payload,config
        self.state=verified_manager(payload,requested)
        if self.state is None and not preview:
            raise ValueError('Verified MY-FPL-DATA manager state required; generic preview only')
        self.cues=text_cues(payload,config,requested,self.state)
        self.rows=payload['model_candidates'][:config['candidate_limit']]
        if not self.rows or any(p.get('xPts') is None for p in self.rows):
            raise ValueError('No complete candidate rows')
        self.squad_rows=[]
        if self.state:
            ids=set(self.state['squad_player_ids'])
            self.squad_rows=[p for p in payload['players'] if p['player_id'] in ids]
            if {p['player_id'] for p in self.squad_rows}!=ids:
                raise ValueError('Missing forecast rows for verified squad')
        root=Path(root).resolve()
        spec=importlib.util.spec_from_file_location('topic3_broadcast',root/config['component_dir']/'components.py')
        mod=importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
        bc=load(root/config['broadcast_config'])
        bc.update(template_aliases=config['template_aliases'],tint_alpha=config['tint_alpha'])
        from native_template import build_native
        build_native(root,design_root,config,bc)
        self.frame=mod.BroadcastFrame4K(payload,bc,root,design_root,allow_upscale=False)
        self.root=root

    def _asset(self,p,key):
        # Only payload-supplied, repository-relative PNG assets; never guess asset paths.
        value=p.get(key)
        if not isinstance(value,str) or not value:
            raise ValueError(f'Missing required {key} for player {p.get("player_id")}')
        relative=Path(value)
        if relative.is_absolute() or '..' in relative.parts:
            raise ValueError('Unsafe asset reference')
        resolved=(self.root/relative).resolve()
        if not resolved.is_relative_to(self.root) or resolved.suffix.lower()!='.png' or not resolved.is_file():
            raise FileNotFoundError(f'Missing required {key}: {value}')
        return resolved

    def render(self,index):
        from PIL import Image
        cue,reveal=frame_state(index,self.config)
        f=self.frame; c=f.colors; x=f.x0+35; right=f.x1-35; split=x+1740
        titles=['FINAL THOUGHTS','MODEL LEADERS','DIFFERENTIAL EDGE','MINUTES & FIXTURES','MARKET & CARD WATCH','GAMEWEEK PLAN','TODAY’S ROADMAP']
        mode='PRIVATE PREVIEW — GENERIC MODEL' if self.state is None else ('PUBLIC DEADLINE SNAPSHOT' if self.state.get('state_scope')=='public_last_locked' else 'VERIFIED MANAGER PLAN')
        image,d=f.base(titles[cue],mode)
        def txt(px,py,s,w,size=60,color='white',role='label',anchor='lt'):
            f.text(d,px,py,s,w,size,role,color,anchor)
        def bar(y,val,scale,color='cyan',signed=False):
            bx=x+800; length=650
            d.rectangle((bx,y,bx+length,y+44),fill=c['navy_end'])
            if val is None:return
            if signed:
                mid=bx+length//2; end=mid+round(length/2*val/scale*reveal)
                d.line((mid,y-6,mid,y+50),fill=c['grey_text'],width=3)
                if val: d.rectangle((min(mid,end),y,max(mid,end),y+44),fill=c['green' if val>0 else 'red'])
            elif val>0:
                d.rectangle((bx,y,bx+round(length*val/scale*reveal),y+44),fill=c[color])
        def badge(y,label,value,color='cyan'):
            yy=y+round((1-reveal)*22)
            d.rounded_rectangle((split+30,yy,right,yy+200),radius=24,fill=c['navy_end'],outline=c[color],width=3)
            txt(split+55,yy+23,label,right-split-80,50,'grey_text')
            txt(split+55,yy+88,value,right-split-80,80,color,'name')
        def asset(p,y):
            for key,offset,size in [('crest',0,70),('cutout',75,92)]:
                path=self._asset(p,key)
                if path:
                    with Image.open(path) as im:
                        im=im.convert('RGBA'); im.thumbnail((size,size)); image.paste(im,(x+offset,y),im)
        def rowline(y):
            d.line((x,y,split-25,y),fill=c['grey'],width=2)
        threshold=self.config['differential_ownership_pct']
        candidates=self.payload['model_candidates']
        leader=self.rows[0]
        if cue==0:
            counts=Counter(p['position'] for p in candidates); scale=max(counts.values())
            txt(x,594,'MODEL COVERAGE BY POSITION',1620,52,'grey_text')
            for i,(position,count) in enumerate(sorted(counts.items())):
                if i>=4:raise ValueError('Unexpected FPL position count')
                y=680+i*190; txt(x+45,y,position,640,86,'white','name');bar(y+20,count,scale)
                txt(x+1680,y,str(count),230,72,'cyan','name','rt'); rowline(y+154)
            badge(650,'MODEL CANDIDATES',str(len(candidates)),'gold')
            badge(875,'AVAILABLE STATUS',str(sum(p.get('availability_flag')=='a' for p in candidates)))
            badge(1100,'LOW OWNERSHIP',str(sum(p.get('ownership_pct') is not None and p['ownership_pct']<threshold for p in candidates)))
        elif cue in (1,2,3,4):
            rows=self.squad_rows[:self.config['candidate_limit']] if self.squad_rows and cue in (3,4) else self.rows
            if cue in (3,4):
                leader=rows[0]
            if cue==2:
                low=[p for p in self.payload['captaincy']['differentials'] if p.get('ownership_pct') is not None and p['ownership_pct']<threshold]
                rows=[leader]+[p for p in low if p['player_id']!=leader['player_id']][:3]
            metric={1:'xPts',2:'ownership_pct',3:'minutes_share_pct',4:'price_pressure_pct'}[cue]
            values=[(p.get('price_change_momentum') or {}).get(metric) if cue==4 else p.get(metric) for p in rows]
            scale=max([100 if cue in (2,3,4) else 1]+[abs(v) for v in values if v is not None]);
            if cue==2:scale=max(scale,threshold)
            txt(x,594,{1:'EXPECTED POINTS',2:'OWNERSHIP % — LEADER VS DIFFERENTIALS',3:'EXPECTED MINUTES %',4:'PRICE PRESSURE %'}[cue],1650,50,'grey_text')
            for i,(p,v) in enumerate(zip(rows,values)):
                y=680+i*190; asset(p,y)
                txt(x+165,y,p['player'],630,72,'white','name')
                bar(y+8,v,scale,'cyan',cue==4)
                if cue==2:
                    line=x+800+round(650*threshold/scale); d.line((line,y-10,line,y-10+round(74*reveal)),fill=c['gold'],width=5)
                txt(x+1680,y,fmt(v,1,'%' if cue>=2 else '',signed=cue==4),230,66,'cyan','name','rt')
                fs=p.get('fixtures') or []
                fixture=' / '.join(q['opponent']+' '+q['venue'][0].upper() for q in fs) or 'No fixture'
                m=p.get('price_change_momentum') or {}
                if cue==4: sub=f"YC {p.get('yellow_card_display') or fmt(p.get('yellow_cards'),0)} | NET {fmt(m.get('net_transfers_event'),0,signed=True)}"
                elif cue==3: sub=f"{fixture} | FDR {fmt(fs[0].get('fixture_rating')) if fs else 'N/A'} | STATUS {p.get('availability_flag','N/A').upper()}"
                else: sub=f"xPts {fmt(p.get('xPts'))} | npxGI/90 {fmt(p.get('npxGI_per90'),2)} | OWN {fmt(p.get('ownership_pct'),1,'%')}"
                txt(x+165,y+83,sub,1510,51,'grey_text');rowline(y+154)
            if cue==2:
                badge(650,'DIFFERENTIAL CUT-OFF',fmt(threshold,0,'%'),'gold'); badge(875,'LEADER OWNERSHIP',fmt(leader.get('ownership_pct'),1,'%')); badge(1100,'LOW-OWNED DISPLAYED',str(len(rows)-1))
            elif cue==4:
                price=(leader.get('price_change_momentum') or {}).get('price_gbp_m')
                badge(650,'LEADER PRICE','£'+fmt(price)+'m' if price is not None else 'N/A'); badge(875,'MARKET SIGNAL','OBSERVED','gold'); badge(1100,'PRICE PROBABILITY','NOT ESTIMATED','yellow')
            elif cue==3:
                mins=[p['minutes_share_pct'] for p in rows if p.get('minutes_share_pct') is not None]
                badge(650,'HIGHEST SHOWN MINUTES',fmt(max(mins) if mins else None,0,'%')); badge(875,'AVAILABLE STATUS',f"{sum(p.get('availability_flag')=='a' for p in rows)}/{len(rows)}"); badge(1100,'FIXTURE SOURCE','VORTEX FDR','gold')
            else:
                badge(650,'TOP EXPECTED POINTS',fmt(leader.get('xPts'))); badge(875,'LEADER npxGI / 90',fmt(leader.get('npxGI_per90'),2)); badge(1100,'LEADER OWNERSHIP',fmt(leader.get('ownership_pct'),1,'%'),'gold')
        elif cue==5:
            if not self.state:
                raise ValueError('Verified manager required for review')
            state=self.state
            squad=sorted(self.payload['final_squad']['starting_xi']+self.payload['final_squad']['bench'],
                         key=lambda p:p['squad_position'])
            chips=', '.join(state['available_chips']) or 'None available'
            scope_label = f"GW{state['source_gameweek']} locked | pending unverified" if state.get('state_scope')=='public_last_locked' else 'Current'
            summary=f"{scope_label} | FT {state['free_transfers']} | ITB £{state['bank_gbp_m']:.1f}m | Chips: {chips}"
            txt(x,575,summary,right-x,66,'cyan','name')
            columns=5
            gap=20
            w=(right-x-(columns-1)*gap)//columns
            for i,p in enumerate(squad):
                xx=x+(i%columns)*(w+gap)
                yy=660+(i//columns)*390
                d.rounded_rectangle((xx,yy,xx+w,yy+360),radius=24,fill=c['navy_end'],outline=c['grey'],width=3)
                for key,offset,size in [('crest',22,110),('cutout',w-225,200)]:
                    with Image.open(self._asset(p,key)) as im:
                        im=im.convert('RGBA'); im.thumbnail((size,size)); image.paste(im,(xx+offset,yy+20),im)
                txt(xx+22,yy+230,p['player'],w-44,68,'white','name')
                role='C' if p['C'] else 'VC' if p['VC'] else ('BENCH' if p['squad_position']>11 else 'XI')
                txt(xx+22,yy+304,f"{role}  |  {fmt(p.get('xPts'))} xPts",w-44,50,'gold','name')
            return image
        else:
            for i,(label,desc) in enumerate([('TRANSFERS','Compare options and net points'),('CAPTAINCY','Expected points and upside'),('BENCH','Minutes, fixtures and priority'),('FINAL XI','Review verified selection')]):
                step=ease(index,self.cues['speech_events'][-4+i]['start_frame'],self.config['reveal_frames'])
                y=675+i*190
                if step==0:continue
                yy=y+round(18*(1-step));d.rounded_rectangle((x,yy,split-30,yy+150),radius=22,fill=c['navy_end']); txt(x+25,yy+25,f'{i+1:02d}',140,76,'gold','name'); txt(x+170,yy+18,label,1450,66,'cyan','name'); txt(x+170,yy+92,desc,1450,50,'grey_text')
            badge(650,'GAMEWEEK',str(self.payload['meta']['gameweek'])); badge(875,'MODEL LEADER',fmt(leader.get('xPts'))+' xPts'); badge(1100,'NEXT','TRANSFER REVIEW','gold')
        d.rectangle((x,1515,right,1528),fill=c['navy_end']); d.rectangle((x,1515,x+round((right-x)*reveal),1528),fill=c['gold'])
        txt(x,1555,f'{self.cues["cues"][cue]["start_seconds"]:02d}s  •  {cue+1}/7  |  {mode}',right-x,49,'grey_text')
        return image


def write_outputs(scene,output):
    output=Path(output); output.mkdir(parents=True,exist_ok=True)
    cues=scene.cues
    (output/'intro_timestamps.json').write_text(json.dumps(cues,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
    script=['# Intro narration — planned 40-second cue sheet','',f"Manager: {cues['manager_id']} | Personalized: {cues['personalized']} | Audio verified: false",'']
    for cue in cues['cues']:
        script.append(f"- 00:{cue['start_seconds']:02d}–00:{cue['end_seconds']:02d} | {cue['text']}")
        # Stable preview; roadmap shown at final reveal. No later scene rendered.
        index=(cue['end_frame_exclusive']-1 if cue['id']=='roadmap' else cue['start_frame']+scene.config['reveal_frames']-1)
        scene.render(index).save(output/f"{cue['start_seconds']:02d}_{cue['id']}.png")
    script.append('\n00:40 — end of intro; no later scene rendered.')
    (output/'intro_script.md').write_text('\n'.join(script)+'\n',encoding='utf-8')
    (output/'preview_receipt.json').write_text(json.dumps(dict(width=3840,height=2160,fps_target=60,template=str(scene.frame.template.relative_to(scene.root)),native_template=scene.frame.native_template,personalized=cues['personalized'],audio_verified=False,frames_rendered=7),indent=2)+'\n')


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('payload','config','root','design-root','output'):
        p.add_argument('--'+name,type=Path,required=True)
    p.add_argument('--manager-id'); p.add_argument('--preview',action='store_true')
    a=p.parse_args(); cfg=load(a.config)
    scene=IntroScene4K(load(a.payload),cfg,a.root,a.design_root,manager_id(cfg,a.manager_id),a.preview)
    if scene.state is None:
        raise ValueError('Personalized verification required')
    a.output.mkdir(parents=True,exist_ok=True)
    target=a.output/'verification_3840x2160.png'
    scene.render(1697).save(target,format='PNG')
    from PIL import Image
    with Image.open(target) as check:
        if check.size!=(3840,2160): raise ValueError('Verification PNG dimensions mismatch')
    (a.output/'preview_receipt.json').write_text(json.dumps(dict(width=3840,height=2160,template_native=scene.frame.native_template,manager_id=scene.state['manager_id'],asset_coverage=scene.payload['asset_coverage'],FT=scene.state['free_transfers'],ITB=scene.state['bank_gbp_m'],chips=scene.state['available_chips'],state_scope=scene.state.get('state_scope'),source_gameweek=scene.state.get('source_gameweek'),pending_changes_verified=scene.state.get('pending_changes_verified')),indent=2)+'\n')

if __name__=='__main__':main()
