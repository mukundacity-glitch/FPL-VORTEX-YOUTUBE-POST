"""Fixed-vocabulary diagnostics for Day 3 on a public GitHub repository.

Notebook stdout, exception messages, paths, and payloads never go into this file.
"""
from __future__ import annotations

import argparse
import json
import subprocess
from pathlib import Path

PHASES = {
    "prepare": "prepare notebook",
    "official_snapshot": "capture official FPL snapshot",
    "freeze_inputs": "freeze official FPL inputs",
    "notebook_cell": "execute notebook",
    "verify_frozen": "verify frozen FPL inputs",
    "finalize": "finalize render evidence",
    "finished": "finished",
}
KINDS = {
    "archive_required": "required history unavailable or invalid",
    "deadline": "planning deadline passed or changed",
    "fpl_request": "official FPL request outside frozen evidence",
    "narration_contract": "narration timing or script check did not pass",
    "narration_voice_service": "the Ryan voice service did not return usable audio and word timings",
    "narration_text": "the final narration text did not pass the speech checks",
    "narration_cues": "required narration and animation cues could not be matched",
    "file_missing": "required input file missing",
    "timeout": "operation timed out",
    "subprocess": "renderer or subprocess failed",
    "data": "unexpected data shape or field",
    "dependency": "runtime dependency unavailable",
    "other": "unexpected runtime failure",
}


def failure_kind(exc: BaseException) -> str:
    causes = []
    while isinstance(exc, BaseException) and all(exc is not x for x in causes) and len(causes) < 10:
        causes.append(exc)
        exc = exc.__cause__ or exc.__context__
    prefixes = (
        (("FPL_CORE refresh is incomplete", "FPL_CORE refresh cannot verify", "Phase 1 historical/current-season Premier League evidence is incomplete",
          "Current-season source refresh failed"), "archive_required"),
        (("Day 3 planning deadline passed", "Day 3 recovery target moved",
          "Day 3 preflight target changed before capture", "The official FPL deadline changed"), "deadline"),
        (("Day 3 render requested uncaptured official FPL endpoint",
          "Day 3 render attempted uncaptured FPL endpoints"), "fpl_request"),
        (("Ryan TTS failed after package-compatible setup and retries:",
          "Edge TTS rate limit requires", "Narration requires non-empty audio"), "narration_voice_service"),
        (("Cell 18 full-word preflight", "Full-word narration", "FULL-WORD NARRATION"), "narration_text"),
        (("Cell 18 exact-sync preflight", "Ryan exact-sync phrase not found",
          "Elite outro narration order"), "narration_cues"),
        (("Gameweek Takeaway narration", "Elite outro narration duration",
          "Benching section timing", "DEFCON player-card and team target/avoid timings",
          "Narration requires non-empty audio", "Edge TTS rate limit"), "narration_contract"),
    )
    for e in causes:
        if type(e) is RuntimeError and isinstance(e.args[0] if e.args else None, str):
            for keys, kind in prefixes:
                if e.args[0].startswith(keys):
                    return kind
    for category, kind in (
        ((TimeoutError, subprocess.TimeoutExpired), "timeout"),
        ((FileNotFoundError,), "file_missing"),
        ((subprocess.CalledProcessError,), "subprocess"),
        ((ImportError,), "dependency"),
        ((ValueError, KeyError, IndexError, TypeError, AssertionError), "data"),
    ):
        if any(isinstance(e, category) for e in causes):
            return kind
    return "other"


class RuntimeStatus:
    def __init__(self, path: Path | None) -> None:
        self.path = path
        self.phase = "prepare"
        self.cell = None

    def checkpoint(self, phase: str, cell: int | None = None) -> None:
        self.phase, self.cell = phase, cell
        self._write(None)

    def fail(self, exc: BaseException) -> None:
        self._write(failure_kind(exc))

    def _write(self, kind: str | None) -> None:
        if self.path is None:
            return
        path = self.path
        temp = path.with_name(path.name + ".tmp")
        temp.write_text(json.dumps({"phase": self.phase, "cell": self.cell, "kind": kind}), encoding="utf-8")
        temp.replace(path)


def public_summary(path: Path) -> str:
    fallback = "No valid safe notebook checkpoint was recorded."
    try:
        with path.open("rb") as f:
            status = json.loads(f.read(2048))
    except (OSError, ValueError, TypeError):
        return fallback
    if not isinstance(status, dict) or set(status) != {"phase", "cell", "kind"}:
        return fallback
    phase, cell, kind = status["phase"], status["cell"], status["kind"]
    if not isinstance(phase, str) or phase not in PHASES:
        return fallback
    if cell is not None and (type(cell) is not int or not 0 <= cell <= 99 or phase != "notebook_cell"):
        return fallback
    if kind is not None and (not isinstance(kind, str) or kind not in KINDS):
        return fallback
    number = f" (cell {cell})" if cell is not None else ""
    reason = KINDS[kind] if kind else "process stopped before reporting an error"
    return f"{PHASES[phase]}{number}: {reason}."


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("file", type=Path)
    print(public_summary(parser.parse_args().file))
