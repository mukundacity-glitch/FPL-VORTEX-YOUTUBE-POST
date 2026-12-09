import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from vortex.day1_design import PROFILE, load_profile, master_theme, render_theme
from vortex.day1_notebook_runtime import patch_market_opening


class SharedDesignTests(unittest.TestCase):
    def test_scope_and_semantic_fixture_swatches(self):
        tokens = {
            "colors": {"cyan": "#113355", "navy": "#082020"},
            "font_sizes_min": {"generic": 48, "chip": 48, "label": 56,
                               "pitch_name": 72, "fdr_tile": 56},
            "fdr": {str(n): ["#225544", "#EEEEEE"] for n in range(1, 6)},
        }
        faces = '/* audited font faces */'
        for surface, marker in (("market", "#hook.active"), ("review", ".reviewPanel"),
                                ("numbers", ".profiles"), ("broadcast", ".vb-hero-fixtures")):
            css = render_theme(surface, tokens, faces)
            self.assertIn(marker, css)
            self.assertIn("--d1-cyan:#113355", css)
            self.assertIn("--d1-fdr-1:#225544", css)
            self.assertIn("audited font faces", css)
        self.assertNotIn(".pitchShell", render_theme("review", tokens, faces))
        tokens["colors"]["cyan"] = "red;}body{"
        with self.assertRaises(ValueError):
            render_theme("market", tokens, faces)

    def test_pin_and_no_market_dependency(self):
        raw = json.dumps({"fixture": "unit test"}).encode()
        with TemporaryDirectory() as temp, patch.dict(
            "vortex.day1_design.INPUTS", {PROFILE: hashlib.sha256(raw).hexdigest()}
        ):
            p = Path(temp) / "tokens.json"
            p.write_bytes(raw)
            self.assertEqual(load_profile(temp)["fixture"], "unit test")
            p.write_bytes(raw + b" ")
            with self.assertRaisesRegex(ValueError, "approved"):
                load_profile(temp)
        with patch.dict("os.environ", {"VORTEX_DAY1_DESIGN_PROFILE": "",
                                       "VORTEX_DAY1_SHARED_PACKET": "never-opened"}):
            self.assertEqual(master_theme("market"), "")

    def test_standard_and_boundary_production_wiring(self):
        root = Path(__file__).resolve().parents[1]
        workflow = (root / ".github/workflows/day-1.yml").read_text()
        self.assertEqual(workflow.count("python -m vortex.day1_design --profile-root"), 2)
        market = (root / "vortex/day1_market_opening.py").read_text()
        self.assertIn('master_theme("market")', market)
        self.assertNotIn("workflow_packet", market)
        notebook = patch_market_opening((root / "1_final_day1.py").read_text())
        self.assertEqual(notebook.count('master_theme("review")'), 1)
        self.assertIn('master_theme("numbers")', (root / "vortex/day1_player_hero.py").read_text())
        value = (root / "vortex/day1_value_render.py").read_text()
        self.assertIn('"themeCss": master_theme("broadcast")', value)
        self.assertIn('"--scale=2"', value)
        self.assertNotIn("value-board-1080.mp4", value)
        self.assertIn("shared = boundary_theme()", (root / "vortex/day1_engine/boundary.py").read_text())
