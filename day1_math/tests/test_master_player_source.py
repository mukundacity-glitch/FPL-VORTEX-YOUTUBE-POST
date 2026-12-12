"""Master-selected numeric AST equals the original already-public notebook."""
import ast
from hashlib import sha256
import json
from pathlib import Path
import unittest
from day1_math.selected_math_source import source_text
from day1_math.adapters import original_shared_return_replay as shared
from day1_math.adapters import day3_analytic_replay as analytic

ROOT = Path(__file__).resolve().parents[1]
FEATURES = {"_vx_phase10_"+n for n in (
    "weighted_rate", "position_code", "build_assist_calibration", "availability",
    "set_piece_role", "weighted_mean", "shrunk_rate", "recent_gw",
    "short_rest_multipliers", "player_features", "summarize_defcon")}
SCORERS = {"_vx_phase10_"+n for n in (
    "expected_floor_poisson", "prob_ge_poisson", "apply_fixture_minutes",
    "bonus_rank_simulation", "competition_bonus_awards")}
CONSTANTS = {"PHASE10_"+n for n in (
    "CLEAN_SHEET_MIN_MINUTES","BPS_RULES","BPS_SIGMA_FLOOR","BONUS_SEED",
    "BONUS_SIMULATIONS","ATTACK_ALLOCATION_MODEL","ASSIST_MODEL",
    "CLEAN_SHEET_JOINT_MODEL","DEFENSIVE_STATE_MODEL")}

def cell(path, pin, idx):
    raw = path.read_bytes()
    if sha256(raw).hexdigest()!=pin:
        raise ValueError("Original source identity changed")
    return ast.parse("".join(json.loads(raw)["cells"][idx]["source"])).body

def dump(nodes):
    return [ast.dump(n, include_attributes=False) for n in nodes]

def selected_player(nodes):
    result = []
    for n in nodes:
        if isinstance(n,ast.FunctionDef) and n.name in shared.FUNCS|FEATURES|SCORERS:
            result.append(n)
        elif isinstance(n,ast.Assign) and len(n.targets)==1 and getattr(n.targets[0],"id",None) in shared.ASSIGNS|CONSTANTS:
            result.append(n)
        elif isinstance(n,ast.For) and n.lineno==2077 and n.end_lineno==2413:
            result.append(n)
    return result


class MasterSelectedSourceTests(unittest.TestCase):
    def test_exact_player_numeric_closure(self):
        original=cell(ROOT/"legacy_benchmarks/v1/notebooks/DAY3_source.ipynb",shared.NOTEBOOK_SHA,18)
        actual=ast.parse(source_text("player")).body
        self.assertEqual(dump(actual),dump(selected_player(original)))
        self.assertEqual(len(actual),47)
        self.assertEqual(set(shared._kernel(None)),set(shared._kernel(ROOT/"legacy_benchmarks/v1/notebooks/DAY3_source.ipynb")))
        analytic._sources(None)
