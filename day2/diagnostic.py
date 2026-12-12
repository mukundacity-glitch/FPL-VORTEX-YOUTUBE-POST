"""Allowlisted failure stage and exception type only; no private traceback or values."""
from pathlib import Path
import json
import os
import re

_STAGE = "runner-setup"
_CELL = None
ALLOWED = {"runner-setup","notebook-prepare","shared-math","voice-preflight","notebook-cell"}


def stage(name, cell=None):
    global _STAGE, _CELL
    if name not in ALLOWED or (cell is not None and not 0 <= cell <= 20):
        raise ValueError("Invalid diagnostic stage")
    _STAGE, _CELL = name, cell


def record_failure(error):
    root = os.environ.get("DAY2_SHARED_ROOT")
    if root:
        kind = type(error).__name__
        if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,79}", kind):
            kind = "Exception"
        (Path(root) / "day2_diagnostic.json").write_text(json.dumps(
            {"stage": _STAGE, "cell": _CELL, "error_type": kind}))


def public_summary():
    path = Path(os.environ["DAY2_SHARED_ROOT"]) / "day2_diagnostic.json"
    if not path.is_file():
        print("Day 2: failure occurred before sanitized diagnostic was available.")
        return
    data = json.loads(path.read_text())
    name, cell, kind = data.get("stage"), data.get("cell"), data.get("error_type")
    if name not in ALLOWED or not isinstance(kind, str) or not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,79}", kind):
        raise ValueError("Invalid diagnostic")
    if cell is not None and (type(cell) is not int or not 0 <= cell <= 20):
        raise ValueError("Invalid diagnostic cell")
    print(f"Day 2 failure: stage={name}, cell={cell}, error_type={kind}")


if __name__ == "__main__":
    public_summary()
