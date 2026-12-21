"""Bind Day 2 to the verified master player edition and incumbent FDR."""
from dataclasses import dataclass
from math import fsum, isfinite
from .master import load_edition
from .ratings import load_fixture_ratings


def fnum(raw, fallback=0.0):
    try:
        n = float(raw)
        return n if isfinite(n) else fallback
    except (ValueError, TypeError):
        return fallback


def _status_factor(player):
    status = player.get("status")
    if status in {"i", "s", "u", "n"}:
        return 0.0
    chance = player.get("chance_of_playing_next_round")
    if status == "d":
        if chance is None:
            return 0.30
        return max(0.0, min(1.0, fnum(chance) / 100.0))
    return 1.0 if status == "a" else 0.55


@dataclass(frozen=True)
class PlayerForecast:
    points: tuple[float, ...]
    next_minutes: float
    next_fixture_count: int
    start_probability: float
    xg: float
    xa: float

    def total(self, weeks):
        return fsum(self.points[:weeks])


@dataclass(frozen=True)
class Edition:
    weeks: tuple[int, ...]
    ratings: dict
    players: dict


def build(doc, ratings):
    if not ratings:
        raise ValueError("Missing verified local FDR")
    gw = doc["start_gameweek"]
    weeks = tuple(range(gw, min(gw + 5, 39)))
    groups = {}
    for row in doc["tables"]["player_gameweek"]:
        if row["gameweek"] in weeks:
            groups.setdefault(row["player_id"], {})[row["gameweek"]] = row
    players = {}
    for pid, rows in groups.items():
        if any(rows[w]["coverage"] == "pending" for w in weeks):
            continue
        first = rows[gw]
        players[pid] = PlayerForecast(
            tuple(rows[w]["analytical_xpts"] for w in weeks),
            first["expected_minutes"], first["fixture_count"], first["start_any_probability"],
            first["expected_goals"], first["expected_assists"])
    if not players:
        raise ValueError("No complete Day 2 player projections")
    return Edition(weeks, ratings, players)


def live(bootstrap, fixtures):
    gw, = [e["id"] for e in bootstrap["events"] if e.get("is_next")]
    doc = load_edition(bootstrap, fixtures, gw)
    if doc is None:
        raise ValueError("Missing verified master V3 edition")
    return build(doc, load_fixture_ratings(doc["season"], fixtures, range(gw, 39)))


