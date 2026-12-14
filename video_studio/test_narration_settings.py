import unittest
from video_studio.narration_settings import narration_contract


class NarrationSettingsTests(unittest.TestCase):
    def test_wc_fh_reference_profiles(self):
        lock = narration_contract()
        self.assertEqual(lock["voice"], "en-GB-RyanNeural")
        self.assertEqual(lock["profiles"]["standard"], {"rate": "+7%", "pitch": "+0Hz", "volume": "+0%"})
        self.assertEqual(lock["profiles"]["enhanced"], {"rate": "+16%", "pitch": "+4Hz", "volume": "+0%"})
        self.assertEqual(lock["audio"]["body_music_gain"], 0.03)
        self.assertFalse(lock["transport"]["alternate_voice"])
        self.assertEqual(lock["private_notebook_parity_gate"], "pending")
        self.assertEqual(lock["runtime_audio_parity_gate"], "pending")
