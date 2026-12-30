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
        self.assertIsNone(signature(draw_master_card).parameters['palette'].default)
        self.assertEqual(CARD_PALETTE['white'],'#37003C')
