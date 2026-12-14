"""Strict right-hand recommendations for Day 2 Ownership Pressure only."""
from concurrent.futures import ThreadPoolExecutor
from math import isfinite


def _number(value):
    if isinstance(value, bool):
        return None
    try:
        value = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return value if isfinite(value) else None


def _week(data):
    if not isinstance(data, dict) or not isinstance(data.get("elements"), list) or not data["elements"]:
        raise ValueError("Missing official weekly minutes")
    result = {}
    for entry in data["elements"]:
        pid, stats = entry["id"], entry["stats"]
        if type(pid) is not int or pid in result:
            raise ValueError("Invalid weekly player identity")
        result[pid] = tuple(stats.get(k) for k in ("minutes", "starts", "defensive_contribution"))
    return result


def select(rows, *, safe_eo, eo_by_id, protected_ids, events, target, fetch):
    if not safe_eo or not eo_by_id:
        return [], "VERIFIED TOP 1K EO UNAVAILABLE"
    in_range = []
    for row in rows:
        pid = row["id"]
        eo = _number(eo_by_id.get(pid, {}).get("eo_top_1k"))
        start = _number(row.get("start_probability"))
        fdr = _number(row.get("fixture_fdr"))
        points = _number(row.get("expected_points"))
        if (pid not in protected_ids and eo is not None and 5 <= eo <= 7
                and start is not None and 80 <= start <= 100
                and str(row.get("availability_status")).upper() == "A"
                and row.get("availability_pct") == 100
                and fdr is not None and 1 <= fdr <= 5 and points is not None and points > 0):
            in_range.append((row, eo, fdr, points))
    if not in_range:
        return [], "NO QUALIFIERS · EXACT EO + AVAILABILITY"

    weeks = sorted(e["id"] for e in events if type(e.get("id")) is int and 0 < e["id"] < target
                   and e.get("finished") is True and e.get("data_checked") is True)
    if not weeks or weeks != list(range(1, weeks[-1] + 1)):
        return [], "COMPLETED-GAMEWEEK HISTORY UNAVAILABLE"
    try:
        with ThreadPoolExecutor(max_workers=4) as pool:
            history = list(pool.map(lambda gw: _week(fetch(gw)), weeks))
    except (OSError, ValueError, KeyError, TypeError):
        return [], "OFFICIAL MINUTES OR STARTS UNAVAILABLE"

    ranked = []
    for row, eo, fdr, points in in_range:
        records = [week.get(row["id"]) for week in history]
        valid = [(0, 0, 0) if entry is None else entry for entry in records]
        if any(type(m) is not int or m < 0 or type(s) is not int or s < 0 for m, s, _ in valid):
            continue
        total = sum(m for m, _, _ in valid)
        starts = [s > 0 for _, s, _ in valid]
        # A blank or a week before a player's arrival counts zero; a double does
        # not grant two starts toward the gameweek-based qualification threshold.
        if total < 75 * len(weeks) or 100 * sum(starts) < 85 * len(weeks):
            continue
        recent = starts[-5:]
        if 5 * sum(recent) < 4 * len(recent):
            continue
        dc = [d for _, _, d in valid]
        defense = 90 * sum(dc) / total if all(type(d) is int and d >= 0 for d in dc) else None
        attack = sum(_number(row.get(k)) or 0.0 for k in ("projected_xg", "projected_xa"))
        edge = points * (1 - eo / 100)
        ranked.append(dict(row, exposure=eo, ownership_edge=None,
                           fixture_fdr=fdr, historical_avg_minutes=total / len(weeks),
                           historical_starts=sum(starts), completed_weeks=len(weeks),
                           defense_per90=defense, attack_xgi=attack, differential_edge=edge,
                           classification="RANK ATTACK"))
    # V3 xPts already prices fixture, starts, attacking and defensive returns.
    # Within comparable half-point leverage bands, prefer easier canonical FDR,
    # then the established attacking forecast and observed defensive workload.
    ranked.sort(key=lambda r: (-int(r["differential_edge"] * 2), r["fixture_fdr"],
                               -r["attack_xgi"], -(r["defense_per90"] or 0),
                               -r["differential_edge"], -r["historical_avg_minutes"], r["id"]))
    return ranked[:7], "TOP 1K EO · 5–7% · 75+ MIN"


