import unittest
from math import exp
from day1_math.adapters.day3_news_context import project,_FIELDS


class NewsContext(unittest.TestCase):
    def test_penalty_only_and_opponent_effect(self):
        row={k:0. for k in _FIELDS};row.update(override_active=True,manager_change_adjustment=.2,penalty_taker_adjustment=-.1)
        out=project(row,None)
        self.assertEqual(out['context_home_multiplier'],exp(.2))
        self.assertEqual(out['context_home_penalty_multiplier'],exp(.1))
        self.assertEqual(out['context_away_multiplier'],exp(-.2))
        self.assertEqual(out['context_away_penalty_multiplier'],exp(-.2))
    def test_neutral_cannot_hide_adjustments(self):
        row={k:0. for k in _FIELDS};row.update(override_active=False,rest_days_adjustment=.2)
        with self.assertRaises(ValueError):project(None,row)
