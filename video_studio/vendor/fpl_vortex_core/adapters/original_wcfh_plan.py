"""Offline parity for WC/FH notebook cell 14, after legal squad selection.

Pure functions only: no widgets, notebook setup, external fetches or publishing.
The incumbent takes a complete player-by-gameweek points matrix. No extrapolation
from a one-round export and no claim that this stage originates those forecasts.
"""
import ast
from collections import Counter
from hashlib import sha256
from itertools import combinations
from math import isfinite
from pathlib import Path
import json

from ..selected_math_source import source_text

PIN = "d4f52f1987e6c80b9983b5a951886075d484cddb6f6ef49ae73af1f784507ae9"
PATH = "legacy_benchmarks/v1/notebooks/WC_FH_source.ipynb"


def _load(root):
    import pandas as pd
    import numpy as np
    if root is None:
        tree = ast.parse(source_text("squad"))
    else:
        raw = (Path(root) / PATH).read_bytes()
        if sha256(raw).hexdigest() != PIN:
            raise ValueError("WC-FH archived notebook checksum mismatch")
        tree = ast.parse("".join(json.loads(raw)["cells"][14]["source"]))
    names = ("_vx_best_lineup_local", "vx_static_plan_score")
    functions = [s for s in tree.body if isinstance(s, ast.FunctionDef) and s.name in names]
    if [f.name for f in functions] != list(names):
        raise ValueError("WC-FH cell functions changed")
    ns = dict(pd=pd, np=np, combinations=combinations)
    exec(compile(ast.Module(body=functions, type_ignores=[]), PATH, "exec"), ns)
    ns["_vx_best_lineup_fn"] = ns[names[0]]
    return ns[names[1]]


def evaluate_static_squad(root, squad, weeks, forecasts, *, freehit_xi=None, budget_tenths=1000):
    """Isolate the archived static-plan XI/captain evaluator, preserve input order for ties."""
    import pandas as pd
    weeks, squad = tuple(weeks), list(squad)
    if not weeks or any(type(g) is not int or not 1 <= g <= 38 for g in weeks) or sorted(set(weeks)) != list(weeks):
        raise ValueError("Invalid ordered gameweek horizon")
    if type(budget_tenths) is not int or budget_tenths <= 0 or len(squad) != 15:
        raise ValueError("Invalid budget or squad size")
    for row in squad:
        if any(type(row.get(k)) is not int or row[k] < 1 for k in ("player_id", "team_id", "price_tenths")):
            raise ValueError("Invalid player, team or price")
    ids = {p["player_id"] for p in squad}
    if (len(ids) != 15 or Counter(p["position"] for p in squad) != {"GK": 2, "DEF": 5, "MID": 5, "FWD": 3}
            or max(Counter(p["team_id"] for p in squad).values()) > 3
            or sum(p["price_tenths"] for p in squad) > budget_tenths):
        raise ValueError("Illegal WC-FH squad")
    frame = pd.DataFrame(squad)
    if freehit_xi is not None:
        lineup = tuple(freehit_xi)
        roles = Counter(p["position"] for p in squad if p["player_id"] in lineup)
        if (len(weeks) != 1 or len(lineup) != 11 or len(set(lineup)) != 11 or not set(lineup) <= ids
                or any(type(p) is not int for p in lineup) or roles["GK"] != 1
                or roles["DEF"] < 3 or roles["MID"] < 2 or roles["FWD"] < 1):
            raise ValueError("Invalid Free Hit starting XI")
        frame.attrs["freehit_lineup_ids"] = lineup
    rows, keys = [], set()
    for row in forecasts:
        gw, pid, value = (row[k] for k in ("gameweek", "player_id", "gameweek_expected_points"))
        if (type(gw) is not int or type(pid) is not int or gw not in weeks or pid not in ids
                or (gw, pid) in keys or type(value) not in (int, float) or not isfinite(value)):
            raise ValueError("Invalid or duplicate WC-FH forecast")
        keys.add((gw, pid))
        rows.append(dict(gameweek=gw, player_id=pid, gameweek_expected_points=value))
    if len(keys) != 15 * len(weeks):
        raise ValueError("Incomplete WC-FH forecast horizon")
    result = _load(root)(frame, weeks, pd.DataFrame(rows))
    return [{"gameweek": int(r.gameweek), "xi": list(map(int, r.xi.player_id)),
             "bench": list(map(int, r.bench.player_id)), "captain": int(r.captain_player_id),
             "vice": int(r.vice_captain_player_id), "formation": str(r.formation),
             "xi_xpts": float(r.xi_xpts), "captain_incremental_xpts": float(r.captain_incremental_xpts),
             "xi_plus_captain_xpts": float(r.xi_plus_captain_xpts), "bench_xpts": float(r.bench_xpts)}
            for r in result.itertuples()]
