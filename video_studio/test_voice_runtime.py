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

    def test_last_speech_boundary_blocks_leaked_production_notes(self):
        from unittest.mock import patch
        roster={'elements':[],'teams':[]}
        with patch('video_studio.voice_runtime.speech_module') as normalizer:
            for text in ('Hello. [Cut to table]', 'Hello.\nAnimation: Show the board.', '00:05 Reveal the chart.'):
                with self.subTest(text=text),self.assertRaises(ValueError):
                    prepare_voice_review(text,roster,[],draft=True)
            normalizer.assert_not_called()

    def test_last_speech_boundary_removes_symbols_without_rewriting_words(self):
        from unittest.mock import patch
        roster={'elements':[],'teams':[]}
        with patch('video_studio.voice_runtime.speech_module') as normalizer:
            normalizer.return_value.prepare_tts.return_value={'tts_cleaned_narration':'Isak, not this week.','unresolved_tokens':[],'validation_passed':True}
            spoken,_=prepare_voice_review('**Isak** — not this week.\n---',roster,[],draft=True)
            normalizer.return_value.prepare_tts.assert_called_once_with('Isak, not this week.',roster,[])
            self.assertEqual(spoken,'Isak, not this week.')
