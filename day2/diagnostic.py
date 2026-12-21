"""Allowlisted failure stage and exception type only; no private traceback or values."""
from pathlib import Path
import json
import os
import re

_STAGE = "runner-setup"
_CELL = None
ALLOWED = {"runner-setup","notebook-prepare","shared-math","voice-preflight","notebook-cell","notebook-audit"}


def stage(name, cell=None):
    global _STAGE, _CELL
    if name not in ALLOWED or (cell is not None and not 0 <= cell <= 20):
        raise ValueError("Invalid diagnostic stage")
    _STAGE, _CELL = name, cell


def audit_location(error):
    """Only return a numeric location in the pinned, generated audit cell."""
    tb = error.__traceback__
    line = None
    while tb:
        if tb.tb_frame.f_code.co_filename == "DAY2_FINAL.ipynb::cell-19":
            line = tb.tb_lineno
        tb = tb.tb_next
    return line if type(line) is int and 1 <= line <= 10000 else None


def record_failure(error):
    root = os.environ.get("DAY2_SHARED_ROOT")
    if root:
        kind = type(error).__name__
        if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,79}", kind):
            kind = "Exception"
        data = {"stage": _STAGE, "cell": _CELL, "error_type": kind}
        line = audit_location(error)
        if _STAGE == "notebook-audit" and line is not None:
            data["audit_line"] = line
        (Path(root) / "day2_diagnostic.json").write_text(json.dumps(data))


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
    line = data.get("audit_line")
    if line is not None and (name != "notebook-audit" or type(line) is not int or not 1 <= line <= 10000):
        raise ValueError("Invalid audit location")
    suffix = f", audit_line={line}" if line is not None else ""
    print(f"Day 2 failure: stage={name}, cell={cell}, error_type={kind}{suffix}")


if __name__ == "__main__":
    public_summary()
