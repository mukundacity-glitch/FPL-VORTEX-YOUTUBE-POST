"""Day 3's local copy of the approved WC/FH narration conventions.

Source: verified WC/FH production notebook, cells 4 and 17 (speech module
spoken-fpl-v7-audio-exact-web-name), and its runner's cue polish. No runtime
access to WC/FH, Drive or any other repository is needed for these settings.
"""
from __future__ import annotations

import re

VOICE = "en-GB-RyanNeural"
PROFILE = {"rate": "+7%", "pitch": "+0Hz", "volume": "+0%"}
INTRO_PROFILE = {"rate": "+16%", "pitch": "+4Hz", "volume": "+0%"}

# The approved legacy values remain the default; preview uses the pinned source.
from design_system.theme import enabled as _universal_enabled
if _universal_enabled():
    from design_system.voice import voice_profile as _universal_voice_profile
    VOICE, PROFILE = _universal_voice_profile("production_fixed")
    _intro_voice, INTRO_PROFILE = _universal_voice_profile("production_scene")
    if _intro_voice != VOICE:
        raise RuntimeError("Universal Ryan profile identity mismatch")


ONES = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
TENS = "zero ten twenty thirty forty fifty sixty seventy eighty ninety".split()


def number(value):
    """WC/FH's read-aloud number wording, including every decimal digit."""
    value = str(value).replace(",", "")
    if value.startswith("-"):
        return "minus " + number(value[1:])
    if "." in value:
        a, b = value.split(".", 1)
        return number(a) + " point " + " ".join(ONES[int(c)] for c in b)
    n = int(value)
    if n < 0:
        return "minus " + number(-n)
    if n < 20:
        return ONES[n]
    if n < 100:
        return TENS[n // 10] + (" " + number(n % 10) if n % 10 else "")
    for scale, label in ((1000000000, "billion"), (1000000, "million"), (1000, "thousand"), (100, "hundred")):
        if n >= scale:
            return number(n // scale) + " " + label + (" " + ("and " if scale == 100 else "") + number(n % scale) if n % scale else "")
    raise ValueError("Invalid spoken number")


def speak_numbers(text: str) -> str:
    """Apply the speech form to text and cue matching, never to graphic data."""
    text = re.sub(r"£\s*(\d+(?:\.\d+)?)\s*(?:[mM]\b|million\b)(?:\s+(?:in the bank|ITB))?",
                  lambda m: "zero million pounds in the bank" if float(m[1]) == 0 else number(m[1]) + " million pounds",
                  text)
    text = re.sub(r"\b([1-5])-([1-5])-([1-5])\b(?:\s+formation)?",
                  lambda m: " ".join(number(m[i]) for i in (1, 2, 3)) + " formation", text)
    text = re.sub(r"\b(\d+(?:\.\d+)?)\s*%", lambda m: number(m[1]) + " percent", text)
    return re.sub(r"(?<!\w)-?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?(?!\w)",
                  lambda m: number(m[0]), text)


def polish_narration_cue(text: str) -> str:
    """Copy WC/FH's neutral filler edits without changing facts or cues."""
    return (text.replace(" Here's how I look at it.", "")
                .replace("Well, before you hit that button, there's something worth considering.",
                         "Before making a move, consider this.")
                .replace("My calculations put ", "I project ")
                .replace("Now, let's talk captaincy, because over six Gameweeks, getting these decisions right could make a huge difference.",
                         "Captaincy matters across these six Gameweeks."))


# Supplemental spoken equivalents for confirmed provider club labels outside
# the live Premier League roster. The notebook's dynamic FPL dictionary still
# resolves every current league team code before this speech-only pass.
_CLUB_SPEECH = {
    "FC Barcelona": "Barcelona",
    "Hamburger SV": "Hamburg",
    "Hamburg SV": "Hamburg",
    "MK Dons": "Milton Keynes Dons",
    "RC Strasbourg": "Strasbourg",
    "RB Leipzig": "Leipzig",
    "KVC Westerlo": "Westerlo",
    "FC Cologne": "Cologne",
    "FC Köln": "Cologne",
    "Getafe CF": "Getafe",
    "Omonoia FC": "Omonoia",
    "ACF Fiorentina": "Fiorentina",
    "TSV Hartberg": "Hartberg",
    "Willem II": "Willem the Second",
    "FC Kaiserslautern": "Kaiserslautern",
    "AC Milan": "Milan",
    "FC Porto": "Porto",
    "KV Mechelen": "Mechelen",
}
_CLUB_LABEL = re.compile(
    r"(?<!\w)(?:" + "|".join(map(re.escape, sorted(_CLUB_SPEECH, key=lambda name: (-len(name), name)))) + r")(?!\w)",
    re.IGNORECASE,
)
_CLUB_LABELS_FOLDED = {source.casefold(): spoken for source, spoken in _CLUB_SPEECH.items()}
# FC/CF/SC/AFC inside a proper club name are institutional designators, not
# part of its spoken name. Do not relax the guard for isolated acronyms.
_CLUB_DESIGNATOR_BEFORE = re.compile(r"(?<![\w.])(?:FC|CF|SC|AFC)\s+(?=[A-ZÀ-ÖØ-Þ][a-zà-öø-ÿ])")
_CLUB_DESIGNATOR_AFTER = re.compile(r"(?<!\w)([A-ZÀ-ÖØ-Þ][a-zà-öø-ÿ’'-]+)\s+(?:FC|CF|SC|AFC)(?!\w)")


def speak_club_names(text: str) -> str:
    named = _CLUB_LABEL.sub(lambda match: _CLUB_LABELS_FOLDED[match[0].casefold()], text)
    named = _CLUB_DESIGNATOR_BEFORE.sub("", named)
    return _CLUB_DESIGNATOR_AFTER.sub(lambda match: match[1], named)


def match_spoken_cue(text: str) -> str:
    return speak_numbers(speak_club_names(text))


def speak_delivery(text: str) -> str:
    return match_spoken_cue(polish_narration_cue(text))
