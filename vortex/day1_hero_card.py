"""Day 1 hero presentation adapters; no forecasts or editorial picks are computed here."""
from html import escape
import json
from pathlib import Path
import re

_ROOT = Path(__file__).parent


def hero_css():
    return (_ROOT / "day1_hero_card.css").read_text(encoding="utf-8")


def hero_runtime():
    source = (_ROOT / "day1_hero_card.js").read_text(encoding="utf-8")
    return ("(() => {\n" + source.split("\nexport {", 1)[0] +
            "\nwindow.VXHero={heroMarkup,mountHero,hydrateHeroCards,syncHeroReadout};"
            "window.VXHero.hydrateHeroCards();\n})();")


def hero_mount(data, *, element_id="", classes=""):
    payload = escape(json.dumps(data, ensure_ascii=False, allow_nan=False), quote=True)
    return (f'<div id="{escape(element_id, quote=True)}" class="vxh-host {escape(classes, quote=True)}" '
            f'data-vxh="{payload}"></div>')


READOUT = '<div class="vxh-readout" aria-hidden="true"><small></small><b></b></div>'
_TAGS = (
    ("fdr", "Fixture difficulty", r"\b(?:fixture difficulty|fixture ratings?|f d r|fdr|rated (?:\d|one|two|three|four|five))"),
    ("forecast", "Projected points", r"\b(?:projected points|expected points|x pts|xpts)\b"),
    ("minutes", "Playing time", r"\b(?:minutes|starts|starting)\b"),
    ("role", "Role and availability", r"\b(?:penalt(?:y|ies)|injur\w*|suspend\w*|availability)\b"),
    ("form", "Recent returns", r"\b(?:recent form|form rating|last six games|completed appearances|completed matches|actual points)\b"),
    ("goals", "Chance quality", r"\b(?:expected goals?|expected goal involvement|goals from|clean sheets|defensive contributions?)\b"),
    ("market", "Market movement", r"\b(?:transfers (?:in|out)|price (?:rise|fall|drop)|ownership|season points per million)\b"),
)


def readout_cues(words, start=0, end=float("inf")):
    """Identify phrases in Ryan's measured, current segment, not estimated offsets."""
    tokens = [
        (float(w["start"]), str(w.get("text", "")).strip())
        for w in (words or []) if w.get("start") is not None and start <= float(w["start"]) < end
    ]
    findings = []
    for i, (at, _) in enumerate(tokens):
        snippet = tokens[i:i+4]
        # Do not match a phrase that begins in a later word in the search window.
        subject = " ".join(re.sub(r"[^\w. ]+", " ", word.lower()).strip() for _, word in snippet)
        for topic, label, rule in _TAGS:
            if re.match(rule, subject):
                before = i
                while before > max(0, i-2) and not tokens[before-1][1].endswith((".", "?", "!", ";")):
                    before -= 1
                after = i
                while after + 1 < min(len(tokens), before+8) and not tokens[after][1].endswith((".", "?", "!", ";")):
                    after += 1
                copy = " ".join(w for _, w in tokens[before:after+1])
                if findings and findings[-1]["topic"] == topic and at-findings[-1]["start"] < 2.5:
                    break
                findings.append(dict(start=at, end=min(end, max(at+1.35, tokens[after][0]+.48)),
                                     topic=topic, label=label, text=copy))
                break
    return findings


def forecasts_by_player(master):
    """Only the already verified canonical analytical gameweek totals."""
    output = {}
    for row in (master or {}).get("tables", {}).get("player_gameweek", []):
        if row.get("coverage") != "pending" and row.get("analytical_xpts") is not None:
            output.setdefault(int(row["player_id"]), {})[int(row["gameweek"])] = row["analytical_xpts"]
    return output
