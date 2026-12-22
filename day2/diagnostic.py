"""Allowlisted failure stage and exception type only; no private traceback or values."""
from pathlib import Path
import json
import os
import re

_STAGE = "runner-setup"
_CELL = None
CELL_FAILURES = (
    ("Official FPL player ", " has no usable player code.", "missing-photo-code"),
    ("Missing official Day 2 portrait for FPL ID ", "", "missing-portrait"),
    ("Missing official Day 2 club crest for team code ", "", "missing-crest"),
    ("Static PNG output must be true 4K ", "", "png-output-dimensions"),
    ("PNG viewport is not exact 4K:", "", "png-viewport"),
    ("PNG body does not fill the 4K canvas:", "", "png-body-dimensions"),
    ("PNG body has a nonzero outer margin:", "", "png-margin"),
    ("PNG canvas background is transparent", "", "png-background"),
    ("Static source capture is ", "", "png-capture-dimensions"),
    ("Static PNG contains transparent pixels", "", "png-opacity"),
    ("Static PNG has a blank ", " instead of full-bleed artwork.", "png-blank-edge"),
)
CELL_FAILURE_CODES = frozenset(code for _, _, code in CELL_FAILURES)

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
        if _STAGE == "notebook-cell" and type(error) is RuntimeError:
            message = str(error)
            for prefix, suffix, code in CELL_FAILURES:
                if message.startswith(prefix) and message.endswith(suffix):
                    data["failure_code"] = code
                    break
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
    failure_code = data.get("failure_code")
    if failure_code is not None:
        if name != "notebook-cell" or not isinstance(failure_code, str) or failure_code not in CELL_FAILURE_CODES:
            raise ValueError("Invalid notebook failure code")
        suffix += f", failure_code={failure_code}"
    print(f"Day 2 failure: stage={name}, cell={cell}, error_type={kind}{suffix}")


if __name__ == "__main__":
    public_summary()
