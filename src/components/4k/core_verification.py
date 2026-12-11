"""Strict native 4K component verification; no scenes, external fetches or publication."""
import hashlib
import io
import json
import math
import re
import subprocess
from pathlib import Path, PurePosixPath
from PIL import Image, ImageDraw, ImageFont

SIZE = (3840, 2160)
FPS = 60
SOURCE = 'https://github.com/mukundacity-glitch/MY-FPL-DATA'
MODES = {
    'risk': ('RISK & AVAILABILITY', [('Status','availability_flag'),('Yellow cards','yellow_card_display'),('Start %','start_probability_pct'),('xMins','xMins'),('Suspension','suspension_risk'),('Rotation','rotation_risk')]),
    'transfer': ('TRANSFER COMPARISON', [('xPts','xPts'),('xMins','xMins'),('xGI','xGI'),('Price £m','price_gbp_m'),('Net gain','projected_points_gained'),('Fixtures / FDR','fixture_context')]),
    'captaincy': ('CAPTAINCY', [('xPts','xPts'),('Ceiling','ceiling'),('Expected ownership %','expected_ownership_pct'),('Risk','rotation_risk')]),
    'defence': ('DEFENSIVE ANALYSIS', [('xPts','xPts'),('CS / fixture','clean_sheet_context'),('DEFCON pts','defcon_points'),('xGI','xGI'),('Upcoming fixtures','fixture_context')]),
    'bench': ('BENCH DECISIONS', [('Bench order','bench_order'),('Start %','start_probability_pct'),('xPts','xPts')]),
}

def require(ok, reason):
    if not ok:
        raise ValueError(reason)

def safe_path(value):
    require(isinstance(value,str) and value and '\\' not in value, 'Invalid asset path')
    p = PurePosixPath(value)
    require(not p.is_absolute() and '..' not in p.parts and ':' not in value, 'Unsafe asset path')
    return str(p)

class MasterAssets:
    """Only read blobs from the same immutable master commit used by the payload."""
    def __init__(self, source_root, payload):
        self.root = Path(source_root)
        provenance = payload['source_repo']
        require(provenance['url'] == SOURCE, 'Wrong payload source')
        self.commit = provenance['contract_commit']
        require(re.fullmatch(r'[0-9a-f]{40}',self.commit) is not None, 'Invalid master commit')
        remote = subprocess.check_output(['git','-C',str(self.root),'remote','get-url','origin'],text=True).strip()
        require(remote.removesuffix('.git') == SOURCE, 'Wrong asset checkout origin')
        contract = json.loads(self.read('consumer/consumer.json'))
        require(contract['repository'] == SOURCE.split('github.com/')[1], 'Wrong master contract')
        product = contract.get('assets')
        require(isinstance(product,dict) and product.get('manifest'), 'MASTER_ASSET_CONTRACT_MISSING: no declared asset manifest')
        self.manifest = json.loads(self.read(product['manifest']))
        require(self.manifest.get('season') == payload['meta']['season'], 'Asset season mismatch')
        require(self.manifest.get('schema_version') == 1, 'Unsupported asset manifest version')
        self.cache = {}

    def read(self,path):
        path = safe_path(path)
        return subprocess.check_output(['git','-C',str(self.root),'show',self.commit+':'+path],stderr=subprocess.PIPE,timeout=60)

    def image(self, group, identity, minimum, transparent=False):
        key = group,str(identity)
        if key in self.cache:
            return self.cache[key].copy()
        entry = self.manifest.get(group,{}).get(str(identity))
        require(isinstance(entry,dict),f'MISSING_ASSET {group}:{identity}')
        raw = self.read(entry['path'])
        require(hashlib.sha256(raw).hexdigest() == entry.get('sha256'),f'ASSET_HASH_MISMATCH {group}:{identity}')
        with Image.open(io.BytesIO(raw)) as im:
            im.load()
            require(im.width >= minimum[0] and im.height >= minimum[1],f'LOW_RES_ASSET {group}:{identity} {im.size}')
            result = im.convert('RGBA')
            require(not transparent or (result.getchannel('A').getextrema()[0] == 0 and result.getchannel('A').getextrema()[1] > 0),f'NOT_TRANSPARENT {group}:{identity}')
            require(result.getbbox() is not None,f'EMPTY_ASSET {group}:{identity}')
        self.cache[key] = result
        return result.copy()

    def player(self,row):
        return self.image('players',row['player_code'],(1,500),True)
    def crest(self,row):
        return self.image('clubs',row['team_code'],(256,256),True)

