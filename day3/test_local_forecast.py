import ast
import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import numpy as np

from day3.local_forecast import patch_local_forecast, read_staged_history
from day3.run_notebook import _prepare_code_cells


NOTEBOOK = Path(__file__).with_name("sources") / "day3.ipynb"


def namespace(source, names):
    tree = ast.parse(source)
    statements = [
        node for node in tree.body
        if (isinstance(node, ast.FunctionDef) and node.name in names)
        or (isinstance(node, ast.ImportFrom) and node.module == "day3.forecast_math")
    ]
    values = {"math": math, "np": np}
    exec(compile(ast.Module(body=statements, type_ignores=[]), str(NOTEBOOK), "exec"), values)
    return values


class Day3LocalForecastTests(unittest.TestCase):
    def test_notebook_uses_local_math_and_matches_reference(self):
        raw = json.loads(NOTEBOOK.read_text())["cells"]
        production = dict(_prepare_code_cells(NOTEBOOK))
        names = {
            11: ("_vx_phase4_wdl_probabilities", "_vx_phase4_closed_form_probabilities"),
            12: ("vx_phase4_attack_fdr", "vx_phase4_defence_fdr", "vx_phase4_fdr_colour_band"),
            18: ("_vx_phase10_weighted_mean", "_vx_phase10_expected_floor_poisson",
                 "_vx_phase10_prob_ge_poisson", "_vx_phase10_return_stats"),
        }
        samples = (
            (0.35, 2.8), (1.3, 1.3), (3.8, 0.25), (4.2, 4.4),
        )
        original = {}
        local = {}
        for index, selected in names.items():
            source = "".join(raw[index]["source"])
            deps = set(selected) | {
                "_vx_phase4_poisson_pmf", "_vx_phase4_poisson_vector",
                "_vx_phase4_adaptive_poisson_vector", "_vx_phase4_clip_fdr",
            }
            original.update(namespace(source, deps))
            local.update(namespace(production[index], set(selected)))
        for home, away in samples:
            for name in names[11]:
                old = original[name](home, away)
                new = local[name](home, away)
                if isinstance(old, dict):
                    self.assertEqual(old.keys(), new.keys())
                    old, new = list(old.values()), list(new.values())
                np.testing.assert_allclose(old, new, atol=1e-11, rtol=0)
        cases = {
            "vx_phase4_attack_fdr": [(0.4,), (3.2,), (8.0,)],
            "vx_phase4_defence_fdr": [(0.0,), (0.5,), (1.0,)],
            "vx_phase4_fdr_colour_band": [(2.49,), (2.5,), (3.0,), (4.0,), (5.0,)],
            "_vx_phase10_weighted_mean": [([2, 8, float("nan")], [1, 2, 3])],
            "_vx_phase10_expected_floor_poisson": [(0, 3), (1.25, 2)],
            "_vx_phase10_prob_ge_poisson": [(1.25, 2), (6, 10)],
            "_vx_phase10_return_stats": [([0, 2, 6, 10, 15],)],
        }
        for name, inputs in cases.items():
            self.assertEqual(local[name].__module__, "day3.forecast_math")
            for args in inputs:
                self.assertEqual(local[name](*args), original[name](*args))
        self.assertIn("read_staged_history(url, DRIVE_ROOT)", production[6])
        self.assertIn("#47df81", production[24])
        self.assertIn("#da265c", production[24])
        self.assertIn("HARDER → EASIER", production[24])
        self.assertIn("Start, bench or sell?", production[32])
        self.assertIn('_sync("Here is the plan",0.45)', production[33])

    def test_history_loader_requires_local_season_and_never_fetches(self):
        with TemporaryDirectory() as temp:
            root = Path(temp) / "2026-2027"
            root.mkdir()
            (root / "teams.csv").write_text("id,name\n1,Example\n")
            self.assertIn("Example", read_staged_history("https://archive/data/2026-2027/teams.csv", root))
            with self.assertRaises(FileNotFoundError):
                read_staged_history("https://archive/data/2026-2027/players.csv", root)
            with self.assertRaises(ValueError):
                read_staged_history("https://archive/data/2026-2027/%2E%2E/teams.csv", root)
