"""The Day 2 Differential Picks renderer must keep its opponent crests."""
import unittest

from day2.run_notebook import _patch_differential_fdr_palette


SOURCE = """
def _s5_fdr_style(fdr):
    original = str(fdr)
    return original

# Module-level data deliberately sits between the two definitions.
_OPPONENT_CRESTS = {"AVL": "villa.svg", "LIV": "liverpool.svg"}
UNRELATED_RENDER_SETTINGS = {"class": "fixture"}

def render_fixture(opponent, fdr):
    return (_OPPONENT_CRESTS[opponent], f"{fdr:g}", _s5_fdr_style(fdr))
"""
PALETTE = {"2": ("green","black"), "3": ("neutral","white"), "4": ("red","white")}


class DifferentialGraphicsTests(unittest.TestCase):
    def test_style_change_keeps_exact_nonstyle_source_and_executable_crest_lookup(self):
        changed = _patch_differential_fdr_palette(SOURCE, PALETTE)
        sentinel = "# Module-level data"
        self.assertEqual(changed[changed.index(sentinel):], SOURCE[SOURCE.index(sentinel):])
        env = {}
        exec(compile(changed, "differential-fixture", "exec"), env)
        self.assertEqual(env["render_fixture"]("AVL", 2.5), ("villa.svg", "2.5", PALETTE["2"]))
        self.assertEqual(env["render_fixture"]("LIV", 4.5), ("liverpool.svg", "4.5", PALETTE["4"]))

    def test_missing_or_duplicate_style_anchor_fails_without_touching_other_code(self):
        for source in ("VALUE = 1\n", SOURCE + SOURCE):
            with self.subTest(source=source[:20]), self.assertRaisesRegex(RuntimeError, "style anchor"):
                _patch_differential_fdr_palette(source, PALETTE)
