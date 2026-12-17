import tempfile
import unittest
from pathlib import Path
from PIL import Image
from video_studio.studio_player_cards import draw_studio_card
from video_studio.player_history import historical_points
from video_studio.episode_boards import scene_panels

FONT='/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'
BOLD='/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'

class StudioPlayerCardsTests(unittest.TestCase):
    def test_separate_templates_and_native_resolution(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);portrait=root/'p.png';crest=root/'c.png';logo=root/'l.png'
            Image.new('RGBA',(300,400),'#93AFCF').save(portrait)
            Image.new('RGBA',(100,100),'#FFFF00').save(crest)
            Image.new('RGBA',(160,80),'#FF99FF').save(logo)
            row=dict(player_id=1,name='Isak',full_name='Alexander Isak',position=4,price=9.6,
              ownership_pct=9.1,observed=dict(player_id=1,expected_goals_per90=.65),
              weeks=[dict(gw=16+i,status='complete',xmins=80,fixtures=[dict(opponent='ARS',
                     venue='H',opponent_club_code=3,fill='#47DF81',foreground='#000000',fdr_text='2.5',xpts=5.4)]) for i in range(6)],
              historical_points=[dict(gw=10+i,points=v) for i,v in enumerate([2,0,8,-1,13,5])],
              shot_heatmap={'bins':[[8,3,4],[5,2,1]],'count':5})
            kw=dict(portrait=portrait,crest=crest,logo=logo,opponent_crests={3:crest},
                    name_font=BOLD,body_font=FONT,club_color='#315A96',club_abbreviation='LIV')
            for profile,size in [('draft',(854,480)),('final',(3840,2160))]:
                intro=draw_studio_card(row,profile=profile,intro=True,**kw)
                full=draw_studio_card(row,profile=profile,intro=False,**kw)
                early=draw_studio_card(row,profile=profile,intro=False,progress=.2,**kw)
                self.assertEqual(intro.size,size)
                self.assertEqual(full.size,size)
                self.assertNotEqual(full.tobytes(),intro.tobytes())
                self.assertNotEqual(full.tobytes(),early.tobytes())
                # Intro's right edge stays empty; analysis has its evidence pitch there.
                x,y=round(size[0]*.94),round(size[1]*.75)
                self.assertEqual(intro.getpixel((x,y)),(7,13,31))
                self.assertNotEqual(full.getpixel((x,y)),intro.getpixel((x,y)))

    def test_intro_one_card_and_other_analysis_distinct(self):
        order=['intro','intro_brief','xg']
        cards=[{'player_id':1},{'player_id':2}]
        bindings={'scenes':[dict(section=s,sources=[],player_cards=cards,missing_player_ids=[],ambiguous_players=[]) for s in order],
                  'reports':{'xG':{'rows':[{'player_id':2}]}},'next6_xpts':{'rows':[]}}
        result=scene_panels({'script_order':order},bindings)
        self.assertEqual(result[0]['panels'],[{'type':'intro_player','row':cards[0]}])
        self.assertEqual([p['type'] for p in result[1]['panels']],['player','player'])
        self.assertEqual([p['type'] for p in result[2]['panels']],['report','player'])
        self.assertEqual(result[2]['panels'][1]['row'],cards[1])

    def test_history_keeps_negative_and_no_future_points(self):
        boot={'elements':[{'id':1}]}
        fixtures=[dict(id=gw,event=gw,finished=True,team_h_score=1,team_a_score=0,kickoff_time='2026-01-01T12:00:00Z') for gw in range(1,8)]
        def fetch(path):
            gw=int(path.split('/')[1]);points=-1 if gw==6 else gw
            return {'elements':[dict(id=1,stats={'total_points':points},explain=[dict(fixture=gw,stats=[{'points':points}])])]}
        got=historical_points(boot,fixtures,7,fetch)[1]
        self.assertEqual([r['gw'] for r in got],list(range(1,7)))
        self.assertEqual(got[-1]['points'],-1)
        fixtures[5]['finished']=False
        self.assertIsNone(historical_points(boot,fixtures,7,fetch)[1][-1]['points'])
