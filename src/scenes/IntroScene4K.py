"""Topic 1: one deterministic 30fps 40-second intro; no local forecasts or publication."""
import argparse
import bisect
from collections import Counter
import importlib.util
import json
import math
import os
from day3.wcfh_delivery import VOICE, INTRO_PROFILE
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


# End-exclusive frames: 1200 is the handoff, not a rendered frame.
ROW_STARTS=(210,360,630)
STEP_STARTS=(840,930,1020,1110)
STEPS=("FLAGS, CARDS & MARKET","TRANSFERS & ROLLS","BENCH & CAPTAINCY","FINAL GAMEWEEK PLAN")
def timeline(config):
    if (config['fps'],config['duration_seconds'],config['cue_seconds'],config['reveal_frames'],config['candidate_limit']) != (30,40,[0,7,18,28,40],9,3):
        raise ValueError('Unexpected 30fps intro contract')
    return [s*30 for s in config['cue_seconds']]

def ease(frame,start,duration):
    t=max(0,min(1,(frame-start+1)/duration))
    return 1-(1-t)**3

def spring(frame,start):
    t=max(0,min(1,(frame-start+1)/11))
    if t in (0,1):return t
    return 1-(1-t)**3*math.cos(1.25*math.pi*t)

def frame_state(frame,config):
    bounds=timeline(config)
    if type(frame) is not int or not 0<=frame<bounds[-1]:
        raise ValueError('Frame outside intro')
    return bisect.bisect_right(bounds,frame)-1,ease(frame,0,9)

def candidates(payload):
    rows=[p for p in payload['model_candidates'] if all(isinstance(p.get(k),(int,float)) and not isinstance(p[k],bool) and math.isfinite(p[k]) for k in ('xPts','npxGI_per90'))]
    # Match the exporter's minutes-share tie break for equal xPts.
    rows=sorted(rows,key=lambda p:(-p['xPts'], -(p.get('minutes_share_pct') or 0), p['player_id']))[:3]
    if any(p['xPts'] < 0 or p['npxGI_per90'] < 0 for p in rows):
        raise ValueError('Negative values cannot be shown on the zero-based comparison chart')
    if len(rows)!=3:raise ValueError('Three complete forecast candidates required')
    return rows

def status_marker(p):
    flag=p['availability_flag']; chance=p.get('chance_of_playing_pct')
    if flag in ('i','s','u','n') or chance==0:
        return {'i':'INJURED','s':'SUSPENDED','u':'UNAVAILABLE','n':'INELIGIBLE'}.get(flag,'OUT'),'#C92843','#FFFFFF'
    if flag=='d' or chance in (25,50,75):
        label=(str(chance)+'%') if chance in (25,50,75) else 'DOUBT'
        return label,('#E88129' if chance in (25,50) else '#F8D648'),'#171329'
    if flag=='a':return 'AVAILABLE','#23394A','#E6EDF5'
    raise ValueError('Unknown official availability flag: '+str(flag))

def displayed_gap(rows):
    # Work in displayed hundredths to avoid binary subtraction artefacts.
    hundredths=[int(format(row['xPts'], '.2f').replace('.', '')) for row in rows]
    return fmt((hundredths[0]-hundredths[-1])/100, 2)


