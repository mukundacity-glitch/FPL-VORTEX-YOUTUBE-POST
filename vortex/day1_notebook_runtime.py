"""Targeted runtime patch for the protected Day 1 notebook's FPL HTTP session.

The canonical 33-cell source remains byte-for-byte unchanged. The execution
runner applies this exact, idempotent transport-only substitution in memory,
using the same public-API headers as the standalone preflight.
"""

LEGACY_SESSION = '''session.headers.update({
        "User-Agent": "FPL-VORTEX/2.0",
        "Accept": "application/json",
    })'''

BROWSER_SESSION = '''from vortex.day1_preflight import FPL_REQUEST_HEADERS
    session.headers.update(FPL_REQUEST_HEADERS)'''


def patch_day1_fpl_session(source: str) -> str:
    if not isinstance(source, str):
        raise TypeError("Day 1 notebook source must be text")
    if BROWSER_SESSION in source:
        return source
    count = source.count(LEGACY_SESSION)
    if count != 1:
        raise RuntimeError(
            "Day 1 FPL transport patch expected one protected notebook session, "
            f"found {count}"
        )
    return source.replace(LEGACY_SESSION, BROWSER_SESSION, 1)


def patch_market_opening(source: str) -> str:
    """Remove the Brief from hosted Day 1 without editing the frozen notebook."""
    def replace_once(old, new):
        nonlocal source
        if source.count(old) != 1:
            raise RuntimeError("Day 1 Market Outlook layout marker changed: " + old.splitlines()[0])
        source = source.replace(old, new, 1)

    def gate(start, end):
        nonlocal source
        if source.count("\n"+start) != 1:
            raise RuntimeError("Could not identify the standalone Brief block")
        a = source.index("\n"+start)+1
        b = source.index(end, a)
        body = source[a:b].rstrip("\n")
        source = source[:a] + 'if SLIDE_SELECTION.get("00_intro", False):\n' + "\n".join(
            "    "+line if line else "" for line in body.split("\n")
        ) + "\n\n" + source[b:]

    replace_once('SLIDE_01_INTRO = True  # @param {type:"boolean"}',
                 'SLIDE_01_INTRO = False  # Hosted Day 1 opens with Market Outlook')
    replace_once('    ("00_intro", "INTRO", "intro_scene_4k.html"),\n',
                 '    ("02_fdr", "MARKET OUTLOOK", "fdr_scene_4k.html"),\n')
    replace_once('    ("03_projected_goals", "THE NUMBERS BEHIND THE POINTS", "projected_goals_scene_4k.html"),\n'
                 '    ("02_fdr", "MARKET OUTLOOK", "fdr_scene_4k.html"),\n',
                 '    ("03_projected_goals", "THE NUMBERS BEHIND THE POINTS", "projected_goals_scene_4k.html"),\n')
    replace_once('    ("00_intro",           "INTRO",            VIDEO / "00_intro.mp4"),\n',
                 '    ("02_fdr",             "MARKET OUTLOOK", VIDEO / "02_fdr.mp4"),\n')
    replace_once('    ("03_projected_goals", "THE NUMBERS BEHIND THE POINTS", VIDEO / "03_projected_goals.mp4"),\n'
                 '    ("02_fdr",             "MARKET OUTLOOK", VIDEO / "02_fdr.mp4"),\n',
                 '    ("03_projected_goals", "THE NUMBERS BEHIND THE POINTS", VIDEO / "03_projected_goals.mp4"),\n')
    replace_once('    "opening_policy": "gameweek_brief",','    "opening_policy": "market_outlook",')
    # Neighboring review/outro media stay independent. Keep the one variable
    # needed to construct the legacy scripts dictionary, even when not selected.
    gate("VX_BRIEF = build_brief(", "STYLE = r'''")
    replace_once("STYLE = r'''\n*{box-sizing:border-box}\nhtml,body{margin:0;width:3840px;height:2160px;overflow:hidden;background:#020711",
                 "VX_INTRO_AGENDA_SPOKEN = globals().get('VX_INTRO_AGENDA_SPOKEN', '')\n\nSTYLE = r'''\n*{box-sizing:border-box}\nhtml,body{margin:0;width:3840px;height:2160px;overflow:hidden;background:#020711")
    gate("INTRO = render_brief(", "OUTRO = Template(")
    replace_once('INTRO_HTML.write_text(INTRO,encoding="utf-8")\n'
                 'OUTRO_HTML.write_text(OUTRO,encoding="utf-8")\n'
                 'print("✅ INTRO HTML:",INTRO_HTML)\n'
                 'print(f"✅ The Gameweek Brief: {len(VX_INTRO_AGENDA)} agenda cards → verified review")',
                 'OUTRO_HTML.write_text(OUTRO,encoding="utf-8")')
    gate("# Reject an old opening left at the same cached path.",
         'if SLIDE_SELECTION.get("05_outro", True):\n    await export_4k_png(OUTRO_HTML,OUTRO_PNG)')
    replace_once('print("✅ INTRO + OUTRO TRUE 4K")\ndisplay(IPImage(filename=str(INTRO_PNG)))\n',
                 '')
    return source
