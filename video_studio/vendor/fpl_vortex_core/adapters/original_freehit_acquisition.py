"""Isolated original Free Hit acquisition + calendar-plan dependency; no notebook side effects."""
import ast
import builtins
from hashlib import sha256
import json
from math import isfinite
from pathlib import Path
from types import ModuleType

from ..selected_math_source import source_text
from .original_wcfh_plan import PATH, PIN
from ..ingestion.point_in_time import instant

PINS = {
    "free_hit_plan": "4df40624a37d0081fcb2b146e191d8992c4bd53b51e4a4b062e72ccf60d2de52",
    "gameweek_plan": "18c3eaca418f6fc0884c26140c408d381d25c49125faf407d3dc09b84936c4a2",
}


def _load(root):
    if root is None:
        tree = ast.parse(source_text("free_hit"))
    else:
        raw = (Path(root) / PATH).read_bytes()
        if sha256(raw).hexdigest() != PIN:
            raise ValueError("WC-FH notebook identity mismatch")
        tree = ast.parse("".join(json.loads(raw)["cells"][4]["source"]))
    modules = {}
    def pure_import(name, globals=None, locals=None, fromlist=(), level=0):
        if name in PINS:
            return modules[name]
        if name not in {"__future__", "copy", "math", "collections", "datetime", "typing",
                        "urllib.parse", "numpy", "scipy.optimize", "scipy.sparse", "itertools"}:
            raise ImportError(f"Outside original acquisition closure: {name}")
        return builtins.__import__(name, globals, locals, fromlist, level)

    for name in ("gameweek_plan", "free_hit_plan"):
        match = [st.value for st in tree.body if isinstance(st, ast.Expr)
                 and isinstance(st.value,ast.Call) and isinstance(st.value.func,ast.Attribute)
                 and st.value.func.attr == "write_text" and isinstance(st.value.func.value,ast.BinOp)
                 and getattr(st.value.func.value.right,"value",None) == name + ".py"]
        if len(match) != 1:
            raise ValueError("Original acquisition source is missing or ambiguous")
        source = ast.literal_eval(match[0].args[0])
        if sha256(source.encode()).hexdigest() != PINS[name]:
            raise ValueError("Embedded acquisition module checksum mismatch")
        module = ModuleType(name)
        ns = module.__dict__
        ns["__builtins__"] = dict(vars(builtins), __import__=pure_import)
        exec(compile(source, PATH + ":" + name, "exec"),ns)
        modules[name] = module
    return modules["free_hit_plan"]


def run_freehit(root, players, teams, fixtures, *, events, gameweek, budget_tenths,
                weekly_models, news, effective_at, evaluated_at, completed_gameweeks,
                solver_seconds=20):
    """Evaluate frozen inputs as of evaluated_at. Caller authenticates source provenance.

    Original observed-role fallback is retained. Original heuristic scores without an
    xPts projection are not exported here as forecast xPts or a scored recommendation.
    """
    observed, now = instant(effective_at), instant(evaluated_at)
    if (type(gameweek) is not int or not 1<=gameweek<=38 or type(budget_tenths) is not int
            or budget_tenths<=0 or type(solver_seconds) is not int or not 1<=solver_seconds<=120
            or type(completed_gameweeks) is not int or not 0<=completed_gameweeks<gameweek
            or not 0<=(now-observed).total_seconds()<=43200):
        raise ValueError("Invalid Free Hit evaluation state")
    def unique(rows):
        ids=[r["id"] for r in rows]
        if len(set(ids))!=len(ids) or any(type(i)is not int or i<1 for i in ids):
            raise ValueError("Duplicate or invalid identity in Free Hit inputs")
        return set(ids)
    unique(events); pid=unique(players); tids=unique(teams); unique(fixtures)
    if any(p["team"] not in tids for p in players):
        raise ValueError("Invalid player club")
    for f in fixtures:
        if f["team_h"] not in tids or f["team_a"] not in tids or f["team_h"]==f["team_a"]:
            raise ValueError("Invalid Free Hit fixture")
    seen=set()
    for row in weekly_models:
        i=row["player_id"]
        if type(i)is not int or i not in pid or row["gameweek"]!=gameweek or i in seen:
            raise ValueError("Mixed gameweek or invalid Free Hit forecast identity")
        seen.add(i)
        for k,limit in (("p_start",1),("expected_minutes",None),("gameweek_expected_points",None)):
            val=row.get(k)
            if val is not None and (type(val) not in (int,float) or not isfinite(val)
                                    or k!="gameweek_expected_points" and (val<0 or limit and val>limit)):
                raise ValueError("Invalid Free Hit model measurement")
    m=_load(root)
    if m.next_gameweek(events,now)!=gameweek:
        raise ValueError("Wrong Free Hit target deadline")
    plan=m.build_free_hit_squad(players, teams, fixtures, gameweek, budget_tenths/10,
            press_conference_data=news, team_news_data=news, projection_data=weekly_models,
            context=dict(now=now,news_processed=True,source_snapshot_at=observed.isoformat(),
                         currency_multiplier=10,completed_gameweeks=completed_gameweeks,
                         solver_seconds=solver_seconds))
    if plan["captain_adjusted_xpts"] is None:
        raise ValueError("Original Free Hit team has unavailable xPts; not a scored recommendation")
    return plan