def spoken(rows, status):
    if not rows:
        sentence = ("Verified Top one thousand effective ownership is unavailable for this gameweek."
                    if status.startswith("VERIFIED") else
                    "No players can be verified against all the effective ownership and minutes rules.")
        return sentence + (" So there is no attack recommendation this week. Overall ownership "
                           "does not include captaincy, and it is not a substitute for effective ownership. "), []
    sentences, triggers = [], []
    for rank, row in enumerate(rows[:5], 1):
        anchor = f"Attack pick {('one', 'two', 'three', 'four', 'five')[rank - 1]} is {row['full_name']}"
        why = (f"{row['exposure']:.2f} percent effective ownership, "
               f"{row['historical_avg_minutes']:.0f} minutes per completed gameweek, "
               f"and {row['historical_starts']} starts across {row['completed_weeks']} gameweeks. "
               f"The fixture rating is {row['fixture_fdr']:g} out of five, "
               f"with {row['expected_points']:.2f} projected points.")
        defense = row["defense_per90"]
        why += f" The model projects {row['attack_xgi']:.2f} expected goal involvements."
        if row.get("pos") in {"DEF", "MID"} and defense is not None:
            why += f" He averages {defense:.1f} defensive actions per ninety minutes."
        sentences.append(f"{anchor}. {why}")
        triggers.append(anchor)
    return " ".join(sentences) + " ", triggers