def text_cues(payload,config,requested,state):
    timeline(config)
    if state is None:raise ValueError('Verified manager required')
    gw=payload['meta']['gameweek']; rows=candidates(payload)
    locked=state.get('state_scope')=='public_last_locked'
    bank=fmt(state['bank_gbp_m'])
    cutoff=rows[-1]['xPts']
    transfers=state['free_transfers']
    scope='Last locked squad' if locked else 'Current squad'
    intro=(f"Gameweek {gw}. {scope}, {transfers} free transfer{'s' if transfers != 1 else ''} "
           f"and {bank} million in the bank.")
    def candidate(p):
        return f"{p['player']} projects at {fmt(p['xPts'],2)} points."
    # Compare displayed values so spoken differences agree with rounded labels.
    spread=displayed_gap(rows)
    comparison=(f"The gap is {spread} point{'s' if spread != '1.00' else ''}." if spread!='0.00'
                else "All three are level to two decimals.")
    lead=max(rows,key=lambda p:p['npxGI_per90'])
    leader_text=(f"{lead['player']} leads on expected non-penalty goal involvement per ninety."
                 if sum(fmt(p['npxGI_per90'],2)==fmt(lead['npxGI_per90'],2) for p in rows)==1
                 else "The leading attacking rates are level to two decimals.")
    specs=[('telemetry',0,210,intro,['heading','telemetry'],9),
           ('candidate_1',210,360,candidate(rows[0]),['candidate_1'],11),
           ('candidate_2',360,540,candidate(rows[1]),['candidate_2'],11),
           ('cutoff',540,630,comparison,['cutoff'],9),
           ('candidate_3',630,840,candidate(rows[2])+' '+leader_text,['candidate_3'],11),
           ('roadmap_1',840,930,'First: flags, cards and market pressure.',['roadmap_1'],9),
           ('roadmap_2',930,1020,'Next: weigh transfers and rolls.',['roadmap_2'],9),
           ('roadmap_3',1020,1110,'Then: bench and captaincy.',['roadmap_3'],9),
           ('roadmap_4',1110,1200,f'Finally: lock our Gameweek {gw} plan.',['roadmap_4'],9)]
    events=[dict(id=i,start_frame=a,end_frame_exclusive=b,start_seconds=a/30,end_seconds=b/30,start_sample_48k=a*1600,text=t,visual_elements=v,reveal_frames=d) for i,a,b,t,v,d in specs]
    cues=[]
    for a,b in zip(timeline(config),timeline(config)[1:]):
        members=[e for e in events if a<=e['start_frame']<b]
        cues.append(dict(start_frame=a,end_frame_exclusive=b,start_seconds=a/30,end_seconds=b/30,text=' '.join(e['text'] for e in members)))
    return dict(schema_version=2,gameweek=gw,manager_id=requested,personalized=True,source=payload['source_repo'],
        state_scope=state.get('state_scope'),fps=30,duration_seconds=40,frame_count=1200,audio_sample_rate=48000,
        candidates=[p['player_id'] for p in rows],model_edge_cutoff=dict(value=cutoff,metric='xPts',policy='editorial top-three ranked xPts boundary; not upstream model-edge score'),
        cues=cues,speech_events=events,delivery=dict(voice=VOICE, **INTRO_PROFILE),end_marker=dict(seconds=40,frame=1200,sample_48k=1920000),audio_verified=False)

