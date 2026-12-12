"""Selected original mathematical source, independent of archived notebooks."""
from pathlib import Path


def source_text(name):
    if name not in {"player", "free_hit", "squad"}:
        raise ValueError("Unknown selected math source")
    return (Path(__file__).parent / "math_sources" / (name + ".py.txt")).read_text(encoding="utf-8")
