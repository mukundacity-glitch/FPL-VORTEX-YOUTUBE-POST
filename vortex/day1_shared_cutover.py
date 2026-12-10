"""Isolate standard Day 1 presentation from retired forecast-building cells."""
import ast
from hashlib import sha256
import json
import re

# The upstream notebook is intentionally unchanged, preserving the rollback.
# Re-audit the block boundaries and dependency checks if its source changes.
NOTEBOOK_SHA256 = "8b9b0654308562da96b14afb9df6df957cacf2391277b463352c338705b3847e"
CELL_MARKER = re.compile(r"(?m)(?=^# ={20,}\n# [^\n]*\bCELL\s+\d+[A-Za-z]?\b[^\n]*\n)")


def _cut(source, marker):
    if source.count(marker) != 1:
        raise ValueError("Missing or ambiguous Day 1 notebook marker")
    return source.split(marker, 1)[1]


def without_legacy_models(cells, source_bytes):
    """Retain only audited non-math code from within the retired blocks."""
    if len(cells) != 33 or sha256(source_bytes).hexdigest() != NOTEBOOK_SHA256:
        raise ValueError("Day 1 notebook changed; audit before running shared cutover")
    assets_helpers = _cut(cells[8], "# P0 is the ONLY owner of Drive output folders.\n").split("\n",1)[1]
    colour = next(node for node in ast.parse(cells[10]).body
                  if isinstance(node,ast.FunctionDef) and node.name=="vx_phase4_fdr_colour_band")
    colour_source = ast.get_source_segment(cells[10],colour)
    retrospective = _cut(cells[10], "# Review GW is fully automatic; no hard-coded GW and no NEXT_GW-1 arithmetic.\n")
    retrospective = retrospective.split("\n",1)[1]
    return [(i, cells[i-1]) for i in range(1,6)] + [
        (9, "import os\n"+assets_helpers), (11, colour_source+"\n"+retrospective),
    ] + [(i,cells[i-1]) for i in range(20,34)]


def bind_edition(namespace, prepared):
    import pandas as pd

    if namespace["data"]["next_gw"] != prepared["provenance"]["start_gameweek"]:
        raise ValueError("Notebook preview and shared edition disagree")
    for name, records in prepared["brief"].items():
        namespace[name] = pd.DataFrame.from_records(records)
    # Personal information in the review is historical only. Do not turn
    # public past picks into current lineup or transfer recommendations.
    for name in ("phase11_recommended_lineup", "phase11_bench_order",
                 "phase11_captain_rankings", "phase11_transfer_shortlist"):
        namespace[name] = pd.DataFrame()


def encode_prepared_board(prepared):
    return json.dumps({"value_board": prepared["value_board"], "provenance":prepared["provenance"]},
                      allow_nan=False)


def decode_prepared_board(raw):
    parsed = json.loads(raw)
    board = parsed["value_board"]
    board["teams"] = {int(k):v for k,v in board["teams"].items()}
    for fixture in board["fixtures"]:
        fixture["fdr_by_team"] = {int(k):v for k,v in fixture["fdr_by_team"].items()}
    return parsed
