import unittest
from video_studio.render_contract import render_profile, parse_section, prepare_sections


class RenderContractTests(unittest.TestCase):
    def test_native_profiles(self):
        for name, expected in [('draft',(854,480,10)),('final',(3840,2160,30))]:
            p=render_profile(name)
            self.assertEqual((p['width'],p['height'],p['fps']), expected)
            self.assertTrue(p['native_canvas'])
        with self.assertRaises(ValueError): render_profile('720p')
    def test_plain_script_exact(self):
        s='I am not selling him!\nNot this week.'
        self.assertEqual(parse_section(s)['script'], s)
    def test_instruction_separation(self):
        p=parse_section('[SCRIPT]\nMy original words.\n[ANIMATION]\nShow my squad.\n[NARRATION]\nVoice: Ryan\nRate: +12%\nPitch: -2Hz\nVolume: +3%\nTone: excited\n[TIMING]\nMatch the audio.\n[TRANSITION]\nFade')
        self.assertEqual(p['script'],'My original words.')
        self.assertEqual(p['narration'],dict(voice='en-GB-RyanNeural',rate='+12%',pitch='-2Hz',volume='+3%'))
        self.assertEqual(p['directions']['animation'],'Show my squad.')
        self.assertEqual(p['unresolved'],['animation','timing','transition','narration_tone'])
    def test_preceding_script(self):
        self.assertEqual(parse_section('Welcome.\n[NARRATION]\nRate: 10%')['script'],'Welcome.')
    def test_invalid_instructions(self):
        for s in ('[SCRIPT]\nHi\n[UNKNOWN]\nX','[ANIMATION]\nHi','[SCRIPT]\nHi\n[SCRIPT]\nBye','Hi\n[NARRATION]\nRate: +999%','Hi\n[NARRATION]\nVoice: somebody else'):
            with self.subTest(s=s),self.assertRaises(ValueError):parse_section(s)
    def test_skips_and_profile_defaults(self):
        lock={'voice':'en-GB-RyanNeural','profiles':{'standard':{'rate':'+7%'},'enhanced':{'rate':'+16%'}}}
        p=prepare_sections({'intro':'Hi','review':' ','final':'Bye\n[NARRATION]\nRate: +3%'},'final',lock)
        self.assertEqual(list(p['scripts']),['intro','final'])
        self.assertEqual(p['sections']['intro']['narration']['rate'],'+16%')
        self.assertEqual(p['sections']['final']['narration']['rate'],'+3%')
        self.assertEqual(p['render_profile']['width'],3840)
