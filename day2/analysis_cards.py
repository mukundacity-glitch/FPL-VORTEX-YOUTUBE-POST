"""Measured Day 2 differential and exposure cards for the locked edition."""
from __future__ import annotations


def horizon_values(fixtures, values, weeks):
    """A double counts twice and a blank never pulls in a later round."""
    return [v for fx, v in zip(fixtures, values, strict=True) if fx["gw"] in weeks]


def differential(row, rank, weeks=3):
    """Use the same exposure and horizon as the card. Zero is a valid reading."""
    labels = {"TOP 1K EO": "effective ownership among the top one thousand",
              "TOP 1K OWNERSHIP": "ownership among the top one thousand"}
    exposure = row.get("relevant_eo")
    label = labels.get(row.get("relevant_eo_label"), "overall ownership")
    if exposure is None or label == "overall ownership":
        exposure, label = row["overall_ownership"], "overall ownership"
    minutes = row.get("expected_minutes")
    if minutes is None:
        minutes = row["expected_minutes_raw"]
    horizon = {1: "this Gameweek", 2: "over two Gameweeks", 3: "over three Gameweeks"}[weeks]
    lead = {1: "Our leading differential is", 2: "Second is", 3: "Third is"}[rank]
    purpose = str(row["purpose"]).replace("_", " ").lower()
    verdict = str(row["verdict"]).replace("_", " ").capitalize()
    return (f"{lead} {row['full_name']}, with {float(exposure):.1f} percent {label}. "
            f"We project {float(minutes):.0f} minutes this week and {row['xpts_3gw']:.1f} points "
            f"{horizon}. The case is {purpose}. {verdict}.")


def comparison_player(ranked, warnings):
    """Do not turn the lowest available risk score into a forced approval."""
    shown = {row['id'] for row in warnings}
    others = [row for row in ranked if row['id'] not in shown]
    if not others:
        raise ValueError("Day 2 needs a distinct sixth player for the comparison")
    approved = [r for r in others if r['trap_score'] <= 20 and r['expected_minutes_raw'] >= 60]
    if approved:
        return max(approved, key=lambda r: (r['exposure'], r['xpts_5gw'], r['expected_minutes_raw']))
    fallback = dict(min(others, key=lambda r: (r['trap_score'], -r['exposure'])))
    if fallback['action'] == 'MODEL APPROVES':
        fallback.update(action='MONITOR BEFORE BUY', severity='CHECK MINUTES' if
                        fallback['expected_minutes_raw'] < 60 else 'LOW CONCERN')
    return fallback


def exposure_script(rows, comparison, trap_type, action, weeks):
    """Keep the exact phrase anchors used for all four WordBoundary highlights."""
    first, second, third = rows
    leads = [f"The clearest warning is {first['full_name']}",
             f"{second['full_name']} presents a different trap", f"Then {third['full_name']}"]
    horizon = "one Gameweek" if weeks == 1 else f"{weeks} Gameweeks"
    lines = ["Higher scores mean more exposure risk. The support index runs from zero to a hundred."]
    for lead, row in zip(leads, rows):
        lines.append(f"{lead}. The concern is {trap_type(row)}. "
                     f"We project {row['xpts_5gw']:.1f} points over {horizon}. "
                     f"At a risk score of {row['trap_score']:.1f}, {action(row)}.")
    lines.append(f"The contrast is {comparison['full_name']}. With {comparison['expected_minutes_raw']:.0f} "
                 f"expected minutes this week, the risk score is {comparison['trap_score']:.1f}. "
                 f"{action(comparison).capitalize()}.")
    lines.append("Treat this as a warning system, not an automatic sell list.")
    return " ".join(lines)


def replace_block(text, start, end, replacement):
    if text.count(start) != 1 or text.count(end) != 1 or text.index(end) <= text.index(start):
        raise ValueError(f"Day 2 pinned notebook anchor changed at {start!r}")
    return text[:text.index(start)] + replacement + "\n" + text[text.index(end):]


