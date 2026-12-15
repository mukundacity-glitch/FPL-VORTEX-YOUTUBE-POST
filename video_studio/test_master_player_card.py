import tempfile
import unittest
from pathlib import Path

from PIL import Image
from video_studio.master_player_card import draw_master_card, reveal_progress

FONT = '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'
BOLD = '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'


class MasterPlayerCardTests(unittest.TestCase):
    def test_sequential_reveal(self):
        self.assertEqual(reveal_progress(5,5,6,6),(0,0,0,0,0,0))
        self.assertEqual(reveal_progress(6.5,5,6,6),(1,.5,0,0,0,0))
        self.assertEqual(reveal_progress(11,5,6,6),(1,1,1,1,1,1))

    def test_native_sizes_and_crest_and_tiles(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp=Path(tmp)
            portrait=tmp/'portrait.png'; crest=tmp/'crest.png'; opponent=tmp/'opp.png'
            Image.new('RGBA',(220,320),'#87a1bd').save(portrait)
            Image.new('RGBA',(100,100),'#f5e000').save(crest)
            Image.new('RGBA',(100,100),'#ff5500').save(opponent)
            weeks=[dict(gw=16+i,status='complete',xpts=4.5+i*.1,fixtures=[
                dict(opponent='ARS',opponent_club_code=3,venue='H',fdr=2.5,xpts=4.5+i*.1)])
                for i in range(6)]
            row=dict(player_id=7, name='Test Player',position=4,price=6.4,
                     avg_xpts=4.75,total_xmins=524,total_xpts=28.5,weeks=weeks)
            kw=dict(portrait=portrait,crest=crest,logo=crest,opponent_crests={3:opponent},
                    name_font=BOLD,body_font=FONT,club_color='#315a96',club_abbreviation='LEE')
            for profile,size in [('draft',(854,480)),('final',(3840,2160))]:
                early=draw_master_card(row,profile=profile,elapsed=5,**kw)
                middle=draw_master_card(row,profile=profile,elapsed=6.5,**kw)
                late=draw_master_card(row,profile=profile,elapsed=20,**kw)
                self.assertEqual(late.size,size)
                self.assertNotEqual(early.tobytes(),middle.tobytes())
                self.assertNotEqual(middle.tobytes(),late.tobytes())
                if profile=='final':
                    self.assertEqual(late.getpixel((1215,310)),(245,224,0))
                    self.assertEqual(late.getpixel((1450,1690)),(71,223,129))
            with self.assertRaises(ValueError):
                draw_master_card(row,profile='draft',elapsed=20,**{**kw,'opponent_crests':{}})
            with self.assertRaises(ValueError):
                draw_master_card(row,profile='draft',elapsed=20,observed={'player_id':8},**kw)
