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

    def test_documented_unpunctuated_and_parenthesised_headings_keep_same_content(self):
        import re
        expected = parse(sample())
        for punctuation in ('', ')'):
            text = re.sub(r'(## \d)\.', lambda m: m[1] + punctuation, sample())
            self.assertEqual(parse(text), expected)

    def test_mixed_heading_punctuation_is_allowed_without_changing_script(self):
        text = sample().replace('## 2.', '## 2').replace('## 5.', '## 5)')
        self.assertEqual(parse(text), parse(sample()))

    def test_missing_duplicate_out_of_order_and_two_digit_headings_still_fail(self):
        variants = (sample().replace('## 3.', '## 10.'),
                    sample().replace('## 3.', '## 2.'),
                    sample().replace('## 2.', '## 0.').replace('## 3.', '## 2.').replace('## 0.', '## 3.'),
                    sample() + '## 9. [show subscribe] Duplicate.', 'BUY: A SELL: B HOLD: C')
        for text in variants:
            with self.subTest(text=text[:80]), self.assertRaisesRegex(Bad, 'Found:'):
                parse(text)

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
        self.assertEqual(pick('Gomez'), 3)  # highest live ownership, even a narrow lead
        with self.assertRaises(Bad):
            pick('Zzzz')

    def test_name_formats_keep_the_same_identity(self):
        for typed in ('cole palmer', ' COLE   PALMER ', 'Palmer Cole', 'C.Palmer',
                      'c_palmer', 'CPalmer', 'Cole-Palmer', 'Cole\u00a0Palmer', 'Ｃｏｌｅ Ｐａｌｍｅｒ'):
            with self.subTest(typed=typed):
                self.assertEqual(match_player(typed, PLAYERS, TEAMS)['id'], 1)

    def test_club_formats_disambiguate_against_ownership(self):
        for typed in ('Palmer IPS', 'Palmer (Ipswich)', 'Palmer—IPS', 'Palmer/IPS',
                      'Ipswich: Palmer', '(IPS) Palmer', 'Ipswich Palmer', 'PalmerIPS',
                      'Palmer-Ipswihc'):
            with self.subTest(typed=typed):
                self.assertEqual(match_player(typed, PLAYERS, TEAMS)['id'], 2)

    def test_exact_name_beats_similar_popular_name_and_inferred_club(self):
        players = [player(5, 1, 'Ada', 'Holland', '50'), player(6, 2, 'Ben', 'Hollan', '.1'),
                   player(7, 2, 'Cam', 'Liverpool', '.1')]
        self.assertEqual(match_player('Hollan', players, TEAMS)['id'], 6)
        self.assertEqual(match_player('Liverpool', players, TEAMS)['id'], 7)

    def test_fuzzy_spelling_gap_is_preserved_before_ownership(self):
        players = [player(5, 1, 'Joe', 'Mac Allister', '.1'),
                   player(6, 2, 'Ben', 'Mc Allister', '50')]
        self.assertEqual(match_player('Mac Alliste', players, TEAMS)['id'], 5)

    def test_transliterated_accented_and_uppercase_names(self):
        players = [player(5, 1, 'João', 'Gonçalves', '2'), player(6, 2, 'Łukasz', 'Østergård', '1'),
                   player(7, 3, 'Ægir', 'Þórðarson', '1')]
        for typed, expected in (('JOAO GONCALVES', 5), ('joaogoncalves', 5),
                                ('LUKASZ OSTERGARD', 6), ('ÆGIR ÞÓRÐARSON', 7),
                                ('AEGIR THORDARSON', 7), ('Ægir Þórðarson-BHA', 7)):
            with self.subTest(typed=typed):
                self.assertEqual(match_player(typed, players, TEAMS)['id'], expected)

    def test_multiple_initials_and_exact_initial_beat_ownership(self):
        players = [player(5, 1, 'Bruno Miguel', 'Fernandes', '.1'),
                   player(6, 2, 'Ben', 'Fernandes', '50')]
        self.assertEqual(match_player('B. M. Fernandes', players, TEAMS)['id'], 5)
        self.assertEqual(match_player('BMFernandes', players, TEAMS)['id'], 5)
        self.assertEqual(match_player('A.Palmer', PLAYERS, TEAMS)['id'], 2)

    def test_wrong_explicit_club_and_unknown_input_fail_with_choices(self):
        for typed in ('Gomez-CHE', '!!!', '', '999999', 'NotARealPlayer'):
            with self.subTest(typed=typed), self.assertRaises(Bad):
                match_player(typed, PLAYERS, TEAMS)
        self.assertEqual(match_player(' 2 ', PLAYERS, TEAMS)['id'], 2)

    def test_shared_first_name_uses_current_ownership_without_minimum_or_ratio(self):
        players = [player(5, 1, 'Bruno', 'Alves', '.2'), player(6, 2, 'Bruno', 'Silva', '.3')]
        self.assertEqual(match_player('Bruno', players, TEAMS)['id'], 6)
        players[0]['selected_by_percent'] = '.4'
        self.assertEqual(match_player('Bruno', players, TEAMS)['id'], 5)
        self.assertEqual(match_player('Bruno (IPS)', players, TEAMS)['id'], 6)
        players[1]['selected_by_percent'] = '.4'
        # Equal ownership retains closest spelling, then stable FPL ID order.
        self.assertEqual(match_player('Bruno', players[::-1], TEAMS)['id'], 5)

    def test_list_formats_preserve_multiword_names_and_version_counts(self):
        body = sample()[sample().index('## 1.'):]
        for delimiter in (', ', '; ', ' | ', '\n• ', '\r\n* '):
            top = ''.join(label + ': ' + delimiter.join(names) + '\n'
                          for label, names in (('buy', ['Cole Palmer', 'João Pedro']),
                                               ('Sell', ['Gibbs-White', 'Van Hecke']),
                                               ('hold', ['A. Palmer', 'Dewsbury-Hall'])))
            names, sections = parse(top + body)
            self.assertEqual(names['BUY'], ['Cole Palmer', 'João Pedro'])
            self.assertEqual(names['SELL'], ['Gibbs-White', 'Van Hecke'])
            self.assertEqual(names['HOLD'], ['A. Palmer', 'Dewsbury-Hall'])
            self.assertEqual(len(sections[2]['blocks']), 2)

    def test_hyphenated_full_name_and_club_remain_one_player(self):
        text = sample().replace('BUY: A, B', 'BUY: Jean-Philippe Mateta-Crystal Palace, B')
        names, _ = parse(text)
        self.assertEqual(names['BUY'], ['Jean-Philippe Mateta-Crystal Palace', 'B'])


if __name__ == '__main__':
    unittest.main()
