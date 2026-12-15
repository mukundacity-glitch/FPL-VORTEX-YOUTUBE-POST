import tempfile
import unittest
from pathlib import Path
from PIL import Image
from video_studio.player_board import draw_player_board, build_card, fdr_style

FONT='/usr/share/fonts/truetype/dejavu/DejaVuSansCondensed.ttf'
BOLD='/usr/share/fonts/truetype/dejavu/DejaVuSansCondensed-Bold.ttf'


class PlayerBoardTests(unittest.TestCase):
    def card(self):
        p=dict(id=1,code=100,team=2,element_type=4,web_name='TEST PLAYER',selected_by_percent='12.5')
        forecast=dict(player_id=1,player_code=100,team_id=2,club_code=9,price=6.5,avg_xpts=4.8,total_xmins=450,
                      weeks=[dict(gw=w,status='complete',fixtures=[dict(opponent='ABC',venue='H',fdr=2.6,xpts=4.8)]) for w in range(16,22)])
        return build_card(p,forecast,dict(player_id=1,expected_goals_per90=.42,expected_assists_per90=.22,expected_goal_involvements_per90=.64))
    def test_fdr(self):
        self.assertEqual(fdr_style(2.65)[1],'#47df81')
        self.assertEqual(fdr_style(2.66)[1],'#61d9f1')
        self.assertEqual(fdr_style(4.1)[1],'#da265c')
        with self.assertRaises(ValueError):fdr_style(float('nan'))
    def test_native_rasters_and_reveals(self):
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/'asset.png';Image.new('RGBA',(320,180),(240,240,240,255)).save(path)
            kwargs=dict(portrait=path,crest=path,logo=path,title_font=BOLD,name_font=BOLD,body_font=FONT,club_color='#103080',season='2026/2027')
            for profile,size in [('draft',(854,480)),('final',(3840,2160))]:
                base=draw_player_board(self.card(),profile=profile,reveal=0,**kwargs)
                full=draw_player_board(self.card(),profile=profile,reveal=3,**kwargs)
                self.assertEqual(full.size,size);self.assertNotEqual(base.tobytes(),full.tobytes())
                if profile=='final':self.assertEqual(full.getpixel((2630,1090)),(71,223,129))
    def test_identity_mismatch(self):
        with self.assertRaises(ValueError):build_card({'id':2},{'player_id':1},None)
