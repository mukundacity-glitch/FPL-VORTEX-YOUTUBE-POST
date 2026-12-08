from __future__ import annotations

import re
import unittest
import unicodedata

from day3.run_notebook import _patch_wc_fh_sync_numbers
from day3.wcfh_delivery import speak_delivery, speak_numbers


class WcFhDeliveryTests(unittest.TestCase):
    def test_uses_wc_fh_words_without_changing_numeric_facts(self):
        self.assertEqual(speak_delivery("My calculations put 6.1 expected points. Here's how I look at it."),
                         "I project six point one expected points.")
        self.assertEqual(speak_numbers("Gameweek 15, £5.7m, 4-4-2, 1,200 and -0.5"),
                         "Gameweek fifteen, five point seven million pounds, four four two formation, one thousand two hundred and minus zero point five")

    def test_preparation_is_idempotent_without_changing_player_names(self):
        text = "Igor Thiago projects 6.0 points, 3-5-2 shape. Avoid experimental £6.5m moves."
        spoken = speak_delivery(text)
        self.assertTrue(spoken.startswith("Igor Thiago"))
        self.assertEqual(speak_delivery(spoken), spoken)

    def test_spoken_and_numeric_cues_match_the_same_audio(self):
        original = '''def vx_norm_text(value):
    text=unicodedata.normalize("NFKD",str(value or ""))
    return re.sub(r"[^a-z0-9]+"," ",text.lower()).strip()
'''
        namespace = {"unicodedata": unicodedata, "re": re}
        exec(_patch_wc_fh_sync_numbers(original), namespace)
        norm = namespace["vx_norm_text"]
        self.assertEqual(norm("Before Gameweek 15"), norm("Before Gameweek fifteen"))
        self.assertEqual(norm("6.1 expected points"), norm("six point one expected points"))
        self.assertNotEqual(norm("6.1 expected points"), norm("six point seven expected points"))
