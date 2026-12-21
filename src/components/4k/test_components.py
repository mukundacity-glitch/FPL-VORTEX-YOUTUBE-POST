import json
import shutil
import tempfile
import unittest
from pathlib import Path
from PIL import Image, ImageFont
from components import BroadcastFrame4K, EdgeComparisonChart4K, RiskAndCardChart4K, BenchTierChart4K, number


class GraphicsTests(unittest.TestCase):
    def test_animation_preserves_values_and_order(self):
        from components import row_reveal
        curves = [[row_reveal(t/100, i, 6) for t in range(101)] for i in range(6)]
        for curve in curves:
            self.assertEqual((curve[0], curve[-1]), (0, 1))
            self.assertEqual(curve, sorted(curve))
        self.assertGreater(curves[0][20], curves[-1][20])

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.tmp.name)
        cls.config = json.loads(Path(__file__).with_name('template.json').read_text())
        cls.design = cls.root / 'design'
        cls.design.mkdir()
        colors = dict(gold='#F5C542', cyan='#22D3EE', navy='#070D1F', white='#FFFFFF', red='#EF4444',
                      yellow='#FACC15', green='#22C55E', grey='#94A3B8', grey_text='#CBD5E1')
        (cls.design / 'tokens.json').write_text(json.dumps({'colors':colors}))
        # Use a real scalable system font on Linux, macOS or Windows.
        for family in ('DejaVuSans.ttf', 'Arial.ttf', 'arial.ttf'):
            try:
                font = Path(ImageFont.truetype(family, 50).path)
                break
            except OSError:
                continue
        else:
            raise RuntimeError('Graphics tests need DejaVu Sans or Arial')
        for name in cls.config['font_files'].values():
            dest = cls.design / 'fonts' / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(font, dest)
        cls.template = cls.root / cls.config['template_aliases'][0]
        cls.template.parent.mkdir(parents=True)
        Image.new('RGB',(3840,2160),'#10203a').save(cls.template)
        fixture = dict(opponent='TST', venue='home', clean_sheet_probability=.3, fixture_rating=3.2)
        rows = [dict(player_id=i, player=f'Test player {i}', xPts=5.1, npxGI_per90=.4, ownership_pct=10,
                     yellow_cards=4, yellow_card_display='4/5', price_change_momentum=dict(price_pressure_pct=v, net_transfers_event=0),
                     fixtures=[fixture,dict(fixture,venue='away')], minutes_share_pct=75, bench_order=i+1)
                for i,v in enumerate([160,-140,0,None,12,-4])]
        cls.payload = dict(meta={'gameweek':1}, model_candidates=rows, bench_order={'scope':'generic_free_hit_one_week','bench':rows[:4],'starting_xi':[{}]*11})
        cls.frame = BroadcastFrame4K(cls.payload,cls.config,cls.root,cls.design)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_native_frame(self):
        self.assertTrue(self.frame.native_template)
        self.assertEqual(self.frame.base('TEST','Private preview')[0].size,(3840,2160))
        self.assertEqual(self.frame.fps,60)

    def test_edge_and_risk_extremes(self):
        for obj in (EdgeComparisonChart4K(self.payload,6,5),RiskAndCardChart4K(self.payload,6)):
            for progress in (0,1):
                self.assertEqual(obj.render(self.frame,progress).size,(3840,2160))

    def test_bench_double_fixtures(self):
        self.assertEqual(BenchTierChart4K(self.payload).render(self.frame).size,(3840,2160))

    def test_format_missing_and_zero(self):
        self.assertEqual(number(None),'N/A')
        self.assertEqual(number(0,0),'0')
        self.assertEqual(number(-97.9,1,'%',True),'-97.9%')
        with self.assertRaises(ValueError): number(float('nan'))

    def test_upscale_rejected_even_in_preview(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); alias=root/self.config['template_aliases'][1]; alias.parent.mkdir(parents=True)
            Image.new('RGB',(1600,900)).save(alias)
            with self.assertRaises(ValueError): BroadcastFrame4K(self.payload,self.config,root,self.design)
            with self.assertRaises(ValueError): BroadcastFrame4K(self.payload,self.config,root,self.design,True)

    def test_missing_template(self):
        with tempfile.TemporaryDirectory() as tmp, self.assertRaises(FileNotFoundError):
            BroadcastFrame4K(self.payload,self.config,tmp,self.design)

    def test_out_of_safe_zone(self):
        _,d=self.frame.base('TEST','Private preview')
        with self.assertRaises(ValueError): self.frame.text(d,0,0,'TEST',1000)

    def test_bad_bench_order(self):
        with self.assertRaises(ValueError): BenchTierChart4K(dict(self.payload,bench_order={'scope':'test','bench':[],'starting_xi':[]}))

if __name__ == '__main__': unittest.main()
