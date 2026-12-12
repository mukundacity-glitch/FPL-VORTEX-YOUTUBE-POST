import unittest
from xg_defcon_shorts import FPS, card_seconds, narration_script, VOICE, VOICE_RATE, VOICE_PITCH
from wc_fh.standalone_support import VOICE_NAME, VOICE_RATE as RATE, VOICE_PITCH as PITCH


class TimingTests(unittest.TestCase):
    def test_complete_statistic(self):
        line = narration_script("xG", "B. Fernandes leads the group with 5.20 xG in 12 appearances.", True)
        self.assertEqual(line, "B. Fernandes leads the group with 5.20 expected goals in 12 appearances.")
        self.assertIn("-2.5", narration_script("GAME_STATE", "-2.5 points", False))

    def test_matching_voice_and_frame_safe_holds(self):
        self.assertEqual((VOICE, VOICE_RATE, VOICE_PITCH), (VOICE_NAME, RATE, PITCH))
        for duration in [0.4, 3.9, 4.256, 8.51]:
            length = card_seconds(duration)
            self.assertGreaterEqual(length, duration + 1.09)
            self.assertAlmostEqual(length * FPS, round(length * FPS))
