"""Bright Day 2 visuals preserve local fonts and opt-in palette isolation."""
import unittest
from PIL import ImageFont
from day2.script_theme import CARD_PALETTE, gradient_background, script_fonts
from day2.script_presentation import page

class ThemeTests(unittest.TestCase):
    def test_fonts_are_bundled_verified_and_readable(self):
        for font in script_fonts():
            face=ImageFont.truetype(str(font),40)
            self.assertTrue(face.getlength('BUY · SELL · HOLD £')>0)
    def test_visual_category_does_not_mutate_content(self):
        for chapter in ('intro','buy','sell','hold','closing'):
            html=page('Evidence','<p>6.5 xPts</p>','Example',['',''],
                      {'logo':'example','league':'example'},19,chapter=chapter)
            self.assertIn(f'data-chapter="{chapter}"',html)
            self.assertIn('6.5 xPts',html)
        with self.assertRaises(ValueError):
            page('Evidence','<p>6.5 xPts</p>','Example',['',''],
                 {'logo':'example','league':'example'},19,chapter='unknown')
    def test_gradient_is_distinct_and_cached_source_is_not_mutated(self):
        first=gradient_background((320,180))
        original=first.getpixel((0,0))
        self.assertNotEqual(original,first.getpixel((319,0)))
        first.putpixel((0,0),(0,0,0,0))
        self.assertEqual(gradient_background((320,180)).getpixel((0,0)),original)
    def test_palette_is_opt_in(self):
        from inspect import signature
        from video_studio.master_player_card import draw_master_card
        from day2.script_hero import draw_script_card
        self.assertNotIn('palette',signature(draw_master_card).parameters)
        self.assertIsNone(signature(draw_script_card).parameters['palette'].default)
        self.assertEqual(CARD_PALETTE['white'],'#37003C')

    def test_native_uhd_frames_cannot_be_upscaled_from_draft(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from PIL import Image
        from day2.script_video import encode
        with TemporaryDirectory() as tmp:
            root=Path(tmp); frame=root/'low.png'
            Image.new('RGB',(1920,1080),'white').save(frame)
            with self.assertRaisesRegex(ValueError,'not native 3840x2160'):
                encode([frame],root/'unused.wav',root/'out.mp4',30,3840,2160,1.)
            self.assertFalse((root/'out.mp4').exists())

    def test_transparent_header_logo_style(self):
        from day2.script_presentation import CSS
        self.assertIn('.channel-logo,.league-logo{height:92px;background:transparent',CSS)

    def test_decision_colours_are_applied_to_text(self):
        from day2.script_presentation import CSS
        for colour in ('#00F578','#FFD83D','#FF5252'):
            self.assertIn(f'--chapter-text:{colour}',CSS)
        self.assertIn('verdict-label{display:block;color:var(--chapter-text)',CSS)

    def test_analysis_headings_are_subject_not_repeated_player_name(self):
        from day2.script_video import slide
        from day2.test_script_presentation import schedule
        row=schedule(1,1,2.5)
        v=dict(name='Example Player',total_points=123,ownership=12.3,price=4.5,
               form=5, last5_starts=5,last5_ga=2,last5_xgi=3.0,xg=2,xa=1,defcon90=8,
               next_mins=80,next_xpts=4.5,next5_xpts=22.5)
        for tag in ('stats','chart','xgdc','fixtures','xpts','forecast','verdict'):
            title,body=slide(tag,'',{},'BUY',v,row)
            self.assertNotIn(v['name'],title)
        self.assertEqual(slide('fixtures','',{},'BUY',v,row)[0],'Fixture difficulty')

    def test_chart_bands_and_day2_only_voice_rate(self):
        from day2.script_theme import relative_band
        from day2.script_video import script_voice_settings, keeper_narration
        from video_studio.narration_settings import narration_contract
        lock=narration_contract()
        before=dict(lock['profiles']['standard'])
        voice=script_voice_settings(lock)
        self.assertEqual(voice['rate'],'+14%')
        self.assertEqual(voice['pitch'],before['pitch'])
        self.assertEqual(voice['volume'],before['volume'])
        self.assertEqual(lock['profiles']['standard'],before)
        self.assertEqual([relative_band(v,[1,3,5]) for v in [1,3,5]],['low','mid','high'])
        self.assertEqual(relative_band(2,[2,2]),'level')
        self.assertEqual(relative_band(-1,[-2,-1]),'low')
        keeper={'name':'Example Keeper','position':'goalkeeper','keeper_saves':25,
                'keeper_cs':3,'keeper_gc':8,'last5_saves':12,'last5_cs':2,'last5_gc':4,'recent_matches':5}
        text=keeper_narration('xgdc','Expected goals and assists',keeper)
        self.assertIn('25 saves',text)
        self.assertIn('3 clean sheets',text)
        self.assertNotIn('Expected goals',text)
        recent=keeper_narration('chart','He has zero xG. His minutes are secure.',keeper)
        self.assertIn('12 saves',recent)
        self.assertNotIn('zero xG',recent)
        self.assertIn('His minutes are secure.',recent)
