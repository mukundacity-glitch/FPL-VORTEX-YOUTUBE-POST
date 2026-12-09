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
    replace_once(
        "from vortex.day1_transfer_outlook import build_outlook, narration as transfer_narration, render as render_transfers",
        "from vortex.day1_market_opening import build as build_outlook, narration as transfer_narration, render as render_transfers",
    )
    replace_once(
        '        datetime.fromisoformat(data_snapshot_timestamp),\n    )\n    VX_TRANSFER_ASSETS',
        '        datetime.fromisoformat(data_snapshot_timestamp),\n'
        '        lambda player_id: _fpl_module._vx_get_json(_market_session, f"/element-summary/{player_id}/"),\n'
        '    )\n    (Path(DATA_DIR) / "market_opening.json").write_text(json.dumps({\n'
        '        "gameweek": VX_TRANSFER_OUTLOOK["gameweek"], "player": VX_TRANSFER_OUTLOOK["title_name"],\n'
        '        "title": VX_TRANSFER_OUTLOOK["title"], "captured": VX_TRANSFER_OUTLOOK["captured"],\n'
        '    }), encoding="utf-8")\n    VX_TRANSFER_ASSETS',
    )
    replace_once('        data["bootstrap"], data["fixtures"].to_dict("records"), int(NEXT_GW),',
                 '        data["bootstrap"], _fpl_module._vx_get_json(_market_session, "/fixtures/"), int(NEXT_GW),')
    replace_once('    VX_TRANSFER_OUTLOOK = build_outlook(', '    _market_session = _fpl_module._vx_http_session()\n    VX_TRANSFER_OUTLOOK = build_outlook(')
    replace_once('        for side in ("in", "out") for row in VX_TRANSFER_OUTLOOK[side]',
                 '        for row in VX_TRANSFER_OUTLOOK["players"]')
    replace_once('from vortex.day1_transfer_outlook import NARRATION_LIMIT as TRANSFER_NARRATION_LIMIT',
                 'from vortex.day1_market_opening import NARRATION_LIMIT as TRANSFER_NARRATION_LIMIT')
    replace_once('            text, _ = transfer_narration(VX_TRANSFER_OUTLOOK, _vx_transfer_spoken_name, compact=True)',
                 '            text, VX_TRANSFER_BEATS = transfer_narration(VX_TRANSFER_OUTLOOK, _vx_transfer_spoken_name, compact=True)')
    replace_once('Market Outlook narration exceeds the under-two-minute export budget',
                 'Market Outlook narration exceeds the three-and-a-half-minute export budget')
    replace_once('        cues = [{"row": beat["row"], "start": start, "end": end}',
                 '        if starts:\n            starts[0] = 0.0\n'
                 '        cues = [{"row": beat["row"], "start": start, "end": end}')
    replace_once('        captions = caption_cues(words)\n        out.write_text(render_transfers(',
                 '        from vortex.day1_market_opening import producer_package\n'
                 '        (Path(DATA_DIR) / "market_outlook_package.json").write_text(json.dumps(\n'
                 '            producer_package(VX_TRANSFER_OUTLOOK, cues, script), ensure_ascii=False, indent=2\n'
                 '        ), encoding="utf-8")\n'
                 '        captions = caption_cues(words)\n        out.write_text(render_transfers(')
    replace_once('                         "events": [{"sel": f"#{cue[\'row\']}", "at": cue["start"], "dur": .3} for cue in cues],',
                 '                         "events": market_motion_events(cues),')
    replace_once('from vortex.day1_market_opening import producer_package',
                 'from vortex.day1_market_opening import producer_package, market_motion_events')
    replace_once('from vortex.day1_broadcast import REVIEW_PANEL_CSS',
                 'from vortex.day1_broadcast import REVIEW_PANEL_CSS\n'
                 'from vortex.day1_design import master_theme')
    replace_once('+ REVIEW_PANEL_CSS.read_text(encoding="utf-8")',
                 '+ REVIEW_PANEL_CSS.read_text(encoding="utf-8") + "\\n" + master_theme("review")')
    # The retrospective uses its own GW and observed points, never the upcoming
    # Market Outlook GW. Set this after the compact/provisional editorial pass.
    replace_once('_bench_line = next((beat for beat in segments if beat["id"] == "bench_intro"), None)',
                 'from vortex.day1_review_opening import review_handoff\n'
                 'next(beat for beat in segments if beat["id"] == "headline")["text"] = review_handoff(\n'
                 '    int(REVIEW_GW), int(gw_points) if _review_points_available else None,\n'
                 '    partial=GW_REVIEW_PARTIAL,\n'
                 ')\n'
                 '_bench_line = next((beat for beat in segments if beat["id"] == "bench_intro"), None)')
    replace_once('f"Gameweek {REVIEW_GW}: {formation}{_review_score_text}."\n    )\n    await make_segment',
                 'f"How did my Gameweek {REVIEW_GW} go?" if not GW_REVIEW_PARTIAL\n'
                 '        else f"How is my Gameweek {REVIEW_GW} going?"\n    )\n    await make_segment')
    replace_once('f"Gameweek {REVIEW_GW}, {formation}{_review_score_text}."\n    )\n    await make_segment',
                 'f"Now, my Gameweek {REVIEW_GW} review."\n    )\n    await make_segment')
    return source



