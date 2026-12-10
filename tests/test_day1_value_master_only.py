"""The Value Board remains a renderer; FPL DATA owns every forecast and pick."""
import ast
import inspect
from pathlib import Path
import unittest
from unittest.mock import patch

from vortex import day1_value_render as renderer

ROOT = Path(__file__).resolve().parents[1]


class MasterOnlyValueBoard(unittest.TestCase):
    def test_old_models_and_local_picks_physically_absent(self):
        for name in ("day1_value_live.py", "day1_value_board.py", "day1_value_picks.json"):
            self.assertFalse((ROOT / "vortex" / name).exists(), name)

    def test_explicit_master_edition_required(self):
        arg = inspect.signature(renderer.integrate).parameters["master_edition"]
        self.assertEqual(arg.kind, inspect.Parameter.KEYWORD_ONLY)
        self.assertIs(arg.default, inspect.Parameter.empty)
        with self.assertRaises(TypeError):
            renderer.integrate("unused", remotion_root="unused")
        with patch.object(renderer, "value_board", side_effect=ValueError("invalid master")) as mapper:
            with self.assertRaisesRegex(ValueError, "invalid master"):
                renderer.integrate("unused", remotion_root="unused", master_edition={"test": 1})
            mapper.assert_called_once_with({"test": 1})

    def test_no_standalone_local_forecast_or_optimizer(self):
        with self.assertRaisesRegex(SystemExit, "admitted master edition"):
            renderer.main()
        tree = ast.parse((ROOT / "vortex/day1_value_render.py").read_text())
        imports = [n.module or "" for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)]
        self.assertIn("day1_master_value", imports)
        self.assertNotIn("day1_value_live", imports)
        self.assertNotIn("day1_value_board", imports)
        self.assertNotIn("scipy.optimize", imports)

    def test_voice_is_still_shared(self):
        source = (ROOT / "vortex/day1_value_render.py").read_text()
        self.assertIn("settings = voice_settings(shared_voice)", source)
        self.assertIn("edge_tts.Communicate(text, **settings)", source)
        self.assertIn('master_theme("broadcast")', source)


if __name__ == "__main__":
    unittest.main()
