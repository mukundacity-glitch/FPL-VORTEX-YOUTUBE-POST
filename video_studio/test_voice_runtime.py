import unittest
from video_studio.voice_runtime import speech_module,prepare_voice,prepare_voice_review

class VoiceRuntimeTests(unittest.TestCase):
    def test_exact_pinned_normalizer(self):
        self.assertEqual(speech_module().VERSION,'spoken-fpl-v7-audio-exact-web-name')
        spoken=prepare_voice('FPL VORTEX. GW16. £6.4m.',{'elements':[],'teams':[]},[])
        self.assertIn('Vortex',spoken)
        self.assertIn('six point four million pounds',spoken)
        self.assertNotIn('GW16',spoken)

    def test_unresolved_pronunciation_draft_only(self):
        roster={'elements':[],'teams':[]}
        text='FPL VORTEX. XYZ.'
        spoken, review=prepare_voice_review(text,roster,[],draft=True)
        self.assertIn('XYZ',spoken)
        self.assertFalse(review['validation_passed'])
        self.assertGreater(review['unresolved_count'],0)
        with self.assertRaisesRegex(ValueError,'pronunciation validation failed'):
            prepare_voice_review(text,roster,[],draft=False)
        with self.assertRaises(ValueError):
            prepare_voice(text,roster,[])

    def test_valid_draft_and_final_match(self):
        roster={'elements':[],'teams':[]}
        draft=prepare_voice_review('FPL VORTEX. GW16.',roster,[],draft=True)
        final=prepare_voice_review('FPL VORTEX. GW16.',roster,[])
        self.assertEqual(draft,final)
        self.assertEqual(draft[1],{'validation_passed':True,'unresolved_count':0})
