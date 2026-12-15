import unittest
from video_studio.voice_runtime import speech_module,prepare_voice

class VoiceRuntimeTests(unittest.TestCase):
    def test_exact_pinned_normalizer(self):
        self.assertEqual(speech_module().VERSION,'spoken-fpl-v7-audio-exact-web-name')
        spoken=prepare_voice('FPL VORTEX. GW16. £6.4m.',{'elements':[],'teams':[]},[])
        self.assertIn('Vortex',spoken)
        self.assertIn('six point four million pounds',spoken)
        self.assertNotIn('GW16',spoken)
