from __future__ import annotations

import unittest

from day3.premium_presentation import (
    PREMIUM_CSS_LINK,
    patch_html_presentation,
    patch_intro_narration_anchor,
    patch_premium_audio,
    patch_presentation,
)


class PresentationTests(unittest.TestCase):
    def test_offline_css_link_is_safe_inside_original_python_f_strings(self):
        source = '''html = f"""<html><head><style>body {{color:red}}</style></head><body><h1>Mixed Case</h1></body></html>"""'''
        transformed = patch_html_presentation(source)
        namespace = {}
        exec(compile(transformed, "<scene>", "exec"), namespace)
        self.assertIn(PREMIUM_CSS_LINK, namespace["html"])
        self.assertIn("data:text/css;base64,", namespace["html"])

    def test_regex_string_in_original_notebook_is_unmodified(self):
        source = 'value = re.sub(r"(?is)<style\\b[^>]*>.*?</style>", " ", value)\n'
        self.assertEqual(patch_html_presentation(source), source)

    def test_narration_intro_exact_sync_survives_full_word_aliasing(self):
        source = """import re as _vx_re
import html as _vx_html
def _vx_humanize_delivery(x):
    return x
def vx_full_word_narration(text):
    value = _vx_html.unescape(str(text or ""))
    value = value.replace("Now", "BAD_ALIAS")
    value = _vx_humanize_delivery(value)
    return value
"""
        namespace = {}
        exec(compile(patch_intro_narration_anchor(source), "<sync>", "exec"), namespace)
        intro = ("Welcome back. We have already covered the foundations. "
                 "Now it is decision time: the next Gameweek.")
        spoken = namespace["vx_full_word_narration"](intro)
        self.assertIn("Now it is decision time:", spoken)
        self.assertNotIn("BAD_ALIAS", spoken)
        self.assertEqual(spoken, namespace["vx_full_word_narration"](spoken))

    def test_low_music_with_original_ducking_and_fade(self):
        source = ("    BACKGROUND_MUSIC_GAIN = 0.050\n"
                  "    BACKGROUND_MUSIC_FADE_SECONDS = 1.50\n"
                  "    BACKGROUND_MUSIC_DUCK_RATIO = 10.0\n")
        result = patch_premium_audio(source)
        self.assertIn("BACKGROUND_MUSIC_GAIN = 0.028", result)
        self.assertIn("BACKGROUND_MUSIC_FADE_SECONDS = 2.20", result)
        self.assertIn("BACKGROUND_MUSIC_DUCK_RATIO = 10.0", result)

    def test_analysis_cells_stay_untouched(self):
        source = "GAMEWEEK_PLAN_ROLL = True\nPLAYER_POINTS = 23.5\n"
        for index in (0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 11, 12, 13, 14, 15,
                      16, 17, 18, 20, 29, 31, 32, 34, 36):
            self.assertEqual(patch_presentation(index, source), source)


if __name__ == "__main__":
    unittest.main()
