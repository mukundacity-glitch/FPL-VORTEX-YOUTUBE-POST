import unittest
from day2.script_video import Bad, parse, fill


def sample():
    block = lambda n: ''.join(f'VERSION {i}[show card] {{name}} {{rank}}[show verdict] yesIF DOUBT: [show verdict] wait' for i in range(1, n + 1))
    body = ''.join(f'## {i}. X (0:00-0:30){block(2) if i in (3, 5, 7) else "[show section] Gameweek {gw}."}' for i in range(1, 10))
    return 'BUY: A, BSELL: C, DHOLD: E, F' + body


class ScriptTests(unittest.TestCase):
    def test_single_line_paste(self):
        names, sections = parse(sample())
        self.assertEqual(names['SELL'], ['C', 'D'])
        self.assertEqual(len(sections[2]['blocks']), 2)
        self.assertTrue(sections[2]['blocks'][0][-1]['doubt'])

    def test_missing_version_and_unknown_blank(self):
        with self.assertRaises(Bad):
            parse(sample().replace('BUY: A, B', 'BUY: A, B, G'))
        with self.assertRaises(Bad):
            fill('{nope}', {})


if __name__ == '__main__':
    unittest.main()
