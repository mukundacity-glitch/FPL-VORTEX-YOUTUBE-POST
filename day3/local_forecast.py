"""Bind Day 3's notebook to the reviewable local math and FDR style."""
from pathlib import Path
from urllib.parse import unquote, urlsplit

from day3.evidence_pipeline import replace_function


def read_staged_history(source, season_root):
    """Read the required CSV from the restored archive without any network I/O."""
    relative = unquote(urlsplit(source).path).partition("/data/")[2]
    root = Path(season_root).resolve()
    season, separator, name = relative.partition("/")
    target = (root / name).resolve()
    if not separator or season != root.name or target.suffix != ".csv" or not target.is_relative_to(root):
        raise ValueError("Invalid Day 3 historical CSV path")
    return target.read_text(encoding="utf-8")


def patch_local_forecast(cell_index, source):
    if cell_index == 6:
        source = replace_function(source, "_fetch", """
            def _fetch(url: str) -> str:
                from day3.local_forecast import read_staged_history
                return read_staged_history(url, DRIVE_ROOT)
        """)
        return source.replace("Fresh GitHub fetch failed", "The staged archive is incomplete")
    if cell_index == 11:
        source = replace_function(source, "_vx_phase4_wdl_probabilities", """
            def _vx_phase4_wdl_probabilities(lambda_home, lambda_away):
                from day3.forecast_math import project
                odds = project(float(lambda_home), float(lambda_away))
                return tuple(odds[key] for key in (
                    "home_win_probability", "draw_probability", "away_win_probability"))
        """)
        return replace_function(source, "_vx_phase4_closed_form_probabilities", """
            def _vx_phase4_closed_form_probabilities(lambda_home, lambda_away):
                from day3.forecast_math import project
                odds = project(float(lambda_home), float(lambda_away))
                return {key: odds[key] for key in (
                    "home_scores_probability", "away_scores_probability",
                    "home_scores_2plus_probability", "away_scores_2plus_probability",
                    "home_clean_sheet_probability", "away_clean_sheet_probability",
                    "both_teams_score_probability", "over_1_5_goals_probability",
                    "over_2_5_goals_probability")}
        """)
    replacements = {
        12: ("_vx_phase4_clip_fdr", "vx_phase4_attack_fdr",
             "vx_phase4_defence_fdr", "vx_phase4_fdr_colour_band"),
        18: ("_vx_phase10_weighted_mean", "_vx_phase10_expected_floor_poisson",
             "_vx_phase10_prob_ge_poisson", "_vx_phase10_return_stats"),
    }
    for name in replacements.get(cell_index, ()):
        source = replace_function(source, name, f"from day3.forecast_math import {name}")
    return source


# Approved FPL-FDR template tokens from fpl_fdr/style.css. The table retains
# the existing separate attack/defence number and fixture labels.
FDR_COLORS = {
    "1": ("#47df81", "#0b1015"),
    "2": ("#61d9f1", "#0b1015"),
    "3": ("#d8dee9", "#0b1015"),
    "4": ("#da265c", "#ffffff"),
    "5": ("#da265c", "#ffffff"),
    "none": ("#8796a8", "#0b1015"),
}


def patch_fdr_colours(source):
    # Insert within the actual FDR table stylesheet, after its existing rules.
    first = source.find(".metric-card.fdr-1")
    if first < 0:
        raise RuntimeError("Cannot find the Day 3 FDR table stylesheet")
    end = source.index("</style>", first)
    css = [".scale-row .scale4{display:none}"]
    for band, (background, ink) in FDR_COLORS.items():
        css.append(f":is(.metric-card,.avg-cell,.fdr-pill,.scale-box).fdr-{band},.scale{band}"
                   f"{{background:{background}!important;color:{ink}!important}}")
        css.append(f":is(.metric-card,.avg-cell,.fdr-pill).fdr-{band} "
                   f":is(.fixture-name,.metric-number,span)"
                   f"{{color:{ink}!important;text-shadow:none!important}}")
    # The notebook stores this stylesheet inside a Python string literal.
    source = source[:end] + " " + " ".join(css) + " " + source[end:]
    return source.replace("LOW → HIGH", "HARDER → EASIER", 1)
