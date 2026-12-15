import unittest
from video_studio.master_script import parse_master_script, TITLES
from video_studio.render_contract import parse_section


class MasterScriptTests(unittest.TestCase):
    def test_all_twelve_headings(self):
        text = '# VORTEX Studio – Master Script\n' + '\n'.join(
            f'## {i}. {title}\nNarration: Exact words {i}.' for i, title in enumerate(TITLES, 1))
        self.assertEqual(list(parse_master_script(text)), list(TITLES.values()))

    def test_narration_and_directions_are_separate(self):
        result = parse_master_script('## INTRO & HOOK\nTimestamp: 00:00–00:10\n'
            'Narration: Hello managers!\nAnimation: Reveal player card.\nGraphics: FDR tiles.\n'
            'Voice settings: rate: +7%\nNarration: Let us begin.')
        p = parse_section(result['intro'])
        self.assertEqual(p['script'], 'Hello managers!\nLet us begin.')
        self.assertEqual(p['directions']['timing'], '00:00–00:10')
        self.assertEqual(p['directions']['animation'], 'Reveal player card.')
        self.assertEqual(p['directions']['graphics'], 'FDR tiles.')
        self.assertEqual(p['narration']['rate'], '+7%')

    def test_plain_and_bracket_headings(self):
        self.assertEqual(parse_master_script('[FINAL THOUGHTS]\nGood luck!'), {'final': 'Good luck!'})
        self.assertEqual(parse_master_script('## Top xPts - Next 6 Gameweeks\nWords.'), {'next6_xpts': 'Words.'})

    def test_empty_and_invalid_fail(self):
        for value in ('', 'no heading', 'INTRO & HOOK\nAnimation: move', 'INTRO & HOOK\nWords\nINTRO & HOOK\nMore'):
            with self.subTest(value=value), self.assertRaises(ValueError):
                parse_master_script(value)

    def test_blank_unused_headings_are_ignored(self):
        self.assertEqual(parse_master_script('INTRO & HOOK\n\nFINAL THOUGHTS\nBye.'), {'final': 'Bye.'})

    def test_large_section(self):
        text = 'x' * 20000
        self.assertEqual(parse_master_script('INTRO & HOOK\n' + text)['intro'], text)
