"""Run the prepared production cells, not just their syntax checks."""
import ast
import json
import math
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace
import unittest

from wc_fh.run_notebook import prepare_cells, request_controls


NOTEBOOK = Path(__file__).parent / "v3" / "WC_FH_source.ipynb"


class NotebookSmokeTests(unittest.TestCase):
    def test_actual_prepared_shared_smoke_is_offline_and_passes(self):
        # A child process keeps the notebook's generated imports isolated.
        script = '''
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from wc_fh.run_notebook import prepare_cells, request_controls

notebook = json.loads(Path("wc_fh/v3/WC_FH_source.ipynb").read_text())
with TemporaryDirectory() as directory:
    namespace = {"VX_MEDIA_WORK": Path(directory), "Path": Path}
    with patch("requests.sessions.Session.request", side_effect=AssertionError("Network in offline smoke")), \\
         patch("urllib.request.urlopen", side_effect=AssertionError("Network in offline smoke")), \\
         patch("subprocess.run", side_effect=AssertionError("External command in offline smoke")):
        for _, label, source in prepare_cells(notebook, request_controls({})):
            if label in ("1", "2", "3", "4", "5", "6"):
                exec(compile(source, "cell" + label, "exec"), namespace)
    results = namespace["_fplv_smoke_results"]
    assert len(results) == 7 and all(result.startswith("PASS") for result in results.values()), results
'''
        result = subprocess.run([sys.executable, "-c", script], cwd=NOTEBOOK.parents[2],
                                capture_output=True, text=True, timeout=90)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("7 offline interface checks passed", result.stdout)

    @classmethod
    def setUpClass(cls):
        cells = prepare_cells(json.loads(NOTEBOOK.read_text()), request_controls({}))
        source = next(source for _, label, source in cells if label == "4")
        assignment = next(node for node in ast.parse(source).body
                          if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name)
                          and node.targets[0].id == "_VX_MODULE_SOURCE")
        code = ast.literal_eval(assignment.value)
        names = {"normalize_player_card", "card_number", "card_sum", "card_ratio"}
        functions = [node for node in ast.parse(code).body
                     if isinstance(node, ast.FunctionDef) and node.name in names]
        namespace = {"math": math, "CARD_FIELDS": {}, "extend_hero_stats": lambda view, *args: view}
        exec(compile(ast.Module(body=functions, type_ignores=[]), "production-card", "exec"), namespace)
        cls.normalize = staticmethod(namespace["normalize_player_card"])

    def setUp(self):
        self.player = dict(id=1, team=1, element_type=3, minutes=0)
        self.fixture = dict(id=50, event=18, team_h=1, team_a=2, finished=False,
                            kickoff_time="2026-12-29T20:00:00Z")
        self.records = {(50, 1): dict(attack_fdr=2.3, defence_fdr=3.2)}

    def card(self, model, fixtures=None, position=3):
        return self.normalize(dict(self.player, element_type=position), [],
                              fixtures or [self.fixture], {}, model)

    def test_record_only_model_keeps_exact_attacking_and_defensive_ratings(self):
        model = SimpleNamespace(records=self.records)
        self.assertEqual(self.card(model)["fixtures"][0]["fdr"], 2.3)
        for position in (1, 2):
            self.assertEqual(self.card(model, position=position)["fixtures"][0]["fdr"], 3.2)

    def test_target_week_and_pre_kickoff_filters_remain_enforced(self):
        excluded = [dict(self.fixture, id=51, event=17), dict(self.fixture, id=52, event=None),
                    dict(self.fixture, id=53, started=True), dict(self.fixture, id=54, finished=True),
                    dict(self.fixture, id=55, kickoff_time=None), dict(self.fixture, id=56, team_h=3)]
        model = SimpleNamespace(records=self.records, target_gw=18)
        view = self.card(model, [*excluded, self.fixture])
        self.assertEqual([fixture["id"] for fixture in view["fixtures"]], [50])

    def test_missing_canonical_model_or_rating_still_fails_closed(self):
        models = [None, SimpleNamespace(records={}), SimpleNamespace(records={}, target_gw=18),
                  SimpleNamespace(records={(50, 1): {}}),
                  SimpleNamespace(records={(50, 1): {"attack_fdr": float("nan")}})]
        for model in models:
            with self.subTest(model=model), self.assertRaisesRegex(ValueError, "canonical FDR missing"):
                self.card(model)


if __name__ == "__main__":
    unittest.main()
