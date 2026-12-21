"""Remove the legacy Rank Matrix from the Day 2 edition without renaming other scenes."""
from .release_contract import SCENES

MATRIX = "scene_04_top1k_matrix"
MATRIX_TITLE = "RANK GAIN OR LOSS"


def without_rank_matrix(payload):
    cells = payload["cells"]

    def read(i):
        return "".join(cells[i]["source"])

    def write(i, text):
        cells[i]["source"] = text.splitlines(keepends=True)

    def one(s, old, new=""):
        if s.count(old) != 1:
            raise ValueError("Day 2 rank-matrix removal anchor drift: " + old[:70])
        return s.replace(old, new, 1)

    def swaps(i, pairs):
        s = read(i)
        for old, new in pairs:
            s = one(s, old, new)
        write(i, s)

    def cut(s, start, after):
        if s.count(start) != 1 or s.count(after) != 1:
            raise ValueError("Day 2 rank-matrix section anchor drift")
        a, b = s.index(start), s.index(after)
        if b <= a:
            raise ValueError("Day 2 rank-matrix section order changed")
        return s[:a] + s[b:]

    swaps(0, [
        ('SCENE_04_TOP1K_MATRIX = True  # @param {type:"boolean"}\n', ""),
        (f'    "{MATRIX}": SCENE_04_TOP1K_MATRIX,\n', ""),
        (f'    "{MATRIX}": "scene_04_rank_gain_loss.mp4",\n', ""),
        ("all seven remain true 4K", "all six remain true 4K"),
    ])
    a = read(4)
    a = one(a, '    {\n        "num": "03",\n        "title": "RANK GAIN OR LOSS",\n'
            '        "desc": "RANK VOLATILITY • 10 VS 10 PLAY MATRIX",\n'
            '        "trigger_phrase": "rank upside",\n    },\n')
    a = one(a, '"num": "04",\n        "title": "DIFFERENTIALS"', '"num": "03",\n        "title": "DIFFERENTIALS"')
    a = one(a, '"num": "05",\n        "title": "PLAYER TRAPS"', '"num": "04",\n        "title": "PLAYER TRAPS"')
    a = one(a, ", ownership pressure, rank upside, ", ", ownership pressure, ")
    a = one(a, " • RANK GAIN OR LOSS", "")
    a = one(a, "DATA + AUDIO — ALL 7 SCENES", "DATA + AUDIO — SIX ACTIVE SCENES")
    a = cut(a, '# SCENE 4 — FPL VORTEX TOP 1K EO / RANK NAVIGATION MATRIX',
            '# SCENE 5 — DIFFERENTIAL PICKS • TOP 8 • TOP 3 NARRATED')
    a = one(a, f'_s7_s4 = dict(SCENE_DATA.get("{MATRIX}") or {{}})\n')
    a = cut(a, "_s7_rank_rows = ", "_s7_diff = ")
    a = cut(a, "# Honest metric labels. Never display ERI 0", "_s7_exposure_label = ")
    a = cut(a, '    {\n        "title": "VORTEX RANK MATRIX",',
            '    {\n        "title": "RANK ACCELERATOR",')
    a = one(a, "_s7_rank_spoken = _s7_name(_s7_rank, spoken=True)\n")
    a = one(a, '    "recap_5": _s7_phrase_trigger(scene7_narration, "final Gameweek", scene7_duration, 1.8),\n')
    a = one(a, '        {"index": i, "start": float(scene7_triggers[f"recap_{i}"]), "label": scene7_recap_cards[i-1]["title"]}\n'
            '        for i in range(1, 6)\n',
            '        {"index": i, "start": float(scene7_triggers[f"recap_{i}"]), "label": card["title"]}\n'
            '        for i, card in enumerate(scene7_recap_cards, 1)\n')
    a = cut(a, "_full_video_scene_keys = [", "_full_video_narrated_seconds =")
    a = one(a, "_full_video_narrated_seconds =", f"_full_video_scene_keys = {SCENES!r}\n_full_video_narrated_seconds =")
    write(4, a)
    swaps(5, [('    "RANK GAIN OR LOSS",\n', ""), (" • RANK GAIN OR LOSS", "")])

    # Keep cell indexes stable for the other source adapters and QA assertions.
    for i in (11, 12):
        if MATRIX not in read(i):
            raise ValueError(f"Day 2 rank-matrix cell {i} changed unexpectedly")
        write(i, "# Retired: the standalone Rank Matrix is not part of this edition.\n")

    swaps(17, [
        ("if len(recap_cards) != 5:", "if len(recap_cards) != 4:"),
        ("requires exactly five Day 2 recap cards", "requires exactly four Day 2 recap cards"),
        ("grid-template-rows:repeat(5,minmax(0,1fr));gap:13px", "grid-template-rows:repeat(4,minmax(0,1fr));gap:13px"),
        ("_disk.count('class=\"recapCard\"') != 5:", "_disk.count('class=\"recapCard\"') != 4:"),
        ("expected exactly five recap cards", "expected exactly four recap cards"),
    ])
    review = read(19)
    review = one(review, "_render_cell_indices = [6, 8, 10, 12, 14, 16, 18]", "_render_cell_indices = [6, 8, 10, 14, 16, 18]")
    review = cut(review, "_expected_scene_keys = [", "for _idx, _key in zip(")
    review = one(review, "for _idx, _key in zip(", f"_expected_scene_keys = {SCENES!r}\nfor _idx, _key in zip(")
    review = one(review, f'    9: "scene_03_split_screen", 11: "{MATRIX}",', '    9: "scene_03_split_screen",')
    for sequence in ("(5, 7, 9, 11, 13, 15, 17)", "(5, 9, 11, 13, 15, 17)"):
        if sequence in review:
            review = one(review, sequence, sequence.replace("11, ", ""))
    review = one(review, "All seven presentation cells", "All six presentation cells")
    review = one(review, "All seven PNGs", "All six PNGs")
    review = one(review, "Scene 4 remains single-PNG; zero screenshot-frame sequences",
                 "the Rank Matrix is excluded; zero screenshot-frame sequences")
    write(19, review)
    swaps(20, [
        (f"    ('{MATRIX}', 'slide_03_top1k_rank_matrix.png', 'scene_04_rank_gain_loss.mp4'),\n", ""),
        ("ONLY AFTER ALL 7 SCENES", "ONLY AFTER ALL SIX ACTIVE SCENES"),
        ("from the seven verified single-PNG scene files", "from the six verified scene files"),
        ("enable all seven scene toggles", "enable all six active scene toggles"),
        ("    if selected != required:", f"    if tuple(key for key, _, _ in _SCENE_BUILD) != {SCENES!r}:\n"
         "        raise RuntimeError('Day 2 assembly scene order does not match release contract.')\n"
         "    if selected != required:"),
    ])
