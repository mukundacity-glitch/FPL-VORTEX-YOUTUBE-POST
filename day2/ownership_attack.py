"""Day 2 Ownership Pressure: preserve the existing 10+10 rankings and present them."""
VISIBLE = 10
NARRATED = 3


def validate_rows(protect, attack, *, visible=VISIBLE):
    """Report a data contract error rather than silently hiding or duplicating a player."""
    if len(protect) != visible or len(attack) != visible:
        raise ValueError(f"Ownership Pressure needs {visible} ranked players per side")
    ids = [r["id"] for r in [*protect, *attack]]
    if len(set(ids)) != len(ids):
        raise ValueError("Ownership Pressure contains duplicate players")


def patch_cells(payload):
    """Patch only ownership narration (cell 4) and its graphics (cell 9)."""
    cells = payload["cells"]

    def source(i):
        return "".join(cells[i]["source"])

    def one(s, old, new):
        if s.count(old) != 1:
            raise ValueError("Day 2 Ownership Pressure anchor drift: " + old[:75])
        return s.replace(old, new, 1)

    def changes(src, pairs):
        for old, new in pairs:
            src = one(src, old, new)
        return src

    a = source(4)
    a = changes(a, [
        ('"display_count_per_side": 7', f'"display_count_per_side": {VISIBLE}'),
        ('"narrate_count_per_side": 5', f'"narrate_count_per_side": {NARRATED}'),
        ('if len(_s3_display_high) != 7 or len(_s3_display_low) != 7:',
         f'if len(_s3_display_high) != {VISIBLE} or len(_s3_display_low) != {VISIBLE}:'),
        ('display requires exactly 7 + 7 visible players', 'display requires exactly 10 + 10 visible players'),
        ('if len(_s3_narrated_high) != 5 or len(_s3_narrated_low) != 5:',
         f'if len(_s3_narrated_high) != {NARRATED} or len(_s3_narrated_low) != {NARRATED}:'),
        ('narration requires the top five players from each visible column',
         'narration requires the top three players from each visible column'),
        ('"PASS" if len(_s3_display_high) == 7', f'"PASS" if len(_s3_display_high) == {VISIBLE}'),
        ('"PASS" if len(_s3_display_low) == 7', f'"PASS" if len(_s3_display_low) == {VISIBLE}'),
        ("len({r['id'] for r in (_s3_display_high + _s3_display_low)}) == 14",
         f"len({{r['id'] for r in (_s3_display_high + _s3_display_low)}}) == {2 * VISIBLE}"),
        ('"narrated_top_five_each_side"', '"narrated_top_three_each_side"'),
        ('"PASS" if len(_s3_narrated_high) == 5 and len(_s3_narrated_low) == 5',
         f'"PASS" if len(_s3_narrated_high) == {NARRATED} and len(_s3_narrated_low) == {NARRATED}'),
        ('_s3_p1, _s3_p2, _s3_p3, _s3_p4, _s3_p5 = _s3_narrated_high[:5]',
         '_s3_p1, _s3_p2, _s3_p3 = _s3_narrated_high'),
        ('_s3_a1, _s3_a2, _s3_a3, _s3_a4, _s3_a5 = _s3_narrated_low[:5]',
         '_s3_a1, _s3_a2, _s3_a3 = _s3_narrated_low'),
        ('    comparison = str(row.get("comparison_player_name") or "the popular same-position benchmark")',
         '    comparison = "the popular same-position benchmark"'),
        ('the right shows credible lower-exposure attacks.', 'the right shows lower-exposure options to consider.'),
        ("    + f\"Then {_s3_a3['full_name']} becomes interesting if {_s3_a3['expected_minutes']} expected minutes hold. \"",
         "    + f\"Then {_s3_a3['full_name']} becomes interesting at {_s3_a3['expected_points']:.2f} projected points and {_s3_a3['expected_minutes']} expected minutes. \""),
        ('SCENE3_MIN_SECONDS = 60.0', 'SCENE3_MIN_SECONDS = 25.0'),
        ('7 + 7 Ownership Pressure layout', '10 + 10 Ownership Pressure layout'),
        ('    "display_high_7": _s3_display_high,', '    "display_high_10": _s3_display_high,'),
        ('    "display_low_7": _s3_display_low,', '    "display_low_10": _s3_display_low,'),
        ('    "narrated_high_5": _s3_narrated_high,', '    "narrated_high_3": _s3_narrated_high,'),
        ('    "narrated_low_5": _s3_narrated_low,', '    "narrated_low_3": _s3_narrated_low,'),
        ('        "visible_per_side": 7,\n        "narrated_per_side": 5,',
         '        "visible_per_side": 10,\n        "narrated_per_side": 3,'),
        ('_s3_data_updated = _s3_datetime.now(', '''from day2.elite_transfers import latest as _vx_elite_latest, copy as _vx_elite_copy
_vx_elite_packet = (_vx_elite_latest(_day2_frozen("bootstrap"))
                    if SCENE_SELECTION.get("scene_03_split_screen", False) else {"state": "NOT SELECTED"})
_vx_elite_label, _ = _vx_elite_copy(_vx_elite_packet)
_s3_data_updated = _s3_datetime.now('''),
        ('    "display_low_10": _s3_display_low,', '    "display_low_10": _s3_display_low,\n'
         '    "elite_transfer_label": _vx_elite_label,\n    "elite_transfer": _vx_elite_packet,'),
    ])
    for row, nth in (("_s3_p4", 4), ("_s3_p5", 5), ("_s3_a4", 4), ("_s3_a5", 5)):
        candidates = [line for line in a.splitlines(keepends=True)
                      if f'{{{row}[' in line and 'vx_full_word_narration' in line]
        if len(candidates) != 1:
            raise ValueError(f"Ownership Pressure missing old row {nth} cue")
        a = one(a, candidates[0], "")
    for fourth in ("_s3_p4", "_s3_a4"):
        lines = [line for line in a.splitlines(keepends=True) if line.startswith("    + f") and fourth in line]
        if len(lines) != 1:
            raise ValueError(f"Ownership Pressure missing old narrated row {fourth}")
        a = one(a, lines[0], "")
    a = changes(a, [
        ('# The visual contract guarantees five narrated players per side.',
         '# Only the top three in each existing ranking receive voiceover cues.'),
        ('# Trigger order must match the spoken 5 protect -> 5 attack sequence.',
         '# Trigger order follows the spoken three protect, then three attack sequence.'),
        ('# NARRATION — top five from EACH visible column, automatically selected.',
         '# NARRATION — top three from EACH visible column, automatically selected.'),
        ('# FIX 3 DISPLAY CONTRACT — retain the full analytical 10+10 pool, but render 7+7.\n'
         '# The top five from each visible column are the only players narrated in detail.\n'
         '# This keeps the scene readable at 4K without shrinking typography or player images.',
         '# Display the full existing analytical 10+10 pool; voice only the top three per side.'),
        ('# Scene 3 itself deliberately shows only 7+7 so 4K video text and images stay large.',
         '# Scene 3 displays all ten selected players per side.'),
        ('# Fix 3 presentation keys: 7 visible per side, top 5 narrated per side.',
         '# Presentation contract: ten visible, three narrated on each side.'),
        ('# User-approved target is one minute to two and a half minutes. Day 1\'s\n'
         '# analysis mood (+10%) normally keeps this below 150s. A small live-data\n'
         '# overshoot is reported but never disconnects or stops Run all.',
         '# Keep a minimum sanity check with the shorter six-player script.'),
    ])

    b = changes(source(9), [
        ('# FIX 3: 7 + 7 LARGE PLAYER ROWS • TOP 5 EACH SIDE NARRATION FOCUS',
         '# 10 + 10 PLAYER ROWS • TOP 3 EACH SIDE NARRATION FOCUS'),
        ('# Presentation uses the dedicated 7+7 lists. Legacy 10+10 analytical pools remain\n'
         '# in SCENE_DATA for downstream logic and backwards compatibility.',
         '# Present the complete ranked pools, with no change to their selection logic.\n'
         'from day2.ownership_attack import validate_rows as _validate_pressure_rows'),
        ('_s3_high = list(_s3.get("display_high_7") or list(_s3.get("high_players") or [])[:7])',
         '_s3_high = list(_s3["display_high_10"])'),
        ('_s3_low = list(_s3.get("display_low_7") or list(_s3.get("low_players") or [])[:7])',
         '_s3_low = list(_s3["display_low_10"])'),
        ('_s3_high[:5] + _s3_low[:5]', '_s3_high[:3] + _s3_low[:3]'),
        ('if len(_s3_high) != 7 or len(_s3_low) != 7:\n'
         '    raise RuntimeError(f"Scene 3 Fix 3 requires exactly 7 + 7 visible players; got {len(_s3_high)} + {len(_s3_low)}")',
         '_validate_pressure_rows(_s3_high, _s3_low)'),
        ('len(set(_high_ids + _low_ids)) != 14', 'len(set(_high_ids + _low_ids)) != 20'),
        ('expected 14 unique visible player IDs', 'expected 20 unique visible player IDs'),
        ('narrated = rank <= 5', 'narrated = rank <= 3'),
        ('grid-template-rows:repeat(7,minmax(0,1fr));gap:10px', 'grid-template-rows:repeat(10,minmax(0,1fr));gap:8px'),
        ('padding:8px 10px;display:grid;', 'padding:5px 10px;display:grid;'),
        ('58px 148px minmax(340px,1fr)', '58px 114px minmax(340px,1fr)'),
        ('width:142px;height:142px;', 'width:108px;height:108px;'),
        ('width:136px;height:136px;', 'width:104px;height:104px;'),
        ('width:48px;height:48px;object-fit:contain;', 'width:36px;height:36px;object-fit:contain;'),
        ('font-size:47px;line-height:.92;', 'font-size:41px;line-height:.96;'),
        ('padding:8px 13px 7px;border-radius:11px;', 'padding:6px 11px 5px;border-radius:11px;'),
        ('font-size:31px;line-height:1;font-weight:800;letter-spacing:.7px;', 'font-size:27px;line-height:1;font-weight:800;letter-spacing:.7px;'),
        ('.rowMeta{{margin-top:7px;font-size:30px;', '.rowMeta{{margin-top:4px;font-size:27px;'),
        ('.compareLine{{margin-top:8px;font-size:29px;', '.compareLine{{margin-top:5px;font-size:26px;'),
        ('height:98px;border-radius:14px;padding:6px 8px;', 'height:81px;border-radius:14px;padding:6px 8px;'),
        ('7 + 7 VISIBLE • TOP 5 EACH SIDE EXPLAINED', '10 + 10 VISIBLE • TOP 3 EACH SIDE EXPLAINED'),
        ('TOP 5 EACH SIDE EXPLAINED" not in _disk', 'TOP 3 EACH SIDE EXPLAINED" not in _disk'),
        ('_disk.count(\'class="pressureRow\') != 14', '_disk.count(\'class="pressureRow\') != 20'),
        ('expected 14 visible player rows.', 'expected 20 visible player rows.'),
        ('len(_rendered_ids) != 14 or len(set(_rendered_ids)) != 14',
         'len(_rendered_ids) != 20 or len(set(_rendered_ids)) != 20'),
        ('did not produce 14 unique dynamic players.', 'did not produce 20 unique dynamic players.'),
        ('_disk.count(\'class="pressureRow protect narrated"\') != 5 or _disk.count(\'class="pressureRow attack narrated"\') != 5',
         '_disk.count(\'class="pressureRow protect narrated"\') != 3 or _disk.count(\'class="pressureRow attack narrated"\') != 3'),
        ('expected top five narrated rows on each side.', 'expected top three narrated rows on each side.'),
        ("_disk.count('--focus-for:') != 10", "_disk.count('--focus-for:') != 6"),
        ('expected ten Ryan-derived focus durations.', 'expected six Ryan-derived focus durations.'),
        ('14 unique visible players • 7 protect + 7 attack • top 5 each side narrated',
         '20 unique visible players • 10 protect + 10 attack • top 3 each side narrated'),
        ('<div class="formulaStrip">{_s3e(_formula_text)}</div>',
         '<div class="formulaStrip" style="gap:26px">'
         '<span style="min-width:0;overflow:hidden;text-overflow:ellipsis">{_s3e(_formula_text)}</span>'
         '<span style="max-width:46%;flex:none;overflow:hidden;text-overflow:ellipsis;color:#ffd393">'
         '{_s3e(_s3["elite_transfer_label"])}</span></div>'),
    ])
    for i, s in ((4, a), (9, b)):
        cells[i]["source"] = s.splitlines(keepends=True)
