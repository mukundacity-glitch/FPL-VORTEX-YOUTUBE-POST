"""Privacy-safe helpers for shared Day 3 speech validation."""
from __future__ import annotations

SCENES = {
    "00_intro": "intro",
    "03_projected_goals": "projected goals",
    "03_defcon": "defensive contributions",
    "05_transfer_decision_desk": "transfer desk",
    "05_elite_1000_trends": "elite-team trends",
    "06_benching_dilemma": "bench decisions",
    "05_outro": "takeaways",
}
REASONS = {
    "team_codes": "club abbreviations",
    "api_fields": "machine-readable fields",
    "capital_codes": "unspoken abbreviations",
    "mixed_codes": "model abbreviations",
    "initials": "player initials",
    "fixture_codes": "fixture abbreviations",
    "chip_codes": "chip abbreviations",
    "non_idempotent": "inconsistent spoken wording",
    "other": "speech validation",
}
_PREFIXES = {
    "team short names:": "team_codes",
    "API-style fields:": "api_fields",
    "capital abbreviations:": "capital_codes",
    "mixed abbreviations:": "mixed_codes",
    "initial-form player names:": "initials",
    "compact fixture labels:": "fixture_codes",
    "chip abbreviations:": "chip_codes",
    "full-word narration is not idempotent": "non_idempotent",
}


def speech_reason(error: BaseException) -> str:
    # Only a closed vocabulary crosses into the public Actions log.
    return next((key for text, key in _PREFIXES.items() if text in str(error)), "other")


class SharedSpeechError(RuntimeError):
    def __init__(self, failures):
        super().__init__("Cell 18 full-word preflight found narration problems")
        self.failures = tuple(sorted({(scene if scene in SCENES else "unknown",
                                      reason if reason in REASONS else "other")
                                     for scene, reason in failures}))[:8]


def optional_spoken_note(note: str, normalize, *, context: str) -> str:
    """An optional external note cannot invalidate a required narration scene."""
    note = note.strip()
    if not note:
        return ""
    try:
        first = normalize(note, context=context, expand_player_context=False)
        if first and normalize(first, context=context, expand_player_context=False) == first:
            return first
    except (RuntimeError, ValueError):
        return ""
    return ""