def patch_source(source):
    """Replace the legacy forecast paths in the ephemeral pinned notebook only."""
    def one(before, after):
        nonlocal source
        if source.count(before) != 1:
            raise ValueError("Day 2 shared-math anchor mismatch")
        source = source.replace(before, after, 1)

    def block(start, end, replacement):
        nonlocal source
        if source.count(start) != 1:
            raise ValueError("Day 2 shared-math block mismatch")
        a = source.index(start)
        b = source.index(end, a)
        source = source[:a] + replacement + "\n" + source[b:]

    one('for p in _s2_seeded:', 'for p in _s2_seeded:\n    if int(p["id"]) not in _vx_day2_math.players:\n        continue')
    one('    _pid = _s3_int(_p.get("id"), 0)', '    _pid = _s3_int(_p.get("id"), 0)\n    if _pid not in _vx_day2_math.players:\n        continue')
    one('    start_prob = _s2_clamp(start_prob) * availability', '    start_prob = _vx_day2_math.players[pid].start_probability')
    one('    _start_prob = _s3_float(_s2.get("start_probability_raw"), None) if _s2 else None', '    _start_prob = _common.start_probability')
    one('projected_xg = max(0.0, season_xg90 * (expected_minutes / 90.0) * fixture_mult)', 'projected_xg = _common.xg')
    one('projected_xa = max(0.0, season_xa90 * (expected_minutes / 90.0) * fixture_mult)', 'projected_xa = _common.xa')
    one('_proj_xg = max(0.0, _xg90 * (_xmins / 90.0) * _fixture_mult)', '_proj_xg = _common.xg')
    one('_proj_xa = max(0.0, _xa90 * (_xmins / 90.0) * _fixture_mult)', '_proj_xa = _common.xa')
    # FDR is kept as its actual half-step numeric rating, not rounded to a
    # five-level colour index. The immediate card represents the first fixture.
    one('for fx in _s2_fixtures:', 'for fx in sorted(_s2_fixtures, key=lambda f: (f.get("kickoff_time") or "9999", f["id"])):')
    one('_s2_fixture_map.setdefault(th, {})[gw] = {', '_s2_fixture_map.setdefault(th, {}).setdefault(gw, {')
    one('_s2_fixture_map.setdefault(ta, {})[gw] = {', '_s2_fixture_map.setdefault(ta, {}).setdefault(gw, {')
    one('"fdr": _s2_int(fx.get("team_h_difficulty"), 3),', '"fdr": _vx_day2_math.ratings[fx["id"], th]["overall_fdr"],')
    one('"fdr": _s2_int(fx.get("team_a_difficulty"), 3),', '"fdr": _vx_day2_math.ratings[fx["id"], ta]["overall_fdr"],')
    one('    }\n    _s2_fixture_map.setdefault(ta', '    })\n    _s2_fixture_map.setdefault(ta')
    one('    }\n\n# Fail closed when the live feed', '    })\n\n# Fail closed when the live feed')
    one('next_fdr = _s2_int(next_fixture.get("fdr"), 3)', 'next_fdr = float(next_fixture["fdr"])')
    block('    expected_minutes = _s2_clamp(start_prob * m_start', '    outcomes = ', '''    _common = _vx_day2_math.players[pid]
    expected_minutes = _common.next_minutes
    projection_source = "CANONICAL_MASTER_V3"
''')
    block('    expected_points = ep_next if ep_next > 0', '    price = ', '''    expected_points = _common.total(1)
''')
    one('"expected_minutes_raw": expected_minutes,', '"expected_minutes_raw": expected_minutes,\n        "expected_minutes_next_gw": _common.next_minutes,')
    block('    "projection_source": (\n        "DAY 1 PHASE 10/11 XMINS + XPTS"', '    "ranked_14":', '''    "projection_source": "VERIFIED MASTER V3 XPTS AND GAMEWEEK MINUTES",''')
    block('    _xpts = _s3_float(_day1.get("final_gameweek_xpts"), None)', '    _season_minutes = ', '''    _common = _vx_day2_math.players[_pid]
    _xpts = _common.total(1)
    _xmins = _common.next_minutes
    _xpts_source = _xmins_source = "CANONICAL_MASTER_V3"
''')
    one('_fdr = _s3_int(_fixture.get("fdr"), 3)', '_fdr = float(_fixture["fdr"])')
    one('"expected_minutes_raw": round(_xmins, 3),', '"expected_minutes_raw": round(_xmins, 3),\n        "expected_minutes_next_gw": _common.next_minutes,')
    one('"fdr": int(_fx.get("team_h_difficulty") or 3),', '"fdr": _vx_day2_math.ratings[_fx["id"], _th]["overall_fdr"],')
    one('"fdr": int(_fx.get("team_a_difficulty") or 3),', '"fdr": _vx_day2_math.ratings[_fx["id"], _ta]["overall_fdr"],')
    one('"fdr": int(_fx["fdr"]),', '"fdr": float(_fx["fdr"]),')
    block('    _xpts5 = _s5_num(_day1.get("next_5_xpts"), None)', '    # Relevant-field EO', '''    _xpts5 = _vx_day2_math.players[_pid].total(5)
    _xpts5_source = "CANONICAL_MASTER_V3"
''')
    block('    _xpts3 = _s5_num(_day1.get("next_3_xpts"), None)', '    _r["next_3_fixtures"]', '''    _xpts3 = _vx_day2_math.players[_pid].total(3)
    _xpts3_source = "CANONICAL_MASTER_V3"
''')
    block("    _x3=_s6_num(_day1.get('next_3_xpts'),None)", '    # Recent minutes / 60-minute probability', '''    _x1 = _vx_day2_math.players[_pid].total(1)
    _x3 = _vx_day2_math.players[_pid].total(3)
    _x5 = _vx_day2_math.players[_pid].total(5)
''')
    block("        _a5=_s6_num(_day1a.get('next_5_xpts'),None)", '        if float(_a5)>_best5:', '''        _a5 = _vx_day2_math.players[int(_a['id'])].total(5)''')
    # Availability exclusion uses the same status function as Day 1.
    one('def _s2_availability(p):\n', 'def _s2_availability(p):\n    from day2.math_alignment import _status_factor\n    return _status_factor(p)\n\ndef _s2_legacy_availability(p):\n')
    one('    if _availability <= 0.0 or _status in {"s", "u"}:', '    from day2.math_alignment import _status_factor as _vx_status_factor\n    _availability = _vx_status_factor(_p)\n    if _availability <= 0.0 or _status in {"s", "u"}:')
    one('    _xmins = _s3_clamp(_xmins, 0.0, 90.0)', '    _xmins = _common.next_minutes')
    one('if not (0 <= row["expected_minutes_raw"] <= 90):',
        'if not (0 <= row["expected_minutes_raw"] <= 90 * _vx_day2_math.players[row["id"]].next_fixture_count):')
    one('0 <= r["expected_minutes"] <= 90 for r in _s3_all_selected',
        '0 <= r["expected_minutes"] <= 90 * _vx_day2_math.players[r["id"]].next_fixture_count for r in _s3_all_selected')
    return source
