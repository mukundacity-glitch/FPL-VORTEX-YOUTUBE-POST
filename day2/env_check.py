"""Fail fast when the interpreter or system tools are wrong."""
import shutil
import sys

PYTHON = (3, 12)
TOOLS = ("ffmpeg", "ffprobe")


def check(version=sys.version_info, which=shutil.which):
    errors = []
    if tuple(version[:2]) != PYTHON:
        errors.append("Python %d.%d required, found %d.%d" % (*PYTHON, *version[:2]))
    errors += [f"missing tool: {t}" for t in TOOLS if not which(t)]
    return errors


if __name__ == "__main__":
    problems = check()
    print("\n".join(problems) or "PASS: environment")
    sys.exit(bool(problems))
