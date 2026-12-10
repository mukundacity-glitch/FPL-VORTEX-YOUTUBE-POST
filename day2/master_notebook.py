"""Replace only prediction blocks in the pinned Day 2 notebook.
Keep all presentation, narration, official history and editorial rankings.
"""
import re


def cut(source, start, end, body):
    if source.count(start) != 1:
        raise ValueError("Master cutover start anchor changed: " + start[:100])
    a = source.index(start)
    b = source.index(end, a + len(start))
    return source[:a] + body + "\n" + source[b:]


def once(source, old, new):
    if source.count(old) != 1:
        raise ValueError("Master cutover anchor changed: " + old[:100])
    return source.replace(old, new, 1)


def patch_audio(source):
    # No previous Day 1 output folders or stale forecast releases.
    source = cut(source, "# Reuse the exact Day 1 Phase-10/11 player forecasts",
                 "def _s2_float", """# Fresh current-run master predictions, not a Day 1 output cache.
from day2.master_forecasts import fixture_score as _master_fixture_score
from day2.shared import master_input as _day2_master_input
_master = _day2_master_input()
_master_pool = _master["players"]
if int(_master["metadata"]["start_gameweek"]) != int(target_gw):
    raise ValueError("Master forecast gameweek mismatch")
_s2_day1_current = True
_s2_day1_pool_by_id = _master_pool
_s2_day1_eo_safe = False
_s2_day1_eo_by_id = {}
_s2_day1_selected_root = "MY-FPL-DATA"
S2_MODEL_CONFIG["model_version"] = "MY-FPL-DATA-EXPECTED-MINUTES"
""")
    source = cut(source, "def _s2_availability(p):", "_s2_eligible = []", """def _s2_availability(p):
    return _master_pool.get(int(p["id"]), {}).get("availability_probability", 0.0)

def _s2_seed_key(p):
    return (_master_pool[int(p["id"])]["analytical_xpts"],
            _master_pool[int(p["id"])]["expected_minutes"])
""")
    # Keep recent observed usage history; do not fit a competing predictor.
    source = cut(source, "    hist = list(_s2_history.get(pid, []))",
                 "    price = _s2_float(p.get(\"now_cost\")", """    hist = list(_s2_history.get(pid, []))
    recent = hist[-S2_MODEL_CONFIG["recent_window"]:]
    _m = _master_pool[pid]
    availability = _m["availability_probability"]
    team_id = _s2_int(p.get("team"))
    pos_id = _s2_int(p.get("element_type"))
    next_fixture = _s2_fixture_map.get(team_id, {}).get(int(target_gw))
    if not next_fixture:
        continue
    next_fdr = _s2_int(next_fixture["fdr"])
    fixture_quality = _s2_clamp(1.0 - ((next_fdr - 1.0) / 4.0))
    start_prob = _m["start_probability"]
    bench_prob = _m["appearance_probability"] - start_prob
    no_app_prob = 1.0 - _m["appearance_probability"]
    expected_minutes = _m["expected_minutes"]
    expected_points = _m["analytical_xpts"]
    projection_source = "MY-FPL-DATA"
""")
    source = cut(source, "    # Modelled next-fixture xG/xA",
                 "    team_obj = _s2_teams.get(team_id, {})", """    projected_xg = _m["expected_goals"] + _m["expected_penalty_goals"] if "expected_goals" not in _m else _m["expected_goals"]
    projected_xa = _m["expected_assists"]
    confidence = _m["player_model_confidence"]
    risk_score = (1.0 - start_prob) * 100.0
    risk_label, risk_color = _s2_colour_for_risk(risk_score)
""".replace('projected_xg = _m["expected_goals"] + _m["expected_penalty_goals"] if "expected_goals" not in _m else _m["expected_goals"]','projected_xg = _m["expected_goals"]'))
    source = once(source, '        "goal_involvement_probability": round(gi_probability),\n', "")
    source = cut(source, '        "minutes_low": round(minutes_low),', '        "risk_score":', '''        "sixty_minute_probability": round(_m["sixty_minute_probability"] * 100),''')
    source = once(source, '        "components": {k: round(v, 4) for k, v in components.items()},\n', "")
    source = cut(source, '    "projection_source": (\n', '    "ranked_14":', '    "projection_source": "MY-FPL-DATA",')
    source = cut(source, "# DAY 1 OUTPUT DISCOVERY", "def _s3_index_records", """# Current-run master projections. No cached squad or elite ownership claim.
_s3_day1_current = True
_s3_day1_eo_safe = False
_s3_day1_source_files = []
_s3_day1_selected_root = "MY-FPL-DATA"
_s3_day1_eo = _s3_pd.DataFrame()
_s3_day1_pool = _s3_pd.DataFrame(list(_master_pool.values()))
_s3_transfer_routes = {}
""")
    source = cut(source, '    _xpts = _s3_float(_day1.get("final_gameweek_xpts"), None)',
                 "    _overall_ownership =", """    _m = _master_pool[_pid]
    _xpts = _m["analytical_xpts"]
    _xmins = _m["expected_minutes"]
    _start_prob = _m["start_probability"]
    _confidence = _m["player_model_confidence"] * 100.0
    _xpts_source = _xmins_source = "MY-FPL-DATA"
""")
    source = cut(source, "    _minutes_den = max(1.0, _season_minutes)",
                 "    _code = _s3_int", """    _proj_xg = _m["expected_goals"]
    _proj_xa = _m["expected_assists"]
""")
    source = once(source, '    _day1 = _s3_day1_pool_by_id.get(_pid, {}) if _s3_day1_current else {}\n    _s2 = _s3_s2_by_id.get(_pid, {})',
                  '    if _pid not in _master_pool:\n        continue')
    source = once(source, '        "expected_points": round(max(0.0, _xpts), 2),', '        "expected_points": round(_xpts, 2),')
    source = once(source, '    "expected_points": {"result": "PASS" if all(r["expected_points"] >= 0 for r in _s3_all_selected) else "FAIL"},',
                  '    "expected_points": {"result": "PASS" if all(_s2_math.isfinite(r["expected_points"]) for r in _s3_all_selected) else "FAIL"},')
    source = source.replace("Day 1 Phase 10/11 -> Day 2 xMins -> live usage fallback", "MY-FPL-DATA").replace("Day 1 Phase 10/11 -> Day 2 model -> FPL ep_next", "MY-FPL-DATA")
    # Read positional FDR directly, rather than mixing official strength with FDR.
    source = once(source, '"gw": int(_gw), "opp": _ta, "ha": "H", "fdr": int(_fx.get("team_h_difficulty") or 3),',
                  '"gw": int(_gw), "opp": _ta, "ha": "H", "fdr": int(_fx["team_h_difficulty"]), "attack_fdr": _fx["master_attack_fdr_h"], "defence_fdr": _fx["master_defence_fdr_h"],')
    source = once(source, '"gw": int(_gw), "opp": _th, "ha": "A", "fdr": int(_fx.get("team_a_difficulty") or 3),',
                  '"gw": int(_gw), "opp": _th, "ha": "A", "fdr": int(_fx["team_a_difficulty"]), "attack_fdr": _fx["master_attack_fdr_a"], "defence_fdr": _fx["master_defence_fdr_a"],')
    source = cut(source, "# Venue-aware opponent strength ranges",
                 "# Build a coarse hard-filter pool first.", """def _s5_fixture_score_for_player(row):
    return _master_fixture_score(row, _s5_fixture_rows, _s5_team_by_id, _s5_clamp)

""")
    source = cut(source, "    # Prefer the exact Day-1 five-GW player projection", "    # Relevant-field EO", """    _xpts5 = _master_pool[_pid]["next_5_xpts"]
    _xpts5_source = "MY-FPL-DATA FIVE-GW XPTS"
""")
    source = cut(source, '    _xpts3 = _s5_num(_day1.get("next_3_xpts"), None)', '    _r["next_3_fixtures"]', """    _xpts3 = _master_pool[_pid]["next_3_xpts"]
    _xpts3_source = "MY-FPL-DATA THREE-GW XPTS"

""")
    source = cut(source, "    # 1GW / 3GW / 5GW xPts.", "    # Recent minutes / 60-minute probability", """    _x1 = _master_pool[_pid]["analytical_xpts"]
    _x3 = _master_pool[_pid]["next_3_xpts"]
    _x5 = _master_pool[_pid]["next_5_xpts"]
    _fixture_score,_fixture_scores,_fixture_labels = _s5_fixture_score_for_player(_r)
""")
    source = cut(source, "    _p60=100.0*", "    _recent_avg=", '    _p60 = 100.0 * _master_pool[_pid]["sixty_minute_probability"]')
    source = cut(source, "    # Projection layers for disagreement.", "    _r.update({", "")
    source = once(source, "'xgi90':round(_xgi90,3),'form_projection':round(_form_x,2),", "'xgi90':round(_xgi90,3),")
    source = once(source, "        'projection_disagreement_raw':round(_disagreement_raw,2),'projection_layers':[round(v,2) for v in _layers],\n", "")
    source = cut(source, "        _day1a=_s3_day1_pool_by_id", "        if float(_a5)>_best5:", '        _a5 = _master_pool[int(_a["id"])]["next_5_xpts"]')
    source = once(source, '        "model_disagreement": 0.05,', "")
    source = once(source, "        \"projection_weakness\": 0.25,", '        "projection_weakness": 0.30,')
    source = once(source, "_s6_disagree_norm=_s6_norm_map(_s6_enriched,'projection_disagreement_raw',positive_only=True)\n", "")
    source = once(source, "    _disagree=_s6_disagree_norm[_pid]\n", "")
    source = once(source, "_w['role_risk']*_role_risk+\n        _w['model_disagreement']*_disagree", "_w['role_risk']*_role_risk")
    source = once(source, "'role_risk_score':round(_role_risk,1),'model_disagreement_score':round(_disagree,1),", "'role_risk_score':round(_role_risk,1),")
    # Retain the original 7-scene rendering path. No legacy forecast fallback.
    if any(x in source for x in ("FPL_EP_NEXT", "DAY2_LIVE_USAGE_MODEL", "LIVE_USAGE_FALLBACK", "LIVE FIVE-GW FIXTURE-ADJUSTED XPTS", "LIVE THREE-GW FIXTURE-ADJUSTED XPTS", "phase11_player_decision_pool.json")):
        raise ValueError("Legacy forecast source remains in Day 2 audio cell")
    return source


def patch_minutes_card(source):
    source = cut(source, '    low = max(0, min(90, int(round(_s2_num(player.get("minutes_low"))))))',
                 '    fdr = max(', '    p60 = int(player["sixty_minute_probability"])')
    return once(source, '<span>MINUTES<br>RANGE</span><strong>{low}-{high}</strong>', '<span>60-MINUTE<br>PROBABILITY</span><strong>{p60}%</strong>')
