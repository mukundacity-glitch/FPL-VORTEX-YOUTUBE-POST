"""Day 2's read-only binding to the actual Day 1 Value Board forecasting math.

No second xPts equation, no unapproved Phase 10/V3 promotion and no Drive cache.
The Day 2 editorial scores are separate from shared forecast quantities.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import json
import os


@dataclass(frozen=True)
class PlayerForecast:
    points: tuple[float, ...]
    minutes_per_fixture: float
    next_fixture_count: int

    @property
    def next_minutes(self):
        return round(self.minutes_per_fixture * self.next_fixture_count, 1)

    def total(self, weeks):
        return round(sum(self.points[:weeks]), 3)


@dataclass(frozen=True)
class Edition:
    weeks: tuple[int, ...]
    ratings: dict
    players: dict


def player_forecast(player, history, fixtures, weeks, ratings):
    # These are the same functions and operation order used by Day 1.
    from vortex.day1_value_live import (
        _model_points, _recent_minutes, _status_factor, _week_ratings, fnum,
    )
    avg = _recent_minutes(player, history)
    scores = []
    count = 0
    for index, week in enumerate(weeks):
        matches = [(fid, rating) for fid, rating in
                   _week_ratings(fixtures, player["team"], week, ratings) if fid is not None]
        if index == 0:
            count = len(matches)
        values = [_model_points(player, rating if rating is not None else 3.0,
                                avg, next_gw=index == 0 and len(matches) == 1)
                  for _, rating in matches]
        score = sum(values)
        if index == 0 and len(values) > 1:
            ep = fnum(player.get("ep_next"), -1.0)
            if ep >= 0:
                score = .75 * score + .25 * ep * _status_factor(player)
        scores.append(round(score, 3))
    return PlayerForecast(tuple(scores), avg * _status_factor(player), count)


def build(bootstrap, fixtures, recent, *, ratings):
    from vortex.day1_value_live import select_next_gw
    from vortex.day1_value_board import gameweek_horizon
    weeks = tuple(gameweek_horizon(select_next_gw(bootstrap["events"])))
    if ratings is None:
        raise ValueError("Day 2 requires the verified FPL-FDR artifact used by Day 1")
    players = {
        p["id"]: player_forecast(p, recent.get(p["id"], []), fixtures, weeks, ratings)
        for p in bootstrap["elements"] if p.get("element_type") in (1, 2, 3, 4)
    }
    return Edition(weeks, ratings, players)


def live(bootstrap, fixtures):
    from vortex import day1_value_live as model
    from vortex.day1_value_board import gameweek_horizon
    from vortex.day1_fdr import load_fixture_ratings
    weeks = tuple(gameweek_horizon(model.select_next_gw(bootstrap["events"])))
    year = min(int(event["deadline_time"][:4]) for event in bootstrap["events"])
    ratings = load_fixture_ratings(f"{year}-{(year + 1) % 100:02d}", fixtures, weeks)
    if ratings is None:
        raise ValueError("Verified FPL-FDR artifact is required")
    prefs = json.loads(Path(model.__file__).with_name("day1_value_picks.json").read_text())
    preferred, options, _ = model._resolve_picks(bootstrap["elements"], prefs)
    recent = model._fetch_recent(bootstrap["elements"], None, preferred.keys() | options.keys())
    return build(bootstrap, fixtures, recent, ratings=ratings)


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
    expected_minutes = _common.minutes_per_fixture
    projection_source = "DAY1_VALUE_BOARD_LIVE"
''')
    block('    expected_points = ep_next if ep_next > 0', '    price = ', '''    expected_points = _common.total(1)
''')
    one('"expected_minutes_raw": expected_minutes,', '"expected_minutes_raw": expected_minutes,\n        "expected_minutes_next_gw": _common.next_minutes,')
    block('    "projection_source": (\n        "DAY 1 PHASE 10/11 XMINS + XPTS"', '    "ranked_14":', '''    "projection_source": "DAY 1 VALUE BOARD LIVE XPTS; MINUTES PER FIXTURE",''')
    block('    _xpts = _s3_float(_day1.get("final_gameweek_xpts"), None)', '    _season_minutes = ', '''    _common = _vx_day2_math.players[_pid]
    _xpts = _common.total(1)
    _xmins = _common.minutes_per_fixture
    _xpts_source = _xmins_source = "DAY1_VALUE_BOARD_LIVE"
''')
    one('_fdr = _s3_int(_fixture.get("fdr"), 3)', '_fdr = float(_fixture["fdr"])')
    one('"expected_minutes_raw": round(_xmins, 3),', '"expected_minutes_raw": round(_xmins, 3),\n        "expected_minutes_next_gw": _common.next_minutes,')
    one('"fdr": int(_fx.get("team_h_difficulty") or 3),', '"fdr": _vx_day2_math.ratings[_fx["id"], _th]["overall_fdr"],')
    one('"fdr": int(_fx.get("team_a_difficulty") or 3),', '"fdr": _vx_day2_math.ratings[_fx["id"], _ta]["overall_fdr"],')
    one('"fdr": int(_fx["fdr"]),', '"fdr": float(_fx["fdr"]),')
    block('    _xpts5 = _s5_num(_day1.get("next_5_xpts"), None)', '    # Relevant-field EO', '''    _xpts5 = _vx_day2_math.players[_pid].total(5)
    _xpts5_source = "DAY1_VALUE_BOARD_LIVE"
''')
    block('    _xpts3 = _s5_num(_day1.get("next_3_xpts"), None)', '    _r["next_3_fixtures"]', '''    _xpts3 = _vx_day2_math.players[_pid].total(3)
    _xpts3_source = "DAY1_VALUE_BOARD_LIVE"
''')
    block("    _x3=_s6_num(_day1.get('next_3_xpts'),None)", '    # Recent minutes / 60-minute probability', '''    _x1 = _vx_day2_math.players[_pid].total(1)
    _x3 = _vx_day2_math.players[_pid].total(3)
    _x5 = _vx_day2_math.players[_pid].total(5)
''')
    block("        _a5=_s6_num(_day1a.get('next_5_xpts'),None)", '        if float(_a5)>_best5:', '''        _a5 = _vx_day2_math.players[int(_a['id'])].total(5)''')
    # Availability exclusion uses the same status function as Day 1.
    one('def _s2_availability(p):\n', 'def _s2_availability(p):\n    from vortex.day1_value_live import _status_factor\n    return _status_factor(p)\n\ndef _s2_legacy_availability(p):\n')
    one('    if _availability <= 0.0 or _status in {"s", "u"}:', '    from vortex.day1_value_live import _status_factor as _vx_status_factor\n    _availability = _vx_status_factor(_p)\n    if _availability <= 0.0 or _status in {"s", "u"}:')
    return source
