import unittest
from day2.run_notebook import season_bindings


class SeasonBindings(unittest.TestCase):
    def test_footer_uses_verified_edition(self):
        scope = season_bindings("2026-27")
        self.assertEqual(scope["EPL_SEASON"], "2026")
        self.assertEqual("{_vx_season_start}/{_vx_season_end}".format(**scope), "2026/27")
        with self.assertRaises(ValueError):
            season_bindings("2026-28")