def patch_day1_voice(source: str) -> str:
    """Replace active speech presets without altering immutable notebook source."""
    def substitute(old, new):
        nonlocal source
        if source.count(old) != 1:
            raise RuntimeError("Day 1 voice runtime marker drift: " + old.splitlines()[0])
        source = source.replace(old, new, 1)

    start = 'VOICE = "en-GB-RyanNeural"'
    end = 'print(f"✅ TTS voice: {VOICE}")'
    if source.count(start) != 1 or source.count(end) != 1:
        raise RuntimeError("Day 1 legacy voice block could not be identified")
    a = source.index(start)
    b = source.index(end, a)
    source = source[:a] + (
        'from vortex.day1_voice import settings as _vx_day1_voice_settings\n'
        '_VX_DAY1_SPEECH = _vx_day1_voice_settings()\n'
        'VOICE = _VX_DAY1_SPEECH["voice"]\n'
        'def vx_tts_profile(mood="analysis"):\n'
        '    return {key: _VX_DAY1_SPEECH[key] for key in ("rate", "pitch", "volume")}\n\n'
    ) + source[b:]
    substitute('print("✅ TTS moods: " + " • ".join(\n'
               '    f"{name} {profile[\'rate\']} / {profile[\'pitch\']}"\n'
               '    for name, profile in MOODS.items()\n'
               '))', 'print("✅ TTS: approved MY-FPL-DATA profile")')
    substitute('    profile = review_voice_profile(mood, variation=int(seg.get("player_id") or 0))',
               '    profile = vx_tts_profile(mood)')
    substitute('    review_voice_profile, measured_audio_report, word_timed_vtt,',
               '    measured_audio_report, word_timed_vtt,')
    substitute('async def make_audio(key,text,rate_override=None):', 'async def make_audio(key,text):')
    substitute('    if key == "00_intro":\n        profile["rate"] = "+0%"\n'
               '    if rate_override is not None:\n        profile["rate"]=str(rate_override)\n', '')
    return source



def patch_day1_render_mode(source: str) -> str:
    """Bridge the hosted selector onto legacy notebook video settings."""
    old = 'MP4_QUALITY = "FINAL"  # @param ["DRAFT", "FINAL"]'
    replacement = ('from vortex.day1_render_mode import render_mode as _day1_render_mode\n'
                   'MP4_QUALITY = _day1_render_mode().name.upper()')
    def change(before, after):
        nonlocal source
        if source.count(before) != 1:
            raise RuntimeError("Day 1 draft runtime marker drift: " + before.splitlines()[0])
        source = source.replace(before, after, 1)
    change(old, replacement)
    change('    VIDEO_WIDTH, VIDEO_HEIGHT, VIDEO_FPS = 854, 480, 5',
           '    _draft = _day1_render_mode()\n'
           '    VIDEO_WIDTH, VIDEO_HEIGHT, VIDEO_FPS = _draft.width, _draft.height, _draft.fps')
    change('    if W * 9 != H * 16:', '    if W * 9 != H * 16 and MP4_QUALITY != "DRAFT":')
    change('                viewport={"width": DESIGN_W, "height": DESIGN_H},\n'
           '                device_scale_factor=1,',
           '                viewport={"width": DESIGN_W, "height": DESIGN_H},\n'
           '                device_scale_factor=H / DESIGN_H if MP4_QUALITY == "DRAFT" else 1,')
    return source