def paste_fit(canvas, im, box):
    x,y,w,h = box
    im = im.copy()
    im.thumbnail((w,h),Image.Resampling.LANCZOS)
    canvas.paste(im,(x+(w-im.width)//2,y+(h-im.height)//2),im)

class NativeBroadcast4K:
    def __init__(self, design_root, assets):
        root = Path(design_root)
        self.tokens = json.loads((root/'tokens.json').read_text())
        self.colors = self.tokens['colors']
        self.assets = assets
        self.root = root
        self.font_cache = {}
        self.font_files = json.loads(Path(__file__).with_name('template.json').read_text())['font_files']
        require(self.tokens['slide']['width']==SIZE[0] and self.tokens['slide']['height']==SIZE[1], 'Wrong master design dimensions')
        self.template = self.build()

    def font(self, size, role='label'):
        key = size,role
        if key not in self.font_cache:
            rel = self.font_files[role]
            self.font_cache[key] = ImageFont.truetype(str(self.root/'fonts'/rel),size)
        return self.font_cache[key]

    def text(self, d, x, y, value, width, size=68, role='label', color='white'):
        value = str(value)
        for px in range(size,47,-2):
            f = self.font(px,role)
            if d.textlength(value,font=f) <= width:
                b = d.textbbox((x,y),value,font=f,anchor='lt')
                require(b[0]>=160 and b[2]<=3680 and b[1]>=100 and b[3]<=2060, 'Text outside safe area: '+value)
                d.text((x,y),value,font=f,fill=self.colors[color],anchor='lt')
                return
        raise ValueError('Label does not fit at 48px: '+value)

    def build(self):
        # Draw every background pixel and every text glyph at target size.
        c = Image.new('RGB',SIZE,self.colors['navy'])
        d = ImageDraw.Draw(c)
        d.rectangle((0,0,3839,300),fill=self.colors['navy_end'])
        d.rectangle((0,1900,3839,2159),fill=self.colors['navy_end'])
        d.rectangle((160,300,3680,306),fill=self.colors['cyan'])
        d.rectangle((160,1890,3680,1896),fill=self.colors['gold'])
        paste_fit(c,self.assets.image('branding','fplvortex',(300,120)),(160,100,600,180))
        paste_fit(c,self.assets.image('branding','premier_league',(256,256),True),(3370,100,310,180))
        handles = self.tokens['handles']
        self.text(d,160,1970,'YouTube  '+handles['youtube'],1550,60)
        self.text(d,1950,1970,'X  '+handles['x'],1730,60)
        return c

    def base(self, title, subtitle):
        image=self.template.copy()
        d=ImageDraw.Draw(image)
        self.text(d,160,340,title,3520,168,'title','gold')
        self.text(d,160,525,subtitle,3520,64,'label','grey_text')
        return image,d

def metric(row,key):
    v=row.get(key)
    require(v is not None and v != '',f'MISSING_METRIC player={row.get("player_id")} field={key}')
    if isinstance(v,(float,int)) and not isinstance(v,bool):
        require(math.isfinite(v),f'INVALID_METRIC {key}')
        return f'{v:.2f}'.rstrip('0').rstrip('.')
    require(isinstance(v,str),f'Unsupported metric {key}')
    return v

def render(frame, payload, mode, rows, verdict):
    title, columns = MODES[mode]
    require(1<=len(rows)<=5,'One to five complete rows required')
    require(isinstance(verdict,str) and verdict.strip(),'Missing upstream analytical verdict')
    image,d=frame.base('GW'+str(payload['meta']['gameweek'])+' | '+title,'Verified master edition | All figures use the stated metric units')
    x0=160
    start=620
    row_height=205
    data_start=1110
    cell=(3680-data_start)//len(columns)
    frame.text(d,x0,start,'PLAYER / CLUB',900,56,'label','grey_text')
    for i,(label,key) in enumerate(columns):
        frame.text(d,data_start+i*cell,start,label,cell-18,56,'label','grey_text')
    xp_key=next((i for i,(_,key) in enumerate(columns) if key=='xPts'),None)
    xp_values = [r.get('xPts') for r in rows] if xp_key is not None else []
    require(all(type(v) in (int,float) and math.isfinite(v) for v in xp_values),'Invalid xPts')
    lo=min([0]+xp_values); hi=max([1]+xp_values)
    for i,row in enumerate(rows):
        y=700+i*row_height
        if i%2==0:
            d.rectangle((160,y-8,3680,y+182),fill=frame.colors['navy_end'])
        paste_fit(image,frame.assets.player(row),(165,y,145,180))
        paste_fit(image,frame.assets.crest(row),(330,y+36,100,100))
        frame.text(d,450,y+28,row['player'],630,84,'name')
        frame.text(d,450,y+116,row['team'],630,52,'label','grey_text')
        for j,(_,key) in enumerate(columns):
            x=data_start+j*cell
            frame.text(d,x,y+30,metric(row,key),cell-18,70,'name','cyan' if key=='xPts' else 'white')
            if j==xp_key:
                value=row['xPts']
                span=cell-25
                zero=x+round(span*(0-lo)/(hi-lo))
                end=x+round(span*(value-lo)/(hi-lo))
                d.rectangle((x,y+124,x+span,y+145),fill=frame.colors['grey'])
                if value!=0: d.rectangle((min(zero,end),y+124,max(zero,end),y+145),fill=frame.colors['cyan'] if value>0 else frame.colors['red'])
                d.line((zero,y+120,zero,y+150),fill=frame.colors['white'],width=3)
        d.line((160,y+192,3680,y+192),fill=frame.colors['grey'],width=2)
    if xp_key is not None:
        frame.text(d,160,1740,f'xPts bars: {lo:.2f} to {hi:.2f} expected points (common scale, zero marked)',3520,52,'label','grey_text')
    frame.text(d,160,1810,verdict,3520,62,'name','gold')
    require(image.size==SIZE,'Invalid output dimensions')
    return image

def verified_rows(payload,mode,manager_id):
    state=payload.get('manager_state')
    require(isinstance(state,dict) and state.get('verified') is True and state.get('manager_id')==manager_id and state.get('season')==payload['meta']['season'] and state.get('gameweek')==payload['meta']['gameweek'],'MANAGER_STATE_UNVERIFIED')
    ids=state.get('squad_player_ids')
    require(isinstance(ids,list) and len(ids)==15 and len(set(ids))==15,'MANAGER_SQUAD_UNVERIFIED')
    # An upstream decision block must identify both candidates and its conclusion.
    # No fabricated verdict or generic squad masquerading as the requested manager.
    block=payload.get('analytical_graphs',{}).get(mode)
    require(isinstance(block,dict) and block.get('manager_id')==manager_id,'MASTER_ANALYTICAL_BLOCK_MISSING: '+mode)
    rows=block.get('rows')
    require(isinstance(rows,list) and 1<=len(rows)<=5,'Invalid analytical rows')
    known={}
    for p in payload.get('model_candidates',[])+payload.get('availability_flags',[]):
        known[p['player_id']]=p
    require(len({r.get('player_id') for r in rows})==len(rows),'Duplicate chart player')
    for row in rows:
        require(all(k in row for k in ('player_id','player_code','team_code','player','team')),'Missing player identity')
        original=known.get(row['player_id'])
        require(original is not None and all(row[k]==original.get(k) for k in ('player_code','team_code','player','team')),'Analytical row identity mismatch')
        for _,key in MODES[mode][1]:
            metric(row,key)
            if key in original and original[key] is not None:
                require(row[key]==original[key],f'Analytical metric mismatch: {key}')
    return rows,block.get('verdict')

def main():
    import argparse
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--payload',type=Path,required=True)
    p.add_argument('--source-root',type=Path,required=True)
    p.add_argument('--design-root',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--manager-id',type=int,required=True)
    p.add_argument('--mode',choices=MODES,default='risk')
    a=p.parse_args()
    payload=json.loads(a.payload.read_text())
    a.output.mkdir(parents=True,exist_ok=True)
    require(not any(a.output.iterdir()),'Verification output must be empty; stale frame prevention')
    receipt=dict(manager_id=a.manager_id,gameweek=payload['meta']['gameweek'],source=payload.get('source_repo'),fps_target=FPS,width=SIZE[0],height=SIZE[1],publishing=False,status='blocked')
    try:
        assets=MasterAssets(a.source_root,payload)
        frame=NativeBroadcast4K(a.design_root,assets)
        counts={}
        image=None
        for mode in MODES:
            rows,verdict=verified_rows(payload,mode,a.manager_id)
            candidate=render(frame,payload,mode,rows,verdict)
            counts[mode]=len(rows)
            if mode==a.mode: image=candidate
        require(image is not None,'Selected frame missing')
        frame.template.save(a.output/'vortex.png')
        target=a.output/'verification.png'
        image.save(target)
        with Image.open(target) as check:
            require(check.size==SIZE and check.format=='PNG','PNG verification failed')
            check.verify()
        receipt.update(status='passed',frame_sha256=hashlib.sha256(target.read_bytes()).hexdigest(),verified_rows=counts,mode=a.mode)
    except Exception as exc:
        receipt.update(error=str(exc))
        raise
    finally:
        (a.output/'verification-receipt.json').write_text(json.dumps(receipt,indent=2)+'\n')

if __name__=='__main__':
    main()