def patch_cells(payload):
    """Keep the incumbent analytical tables and left panel untouched."""
    cells = payload["cells"]

    def source(i):
        return "".join(cells[i]["source"])

    def one(s, old, new):
        if s.count(old) != 1:
            raise ValueError("Day 2 Ownership Pressure anchor drift: " + old[:55])
        return s.replace(old, new, 1)

    a = source(4)
    a = one(a, '_s3_a1, _s3_a2, _s3_a3, _s3_a4, _s3_a5 = _s3_narrated_low[:5]', '''from day2.ownership_attack import select as _vx_attack_select, spoken as _vx_attack_spoken
from day2.shared import get_json as _vx_attack_fetch
from day2.elite_transfers import latest as _vx_elite_latest, copy as _vx_elite_copy
_vx_elite_packet = (_vx_elite_latest(_day2_frozen("bootstrap"))
                    if SCENE_SELECTION.get("scene_03_split_screen", False) else {"state": "NOT SELECTED"})
_vx_elite_label, _vx_elite_speech = _vx_elite_copy(_vx_elite_packet)
_vx_attack_rows, _vx_attack_status = _vx_attack_select(
    _s3_rows, safe_eo=_s3_day1_eo_safe, eo_by_id=_s3_day1_eo_by_id,
    protected_ids=_s3_high_ids, events=events, target=int(target_gw),
    fetch=lambda gw: _vx_attack_fetch(f"{API_BASE}/event/{gw}/live/"),
)
_vx_attack_speech, _vx_attack_phrases = _vx_attack_spoken(_vx_attack_rows, _vx_attack_status)
_vx_attack_narrated = _vx_attack_rows[:5]
print("[DAY 2] Ownership Pressure right-side selection:", _vx_attack_status,
      [(r["name"], r["exposure"], r["historical_avg_minutes"], r["fixture_fdr"]) for r in _vx_attack_rows])''')
    start = a.index("_s3_attack1_tradeoff = ")
    end = a.index("scene3_narration =", start)
    a = a[:start] + a[end:]
    start = a.index('    + f"On the attack side,')
    end = a.index('    + "Start with projected points,', start)
    a = a[:start] + '    + _vx_attack_speech\n    + _vx_elite_speech\n\n' + a[end:]
    a = one(a, "SCENE3_MIN_SECONDS = 60.0",
            "SCENE3_MIN_SECONDS = 60.0 if len(_vx_attack_narrated) == 5 else 20.0")
    start = a.index("_s3_attack_trigger_phrases = [")
    end = a.index("for _item, _phrase in zip(_s3_narrated_high", start)
    a = a[:start] + '''_s3_attack_trigger_phrases = [
    vx_full_word_narration(p, context="Scene 3 verified attack")
    for p in _vx_attack_phrases
]

''' + a[end:]
    a = one(a, 'zip(_s3_narrated_low, _s3_attack_trigger_phrases)',
            'zip(_vx_attack_narrated, _s3_attack_trigger_phrases)')
    a = one(a, 'for r in (_s3_narrated_high + _s3_narrated_low)\n]',
            'for r in (_s3_narrated_high + _vx_attack_narrated)\n]')
    a = one(a, 'for row in (_s3_narrated_high + _s3_narrated_low)\n}',
            'for row in (_s3_narrated_high + _vx_attack_narrated)\n}')
    a = one(a, '    "display_low_7": _s3_display_low,',
            '    "display_low_7": _s3_display_low,\n    "verified_attack_rows": _vx_attack_rows,\n    "verified_attack_status": _vx_attack_status,\n    "elite_transfer_label": _vx_elite_label,\n    "elite_transfer": _vx_elite_packet,')
    a = one(a, '(_s3_display_high + _s3_display_low)],',
            '(_s3_display_high + _vx_attack_rows)],')
    a = one(a, '(_s3_narrated_high + _s3_narrated_low)],',
            '(_s3_narrated_high + _vx_attack_narrated)],')

    b = source(9)
    b = one(b, '_s3_low = list(_s3.get("display_low_7") or list(_s3.get("low_players") or [])[:7])',
            '_s3_low = list(_s3["verified_attack_rows"])\n_attack_status = _s3["verified_attack_status"]\n'
            '_s3_visible_count = 7 + len(_s3_low)\n_s3_attack_spoken_count = min(5, len(_s3_low))')
    b = one(b, 'len(_s3_low) != 7', 'not 0 <= len(_s3_low) <= 7')
    b = one(b, 'exactly 7 + 7 visible players', 'seven protect rows and at most seven attack rows')
    b = one(b, 'len(set(_high_ids + _low_ids)) != 14',
            'len(set(_high_ids + _low_ids)) != _s3_visible_count')
    b = one(b, 'expected 14 unique visible player IDs', 'expected unique visible player IDs')
    i = b.index('        impact_label = "ΔXPTS"')
    j = b.index('\n    edge_html', i)
    b = b[:i] + '''        impact_label = "UPCOMING VORTEX FDR"
        impact_value = f"{p['fixture_fdr']:g}/5"
        compare = f"{p['historical_avg_minutes']:.0f} AVG MIN • {p['historical_starts']}/{p['completed_weeks']} GW STARTS"
''' + b[j:]
    b = one(b, '_s3e(_exposure_metric_label)}', "_s3e(_exposure_metric_label if protect else 'TOP 1K EO')}")
    b = one(b, '{exposure:.1f}%', "{exposure:.{1 if protect else 2}f}%")
    b = one(b, 'LOW EXPOSURE + XMINS / XPTS PASS', '{_s3e(_attack_status)}')
    b = one(b, 'ATTACK VALUE = XPTS × (1 − FIELD EXPOSURE) × MINUTES SECURITY',
            'ATTACK: XPTS × (1 − EO), THEN UPCOMING FDR')
    b = one(b, '<div class="formulaStrip">{_s3e(_formula_text)}</div>',
            '<div class="formulaStrip" style="gap:26px">'
            '<span style="min-width:0;overflow:hidden;text-overflow:ellipsis">{_s3e(_formula_text)}</span>'
            '<span style="max-width:46%;flex:none;overflow:hidden;text-overflow:ellipsis;color:#ffd393">'
            '{_s3e(_s3["elite_transfer_label"])}</span></div>')
    b = one(b, '7 + 7 VISIBLE • TOP 5 EACH SIDE EXPLAINED',
            '7 + {len(_s3_low)} VISIBLE • TOP PICKS EXPLAINED')
    b = one(b, '_disk.count(\'class="pressureRow\') != 14',
            '_disk.count(\'class="pressureRow\') != _s3_visible_count')
    b = one(b, 'expected 14 visible player rows.', 'visible player count does not match selection.')
    b = one(b, 'TOP 5 EACH SIDE EXPLAINED', 'TOP PICKS EXPLAINED')
    b = one(b, 'len(_rendered_ids) != 14 or len(set(_rendered_ids)) != 14',
            'len(_rendered_ids) != _s3_visible_count or len(set(_rendered_ids)) != _s3_visible_count')
    b = one(b, "'class=\"pressureRow attack narrated\"') != 5",
            "'class=\"pressureRow attack narrated\"') != _s3_attack_spoken_count")
    b = one(b, 'expected top five narrated rows on each side.', 'narrated rows do not match selection.')
    b = one(b, "_disk.count('--focus-for:') != 10",
            "_disk.count('--focus-for:') != 5 + _s3_attack_spoken_count")
    b = one(b, 'expected ten Ryan-derived focus durations.', 'Ryan-derived focus count does not match selection.')
    b = one(b, 'print("✅ Dynamic-data audit: 14 unique visible players • 7 protect + 7 attack • top 5 each side narrated")',
            'print(f"✅ Dynamic-data audit: {_s3_visible_count} unique player rows with verified right-side selection")')
    for i, s in ((4, a), (9, b)):
        cells[i]["source"] = s.splitlines(keepends=True)
