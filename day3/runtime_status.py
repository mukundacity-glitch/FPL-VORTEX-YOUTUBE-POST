"""Fixed-vocabulary diagnostics for Day 3 on a public GitHub repository.

Notebook stdout, exception messages, paths, and payloads never go into this file.
"""
from __future__ import annotations

import argparse
import json
import shutil
import threading
import time
import subprocess
from pathlib import Path

from day3.speech_contract import REASONS, SCENES, SharedSpeechError

PHASES = {
    "prepare": "prepare notebook",
    "official_snapshot": "capture official FPL snapshot",
    "freeze_inputs": "freeze official FPL inputs",
    "notebook_cell": "execute notebook",
    "verify_frozen": "verify frozen FPL inputs",
    "final_thoughts": "render Final Thoughts chapters",
    "short": "render vertical Short",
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
    "sigterm": "received SIGTERM",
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
        self.started = self.phase_started = time.monotonic()
        self.log_heartbeats = False

    def checkpoint(self, phase: str, cell: int | None = None) -> None:
        self.phase, self.cell = phase, cell
        self.phase_started = time.monotonic()
        self._write(None)
        if self.log_heartbeats:
            self.heartbeat()

    def heartbeat(self) -> None:
        phase, cell = self.phase, self.cell
        rss_kib = "unavailable"
        try:
            for line in Path("/proc/self/status").read_text().splitlines():
                if line.startswith("VmRSS:"):
                    rss_kib = line.split()[1]
                    break
        except OSError:
            pass
        disk_path = Path("/content") if Path("/content").is_dir() else Path.cwd()
        free_mib = shutil.disk_usage(disk_path).free // (1024 * 1024)
        print(f"[day3] phase={phase} cell={cell} elapsed_s={time.monotonic() - self.started:.1f} "
              f"phase_elapsed_s={time.monotonic() - self.phase_started:.1f} "
              f"python_rss_kib={rss_kib} free_disk_mib={free_mib}", flush=True)

    def watch(self, stop: threading.Event) -> None:
        while not stop.wait(30):
            self.heartbeat()

    def terminate(self, signum: int, _frame) -> None:
        self._write("sigterm")
        self.heartbeat()
        raise SystemExit(128 + signum)

    def fail(self, exc: BaseException) -> None:
        seen = set()
        current = exc
        while current is not None and id(current) not in seen and len(seen) < 10:
            if isinstance(current, SharedSpeechError):
                self._write("narration_text", current.failures)
                return
            seen.add(id(current))
            current = current.__cause__ or current.__context__
        self._write(failure_kind(exc))

    def _write(self, kind: str | None, speech=()) -> None:
        if self.path is None:
            return
        path = self.path
        temp = path.with_name(path.name + ".tmp")
        payload = {"phase": self.phase, "cell": self.cell, "kind": kind}
        if speech:
            payload["speech"] = [(scene, reason) for scene, reason in speech
                                 if scene in SCENES and reason in REASONS]
        temp.write_text(json.dumps(payload), encoding="utf-8")
        temp.replace(path)


def public_summary(path: Path) -> str:
    fallback = "No valid safe notebook checkpoint was recorded."
    try:
        with path.open("rb") as f:
            status = json.loads(f.read(2048))
    except (OSError, ValueError, TypeError):
        return fallback
    if not isinstance(status, dict) or set(status) not in (
            {"phase", "cell", "kind"}, {"phase", "cell", "kind", "speech"}):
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
    result = f"{PHASES[phase]}{number}: {reason}."
    if "speech" in status:
        details = status["speech"]
        if (kind != "narration_text" or cell != 32 or type(details) is not list
                or len(details) > 8 or any(
                    type(pair) is not list or len(pair) != 2
                    or not all(isinstance(label, str) for label in pair)
                    or pair[0] not in SCENES or pair[1] not in REASONS for pair in details)):
            return fallback
        if details:
            result += " " + "; ".join(f"{SCENES[scene]}: {REASONS[rule]}" for scene, rule in details) + "."
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("file", type=Path)
    print(public_summary(parser.parse_args().file))