class EdgeComparisonChart4K:
    def __init__(self,scene):
        self.scene=scene
        self.rows=scene.rows
        self.cutoff=scene.cues['model_edge_cutoff']['value']
    def draw(self,image,d,index):
        f=self.scene.frame;c=f.colors
        def t(x,y,s,w,size=58,color='white',role='label',anchor='lt'):
            f.text(d,x,y,s,w,size,role,color,anchor)
        t(155,790,'TOP THREE  /  PROJECTED POINTS',1700,68,'gold','name')
        t(1885,802,'xPts',650,58,'cyan','name')
        t(2830,802,'npxGI / 90',800,58,'gold','name')
        xs=1885; bw=750; ns=2830; nw=610
        maxxp=max(p['xPts'] for p in self.rows)*1.13 or 1
        maxng=max(p['npxGI_per90'] for p in self.rows)*1.13 or 1
        for i,(p,start) in enumerate(zip(self.rows,ROW_STARTS)):
            y=870+i*220
            d.rounded_rectangle((155,y,3685,y+205),radius=20,fill=c['navy_end'],outline=c['grey'],width=2)
            if index<start:continue
            # Portrait settles independently. Quantitative bars must never reverse.
            prog=ease(index,start,11)
            metric_progress=ease(index,start+2,9)
            offset=round(30*(1-spring(index,start)))
            if index < (360,540,840)[i]:
                d.rounded_rectangle((155,y,3685,y+205),radius=20,outline=c['cyan'],width=5)
                d.rectangle((159,y+22,167,y+22+round(161*prog)),fill=c['cyan'])
            # Only payload assets, no guessed paths. Preserve alpha and native aspect.
            for key,xx,sz in [('cutout',185,182),('crest',390,105)]:
                im=self.scene.images[self.scene._asset(p,key)].copy();im.thumbnail((sz,sz))
                image.paste(im,(xx+offset,y+(205-im.height)//2),im)
            t(535+offset,y+16,p['player'],760,89,'white','name')
            t(535+offset,y+115,p['team'],760,56,'grey_text')
            label,fill,fg=status_marker(p)
            font=f.font('name',48); box=(1320+offset,y+66,1800+offset,y+143)
            d.rounded_rectangle(box,radius=12,fill=fill)
            d.text(((box[0]+box[2])//2,(box[1]+box[3])//2),label,font=font,fill=fg,anchor='mm')
            for bx,width,value,scale,col in [(xs,bw,p['xPts'],maxxp,'cyan'),(ns,nw,p['npxGI_per90'],maxng,'gold')]:
                d.rounded_rectangle((bx,y+99,bx+width,y+154),radius=9,fill=c['navy'])
                end=bx+round(width*max(0,value)/scale*(prog if bx==xs else metric_progress))
                if end>bx:d.rounded_rectangle((bx,y+99,end,y+154),radius=8,fill=c[col])
            t(2645,y+18,fmt(p['xPts'],2),175,69,'cyan','name','rt')
            t(3650,y+18,fmt(p['npxGI_per90'],2),220,69,'gold','name','rt')
        if index>=540:
            x=xs+round(bw*self.cutoff/maxxp); length=round(645*ease(index,540,9))
            # Segment the marker at label height so it cannot cross a value.
            for y in (870,1090,1310):
                end=min(y+176,870+length)
                if end>y+90:
                    d.line((x,y+90,x,end),fill=c['gold'],width=8)
            t(155,1550,'THIRD PLACE  '+fmt(self.cutoff,2)+' xPts',1350,54,'gold','name')
            t(1885,1550,'FIRST TO THIRD  /  '+displayed_gap(self.rows)+' xPts',1750,54,'cyan','name')

class IntroScene4K:
    def __init__(self,payload,config,root,design_root,requested,preview=False):
        from PIL import Image
        self.payload,self.config=payload,config
        self.state=verified_manager(payload,requested)
        if self.state is None:raise ValueError('Personalized manager state required')
        self.rows=candidates(payload)
        self.cues=text_cues(payload,config,requested,self.state)
        self.root=Path(root).resolve()
        spec=importlib.util.spec_from_file_location('topic3_broadcast',self.root/config['component_dir']/'components.py')
        mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
        bc=load(self.root/config['broadcast_config'])
        bc.update(template_aliases=config['template_aliases'],tint_alpha=config['tint_alpha'],fps=config['fps'])
        from native_template import build_native
        build_native(self.root,design_root,config,bc)
        self.frame=mod.BroadcastFrame4K(payload,bc,self.root,design_root,allow_upscale=False)
        if (self.frame.x1-self.frame.x0,self.frame.y1-self.frame.y0)!=(3600,1580):raise ValueError('Wrong active area')
        self.images={}
        manifest={m['file']:m for m in payload['media_manifest']}
        import hashlib
        start_year=int(payload['meta']['season'].split('-')[0])
        expected_season=f'{start_year}-{start_year+1}'
        for p,keys in [(p,('crest','cutout')) for p in payload['players']]+[(p,('crest',)) for p in payload['teams']]:
            for key in keys:
                path=self._asset(p,key)
                if path in self.images:continue
                item=manifest.get(p[key])
                if item is None or item.get('season')!=expected_season or item.get('kind')!=('player' if key=='cutout' else 'club'):raise ValueError('Asset missing current-season provenance')
                if hashlib.sha256(path.read_bytes()).hexdigest()!=item.get('sha256'):raise ValueError('Asset hash mismatch')
                with Image.open(path) as im:
                    im.verify()
                with Image.open(path) as im:self.images[path]=im.convert('RGBA')
        coverage=payload['asset_coverage']
        if coverage['players']!=coverage['player_images'] or coverage['teams']!=20 or coverage['team_crests']!=20 or coverage['missing']!=0:raise ValueError('Incomplete active media')
        self.chart=EdgeComparisonChart4K(self)
    def _asset(self,p,key):
        value=p.get(key)
        if not isinstance(value,str) or not value:raise ValueError('Missing '+key)
        rel=Path(value); resolved=(self.root/rel).resolve()
        if rel.is_absolute() or '..' in rel.parts or not resolved.is_relative_to(self.root) or resolved.suffix.lower()!='.png' or not resolved.is_file():raise ValueError('Invalid asset '+value)
        return resolved
    def render(self,index):
        from PIL import Image,ImageDraw
        frame_state(index,self.config)
        f=self.frame;c=f.colors;s=self.state;meta=self.payload['meta']
        locked=s.get('state_scope')=='public_last_locked'
        heading='FINAL THOUGHTS & GAMEWEEK PLAN'
        scope=f"PUBLIC GW{s['source_gameweek']} SNAPSHOT  |  Pending changes unverified" if locked else 'AUTHENTICATED CURRENT MANAGER STATE'
        image,d=f.base(heading,scope)
        fields=[('GAMEWEEK',str(meta['gameweek'])),('DEADLINE (UTC)',meta['deadline'][5:16].replace('T','  ')),('MANAGER ID',str(s['manager_id'])),('FREE TRANSFERS',str(s['free_transfers'])),('IN THE BANK','£'+fmt(s['bank_gbp_m'])+'m'),('CHIPS',', '.join(s['available_chips']) or 'NONE LEFT'),('DATA SYNC','VERIFIED SNAPSHOT')]
        widths=[340,555,440,445,430,570,625];x=155
        for (label,value),w in zip(fields,widths):
            d.rounded_rectangle((x,565,x+w-15,745),radius=18,fill=c['navy_end'],outline=c['grey'],width=2)
            f.text(d,x+18,585,label,w-50,50,'name','grey_text')
            if label == 'GAMEWEEK':
                d.rounded_rectangle((x+1,585,x+8,725),radius=3,fill=c['gold'])
            f.text(d,x+18,647,value,w-50,68,'name','gold' if label == 'GAMEWEEK' else 'white')
            x+=w
        if index<9:
            image=Image.blend(f.background,image,ease(index,0,9));d=ImageDraw.Draw(image)
        self.chart.draw(image,d,index)
        for i,(label,start) in enumerate(zip(STEPS,STEP_STARTS)):
            x=155+i*884
            progress=ease(index,start,9)
            current = index >= start and (i+1 == len(STEP_STARTS) or index < STEP_STARTS[i+1])
            color = c['gold'] if current else c['grey']
            # Settle the live title over the existing nine-frame reveal.
            lift = round(12 * (1-progress)) if current else 0
            d.rounded_rectangle((x,1650,x+860,1840),radius=20,fill=c['navy_end'],outline=color,width=5 if current else 2)
            f.text(d,x+24,1670,f'{i+1:02d}',160,64,'name','gold' if progress>0 else 'grey_text')
            f.text(d,x+24,1740+lift,label,810,64,'name','white' if progress>0 else 'grey_text')
            if progress>0:
                d.rounded_rectangle((x+20,1821,x+20+int(820*progress),1830),
                                    radius=4,fill=c['gold'] if current else c['cyan'])
        return image

def write_outputs(scene,output):
    from PIL import Image
    output=Path(output);output.mkdir(parents=True,exist_ok=True)
    cues=scene.cues
    (output/'intro_timestamps.json').write_text(json.dumps(cues,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
    script=[f"# Topic 1 — GW{cues['gameweek']} | Manager {cues['manager_id']}",'30fps · 40 seconds · planned narration, audio not recorded','']
    for e in cues['speech_events']:
        script.append(f"## {e['start_seconds']:05.2f}s–{e['end_seconds']:05.2f}s | f{e['start_frame']}–{e['end_frame_exclusive']} (exclusive)\n{e['text']}\n")
    (output/'intro_script.md').write_text('\n'.join(script),encoding='utf-8')
    target=output/'verification_3840x2160.png'
    scene.render(1199).save(target,format='PNG')
    with Image.open(target) as im:
        if im.size!=(3840,2160):raise ValueError('Wrong preview dimensions')
        im.verify()
    (output/'preview_receipt.json').write_text(json.dumps(dict(width=3840,height=2160,fps=30,frame=1199,frame_count=1200,template_native=scene.frame.native_template,manager_id=cues['manager_id'],asset_coverage=scene.payload['asset_coverage'],audio_verified=False,state_scope=cues['state_scope'],model_edge_cutoff=cues['model_edge_cutoff']),indent=2)+'\n')

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('payload','config','root','design-root','output'):p.add_argument('--'+name,type=Path,required=True)
    p.add_argument('--manager-id');p.add_argument('--preview',action='store_true')
    a=p.parse_args();cfg=load(a.config)
    write_outputs(IntroScene4K(load(a.payload),cfg,a.root,a.design_root,manager_id(cfg,a.manager_id),a.preview),a.output)
if __name__=='__main__':main()
