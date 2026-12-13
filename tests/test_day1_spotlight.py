import unittest
from pathlib import Path
from vortex.day1_spotlight import recent_settled_matches, spotlight_markup


class SpotlightFixtureTests(unittest.TestCase):
    def test_fixture_identity_order_and_true_zero(self):
        events = [{'id': gw, 'finished': True, 'data_checked': gw < 5} for gw in range(1, 6)]
        fixtures, history = [], []
        for i, gw in enumerate([1, 1, 2, 2, 3, 3, 4, 5], start=1):
            fixtures.append({'id': i, 'event': gw, 'finished': True,
                             'team_h': 1, 'team_a': 2, 'kickoff_time': f'2026-12-{i:02d}T15:00:00Z'})
            history.append({'fixture': i, 'round': gw, 'was_home': True, 'opponent_team': 2,
                            'minutes': 0 if i == 4 else 90,
                            'total_points': 0 if i in (4, 5) else -1 if i == 7 else i})
        teams = {2: {'short_name': 'ARS'}}
        rows = recent_settled_matches(history+history, fixtures, events, teams, 5)
        self.assertEqual([row['fixture'] for row in rows], [2, 3, 4, 5, 6, 7])
        self.assertEqual([row['points'] for row in rows], [2, 3, 0, 0, 6, -1])
        self.assertTrue(rows[2]['dnp'])
        self.assertFalse(rows[3]['dnp'])
        self.assertEqual((rows[0]['opponent'],rows[0]['venue']), ('ARS','H'))
        result = recent_settled_matches(history+[{**history[1], 'total_points': 12}],
                                        fixtures, events, teams, 5)
        self.assertNotIn(2, [row['fixture'] for row in result])
        self.assertEqual(len(recent_settled_matches([],fixtures,events,teams,5)),0)

    def test_only_in_gameweek_review_pipeline(self):
        script = Path('1_final_day1.py').read_text()
        self.assertIn('+ _spotlight_js', script)
        self.assertIn('ANIM_HTML.write_text',script[script.index('+ _spotlight_js'):])
        css, js = spotlight_markup()
        self.assertIn('#vxApprovedSpotlight', css)
        self.assertIn('window.__seek', js)
        self.assertNotIn('.footer', css)
        self.assertNotIn('.plBug', css)
        self.assertNotIn('innerHTML', js)