def analysis_source(source):
    # MY-FPL-DATA's isolated ranking code consumes complete cohorts. Keep the
    # original unrounded risk components for the notebook's tie-breaking logic.
    source = replace_block(source, '_w = S5_MODEL_CONFIG["weights"]', 's5_top_10_diffs = s5_qualified[:10]', '''
from day2.model_risk import differential_ranking, exposure_scores
from day2.analysis_cards import differential, comparison_player, exposure_script, horizon_values
s5_qualified = differential_ranking(s5_qualified)
''')
    source = replace_block(source, 'def _s5_player_narration(row, rank):', '_s5_audio_parts_dir = os.path.join', '''
def _s5_player_narration(row, rank):
    return vx_full_word_narration(differential(row, rank, min(3, len(_s5_horizon_gws))))
''')
    source = replace_block(source, "_w=S6_MODEL_CONFIG['weights']", "    # Primary trap type.", """
_s6_enriched = exposure_scores(_s6_enriched)
for _r in _s6_enriched:
    _pid = _r['id']
    _minutes_risk = _s6_clamp(100 - (.45*_r['start_probability'] + .35*_r['p60_probability'] + .20*(_r['expected_minutes_raw']/90*100)))
    _fixture_risk = 100 - _r['fixture_score']
    _role_risk = 100 - _r['role_support_score']
    _projection_weakness = _s6_gap_norm[_pid]
""")
    source = replace_block(source, '_approved_pool=[r for r in _s6_enriched', '_s6_display_rows.append(_false)', """
s6_false_trap = comparison_player(s6_ranked_traps, s6_top_5_traps)
_s6_display_rows = [dict(r) for r in s6_top_5_traps]
_false = dict(s6_false_trap)
if _false['trap_score'] <= 20 and _false['expected_minutes_raw'] >= 60:
    _false.update(severity='POPULAR PLAYER • MODEL APPROVES', severity_color='#65F0B8',
                  trap_type='SUPPORTED POPULARITY', action='MODEL APPROVES')
""")
    source = replace_block(source, 'scene6_narration=vx_full_word_narration(', "scene6_audio_path=os.path.join", """
scene6_narration = vx_full_word_narration(exposure_script(
    _s6_warning_rows, _false, _s6_spoken_trap_type, _s6_spoken_action, len(_s5_horizon_gws)))
""")
    fixes = [
        ("for _fx in list(_s5_fixture_rows.get(_team_id, []))[:3]:",
         "for _fx in _s5_fixture_rows.get(_team_id, []):\n        if _fx['gw'] not in _s5_horizon_gws[:3]: continue"),
        ("_scores = list(_scores)[:3]",
         "_scores = horizon_values(_s5_fixture_rows.get(_team_id, []), _scores, _s5_horizon_gws[:3])"),
        ("_x3=sum(_base_x*f for f in _factors[:3])",
         "_x3=sum(_base_x*f for f in horizon_values(_s5_fixture_rows.get(int(_r['team_id']), []), _factors, _s5_horizon_gws[:3]))"),
        ("_x5=sum(_base_x*f for f in _factors[:5])", "_x5=sum(_base_x*f for f in _factors)"),
        ("_a5=sum(_abase*f for f in _afactors[:5])", "_a5=sum(_abase*f for f in _afactors)"),
        ("'role':'MODEL_APPROVES',", "'role':_false['action'].replace(' ', '_'),"),
    ]
    for before, after in fixes:
        if source.count(before) != 1:
            raise ValueError(f"Day 2 calculation anchor changed at {before!r}")
        source = source.replace(before, after)
    return source


def exposure_graphics(source):
    changes = [
        ('5 traps + 1 approved popular player', '5 ranked players + 1 comparison'),
        ('<span>MARKET EO</span>', '<span>EXPOSURE</span>'),
        ('<span>MODEL EO</span>', '<span>SUPPORT</span>'),
        ("_s6pct(p.get('model_eo'))", "_s6num(p.get('model_eo'),1)"),
        ('MODEL EO / ', 'SUPPORT / '),
        ('DAY 2 • MODEL EO • EXPOSURE TRAPS', 'DAY 2 • SUPPORT • EXPOSURE TRAPS'),
        ('MODEL EO = SUPPORT INDEX • NOT OBSERVED OWNERSHIP', 'SUPPORT AND RISK SCORES OUT OF 100'),
        ('THE MODEL DOES NOT PUNISH POPULARITY • IT PUNISHES UNSUPPORTED POPULARITY',
         'COMPARE EXPECTED MINUTES AND PROJECTED POINTS BEFORE SELLING'),
        ('const isActive = activeId && pid === activeId;',
         """const isActive = activeId && pid === activeId;
      c.classList.toggle('vx-speaking', Boolean(isActive));
      if (isActive) {{
        const entry = Math.min(1, Math.max(0, (stateTime - active.start) / .36));
        c.style.setProperty('--focus-in', String(1 - (1 - entry) ** 3));
        const phase = (stateTime - active.start) / Math.max(.001, active.end - active.start);
        c.style.setProperty('--focus-progress', String(Math.min(1, Math.max(0, phase))));
      }}"""),
    ]
    for before, after in changes:
        if before not in source:
            raise ValueError(f"Day 2 exposure graphic anchor changed at {before!r}")
        source = source.replace(before, after)
    return source
