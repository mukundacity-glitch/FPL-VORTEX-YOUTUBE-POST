import unittest
from day2.script_video import Bad, parse, fill, match_player

TEAMS = [{'id': 1, 'name': 'Chelsea', 'short_name': 'CHE'}, {'id': 2, 'name': 'Ipswich', 'short_name': 'IPS'},
         {'id': 3, 'name': 'Brighton', 'short_name': 'BHA'}, {'id': 4, 'name': 'Liverpool', 'short_name': 'LIV'}]


def player(pid, team, first, last, owned):
    return {'id': pid, 'team': team, 'first_name': first, 'second_name': last, 'web_name': last,
            'selected_by_percent': owned}


# Invented ownership figures: they test the rule, not real players.
PLAYERS = [player(1, 1, 'Cole', 'Palmer', '30.0'), player(2, 2, 'Alex', 'Palmer', '0.5'),
           player(3, 3, 'Diego', 'Gomez', '2.0'), player(4, 4, 'Joe', 'Gomez', '1.5')]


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

    def test_names(self):
        def pick(typed):
            return match_player(typed, PLAYERS, TEAMS)['id']
        self.assertEqual(pick('Palmar'), 1)  # misspelt: clearly more owned wins
        self.assertEqual(pick('C Palmer'), 1)
        self.assertEqual(pick('A. Palmer'), 2)  # initial beats ownership
        self.assertEqual(pick('Palmer-Ipswich'), 2)  # typed club beats ownership
        self.assertEqual(pick('Gomez-BHA'), 3)
        self.assertEqual(pick('J Gomez'), 4)
        with self.assertRaises(Bad):
            pick('Gomez')  # neither clearly ahead
        with self.assertRaises(Bad):
            pick('Zzzz')


if __name__ == '__main__':
    unittest.main()
