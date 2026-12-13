import ast
import json
from pathlib import Path
import unittest

from wc_fh.visuals import DISPLAY, style_renderers


class ChipVisuals(unittest.TestCase):
    def test_production_renderer_overrides(self):
        notebook = Path(__file__).parent / "v3/WC_FH_source.ipynb"
        source = next(s for cell in json.loads(notebook.read_text())['cells']
                      if '_VX_ELITE_FDR_SOURCE =' in (s := ''.join(cell['source'])))
        tree = ast.parse(style_renderers(source))
        modules = {n.targets[0].id: n.value.value for n in tree.body
                   if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name)
                   and isinstance(n.value, ast.Constant)}
        wildcard = modules['_VX_ELITE_FDR_SOURCE']
        self.assertTrue(DISPLAY.is_file())
        self.assertIn(str(DISPLAY), wildcard)
        self.assertIn("yy+112,32,WHITE", wildcard)
        self.assertNotIn("projected_points']*progress:.1f", wildcard)
        self.assertIn('e*e*(3-2*e)', wildcard)
        free_hit = modules['_VX_FREEHIT_PREMIUM_SUITE_SOURCE']
        self.assertIn("setProperty('--cue-lift'", free_hit)
        self.assertIn("setProperty('--metric-lift'", free_hit)
        self.assertIn('var(--cue-lift,0px)', free_hit)
        self.assertIn('data:font/ttf;base64,', free_hit)
