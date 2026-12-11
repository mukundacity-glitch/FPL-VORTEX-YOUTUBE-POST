"""Synthetic unit fixtures only: never evidence of production readiness."""
import json
import tempfile
import unittest
from pathlib import Path
from PIL import Image, ImageFont
from core_verification import NativeBroadcast4K, render, verified_rows, safe_path, metric, SIZE, MODES

class SyntheticAssets:
    def __init__(self):
        self.calls=[]
    def image(self,group,identity,minimum,transparent=False):
        self.calls.append((group,identity))
        im=Image.new('RGBA',(512,512),(0,0,0,0))
        im.paste((220,220,220,255),(100,100,400,400))
        return im
    def player(self,row):
        return self.image('players',row['player_code'],(1,500),True)
    def crest(self,row):
        return self.image('clubs',row['team_code'],(256,256),True)

class VerificationTests(unittest.TestCase):
    def test_paths_and_missing_values(self):
        for path in ('../bad','/abs','a/../b','a:b','a\\b'):
            with self.assertRaises(ValueError): safe_path(path)
        self.assertEqual(metric({'x':0},'x'),'0')
        with self.assertRaisesRegex(ValueError,'MISSING_METRIC'): metric({'x':None},'x')

    def test_generic_manager_rejected(self):
        with self.assertRaisesRegex(ValueError,'MANAGER_STATE_UNVERIFIED'):
            verified_rows({'meta':{'season':'test','gameweek':1}},'risk',1)

    def test_missing_personalized_block_rejected(self):
        payload={'meta':{'season':'test','gameweek':1},'manager_state':{'verified':True,'manager_id':1,'season':'test','gameweek':1,'squad_player_ids':list(range(15))}}
        with self.assertRaisesRegex(ValueError,'MASTER_ANALYTICAL_BLOCK_MISSING'):
            verified_rows(payload,'risk',1)

    def test_native_canvas_and_bench_render(self):
        import shutil
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            colors={'navy':'#070D1F','navy_end':'#0B1B3A','white':'#FFFFFF','gold':'#F5C542','cyan':'#22D3EE','grey':'#94A3B8','grey_text':'#CBD5E1','red':'#EF4444'}
            (root/'tokens.json').write_text(json.dumps({'slide':{'width':3840,'height':2160},'colors':colors,'handles':{'youtube':'test','x':'test'}}))
            font=Path(ImageFont.truetype('DejaVuSans.ttf',48).path)
            for rel in ('bebasneue/BebasNeue-Regular.ttf','barlowcondensed/BarlowCondensed-Bold.ttf','inter/Inter[opsz,wght].ttf'):
                dest=root/'fonts'/rel
                dest.parent.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(font,dest)
            assets=SyntheticAssets()
            frame=NativeBroadcast4K(root,assets)
            self.assertEqual(frame.template.size,SIZE)
            row={'player_id':1,'player_code':123,'team_code':45,'player':'Synthetic','team':'Test','bench_order':1,'start_probability_pct':80,'xPts':4.5}
            output=render(frame,{'meta':{'gameweek':1}},'bench',[row],'Synthetic unit test')
            self.assertEqual(output.size,SIZE)
            self.assertIn(('players',123),assets.calls)
            self.assertIn(('clubs',45),assets.calls)
            target=root/'verification.png'
            output.save(target)
            with Image.open(target) as im:
                self.assertEqual(im.size,SIZE)
                im.verify()

if __name__=='__main__': unittest.main()
