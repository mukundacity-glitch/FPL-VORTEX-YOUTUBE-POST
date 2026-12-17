"""Safe public checkpoint: code locations only, never traceback values or paths."""
import re

_CATEGORIES = {"NameError", "KeyError", "AttributeError", "TypeError", "ValueError",
               "RuntimeError", "ImportError", "ModuleNotFoundError", "HTTPError",
               "TimeoutError", "FileNotFoundError", "PermissionError", "OSError"}


def checkpoint(label: str, error: BaseException | None = None) -> str:
    if not re.fullmatch(r"[0-9]{1,2}[A-Z]?", label):
        return "Setup or verification"
    result = f"Cell {label}"
    if error is None:
        return result
    category = type(error).__name__
    result += " " + (category if category in _CATEGORIES else "Exception")
    frames = []
    tb = error.__traceback__
    while tb is not None:
        name = tb.tb_frame.f_code.co_name
        if name == "<module>":
            name = "module"
        if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,47}", name) and 0 < tb.tb_lineno < 10_000_000:
            frames.append(f"{name}:{tb.tb_lineno}")
        tb = tb.tb_next
    if frames:
        result += " at " + " > ".join(frames[-3:])
    return result
