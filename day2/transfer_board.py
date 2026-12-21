"""Day 2 final transfer decisions, using the frozen FPL data and canonical forecasts."""
import ast
from math import isfinite
from .ownership_attack import CATEGORIES, _fixtures, render

SCENE = "scene_06_traps_blueprint"  # Keep the pinned assembly's internal slot.
LABELS = {"BUY": "MODEL-BACKED TARGETS", "SELL": "REVIEW OWNED RISKS", "HOLD": "RETAIN STRONG ASSETS"}


def build(bootstrap, market, edition, target):
    if not edition.weeks or edition.weeks[0] != target:
        raise ValueError("Day 2 transfer board forecast gameweek mismatch")
    candidates = []
    for p in bootstrap["elements"]:
        pid = p["id"]
        f = edition.players.get(pid)
        row = market["directory"].get(pid)
        if f is None or row is None or row["price"] is None or row["xpts"] is None:
            continue
        try:
            own = float(p["selected_by_percent"])
            minutes = float(f.next_minutes)
            xpts = float(f.total(1))
            x3 = float(f.total(3))
        except (KeyError, ValueError, TypeError):
            continue
        if not all(isfinite(n) and n >= 0 for n in (own, minutes, xpts, x3)) or own > 100:
            continue
        games = f.next_fixture_count
        if games < 0 or games != len(row["fixtures"]):
            continue
        available = p.get("status") == "a" and p.get("chance_of_playing_next_round") in (None, 100)
        safe = available and games > 0 and minutes / games >= 65
        owned = own >= 5
        candidates.append(dict(row, xpts=xpts, minutes=minutes, x3=x3, ownership=own,
                               safe=safe, owned=owned, available=available,
                               games=games, signal=f"{minutes:.0f} MIN"))
    groups = {}
    used = set()

    def choose(key, eligible, rank):
        rows = sorted((p for p in candidates if p["id"] not in used and eligible(p)), key=rank)[:3]
        used.update(p["id"] for p in rows)
        groups[key] = [dict(p, feature_group=key) for p in rows]

    choose("SELL", lambda p: p["owned"] and (not p["available"] or not p["games"]
           or p["minutes"] / p["games"] < 45 or p["x3"] < 5),
           lambda p: (p["available"], p["x3"], p["minutes"], -p["ownership"], p["id"]))
    choose("HOLD", lambda p: p["owned"] and p["safe"] and p["xpts"] >= 3,
           lambda p: (-p["ownership"], -p["x3"], p["id"]))
    choose("BUY", lambda p: p["safe"] and p["xpts"] >= 3.5,
           lambda p: (-p["x3"], -p["xpts"], -p["minutes"], p["id"]))
    return dict(gw=target, actions=groups,
                action_status={k: LABELS[k] if groups[k] else "NO QUALIFYING VERIFIED PICKS" for k in CATEGORIES},
                featured=[p for k in CATEGORIES for p in groups[k]], protect=[], strict=[],
                eo_status="", exposure_label="", footer="CHECK SQUAD FIT, FREE TRANSFERS AND DEADLINE NEWS")


def narrate(board):
    parts = [f"Let's make the Gameweek {board['gw']} transfer decision simpler. "
             "Who improves your eleven, who's worth keeping, and where might you need a replacement?"]
    anchors = []
    for action in CATEGORIES:
        if not board["actions"][action]:
            parts.append(f"The verified data didn't flag anyone for {action.lower()} in this section.")
        for row in board["actions"][action]:
            anchor = f"{action.capitalize()} watch: {row['full_name']}"
            anchors.append(anchor)
            if action == "BUY":
                reason = (f"The model has him at {row['x3']:.1f} points over the next three Gameweeks. "
                          f"That's worth a look if he improves your starting eleven.")
            elif action == "HOLD":
                reason = (f"At {row['minutes']:.0f} expected minutes and {row['xpts']:.1f} projected points "
                          "this week, I'd keep the transfer for a bigger problem.")
            elif not row["games"]:
                reason = "There's no scheduled fixture this week. Check your bench before spending a transfer."
            elif not row["available"]:
                reason = "Availability is the concern. Wait for team news rather than selling on the projection alone."
            else:
                reason = (f"The model has him at {row['minutes']:.0f} minutes this week and "
                          f"{row['x3']:.1f} points over the next three Gameweeks. "
                          "I'd move only if the replacement improves your eleven.")
            fixture = _fixtures(row, voice=True).capitalize() + ". " if row["games"] else ""
            parts.append(f"{anchor}. {fixture}{reason}")
    parts.append("One rule before you confirm: check team news, then ask whether the move is worth the transfer.")
    return " ".join(parts), anchors


def render_board(board, cues, duration, visual, header, footer, base_css):
    return render(board, cues, duration, visual, header, footer, base_css, transfer_only=True)


def _record_assignment(source, name):
    matches = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if (isinstance(target, ast.Subscript) and isinstance(target.value, ast.Name)
                        and target.value.id == "SCENE_DATA" and isinstance(target.slice, ast.Constant)
                        and target.slice.value == name):
                    matches.append(node)
    if len(matches) != 1 or matches[0].col_offset != 0:
        raise ValueError("Day 2 final scene record anchor changed")
    return matches[0]


def _slide_name(source, suffix):
    names = {n.value for n in ast.walk(ast.parse(source)) if isinstance(n, ast.Constant)
             and isinstance(n.value, str) and n.value.startswith("slide_") and n.value.endswith(suffix)
             and "/" not in n.value and "\\n" not in n.value}
    if len(names) != 1:
        raise ValueError("Day 2 final scene output path changed: " + suffix)
    return names.pop()


def patch_cells(payload):
    cells = payload["cells"]
    source = "".join(cells[4]["source"])
    node = _record_assignment(source, SCENE)
    # Preserve legacy numeric/recap inputs, but replace the active audio,
    # cue timeline and presentation for the last analytical scene.
    lines = source.splitlines(keepends=True)
    insert = """
from day2.transfer_board import build as _vx_tb_build, narrate as _vx_tb_voice
_vx_tb_board = _vx_tb_build(_vx_mkt_boot, _vx_mkt, _vx_day2_math, int(target_gw))
_vx_tb_script, _vx_tb_anchors = _vx_tb_voice(_vx_tb_board)
scene6_narration = vx_full_word_narration(_vx_tb_script, context="Scene 6 transfer decisions")
scene6_audio_path = os.path.join(AUDIO_DIR, "scene_06_transfer_ryan.mp3")
if SCENE_SELECTION.get("scene_06_traps_blueprint", False):
    asyncio.run(vx_generate_voiceover(scene6_narration, scene6_audio_path, mood="analysis", context="Scene 6 transfer decisions"))
    scene6_duration = vx_audio_duration(scene6_audio_path, buffer=2.2)
    _vx_tb_cues = [vx_tts_phrase_time(scene6_audio_path, vx_full_word_narration(a, context="Scene 6 transfer player"))
                   for a in _vx_tb_anchors]
else:
    scene6_duration, _vx_tb_cues = 0.0, []
_vx_tb_board["cues"] = _vx_tb_cues
SCENE_DATA["scene_06_traps_blueprint"].update(
    title="BUY / SELL / HOLD", narration=scene6_narration, audio_path=scene6_audio_path,
    duration=scene6_duration, transfer_board=_vx_tb_board, audio_pre_roll=0.0)
"""
    source = "".join(lines[:node.end_lineno]) + insert + "".join(lines[node.end_lineno:])
    source = source.replace('"title": "PLAYER TRAPS"', '"title": "BUY / SELL / HOLD"')
    source = source.replace("WHERE POPULAR PICKS CARRY RISK", "MODEL-BACKED TRANSFER DECISIONS")
    cells[4]["source"] = source.splitlines(keepends=True)
    old = "".join(cells[15]["source"])
    html = _slide_name(old, ".html")
    png = _slide_name(old, ".png")
    body = f"""
# SCENE 6 — BUY / SELL / HOLD
from pathlib import Path as _vx_tb_path
from day2.transfer_board import render_board as _vx_tb_render
if SCENE_SELECTION.get({SCENE!r}, False):
    _vx_tb_scene = SCENE_DATA[{SCENE!r}]
    _vx_tb_data = _vx_tb_scene["transfer_board"]
    HTML_SLIDE_PATH = os.path.join(SLIDE_DIR, {html!r})
    STATIC_PNG = os.path.join(SLIDE_DIR, {png!r})
    vx_replace_output_path(HTML_SLIDE_PATH)
    _vx_tb_path(HTML_SLIDE_PATH).write_text(_vx_tb_render(
        _vx_tb_data, _vx_tb_data["cues"], _vx_tb_scene["duration"], vx_player_visual,
        vx_page_header_html(_vx_tb_data["gw"], "DAY 2 • BUY / SELL / HOLD"),
        vx_page_footer_html(_vx_tb_data["gw"]), VX_PAGE_SETUP_CSS), encoding="utf-8")
    asyncio.run(vx_snapshot_png(
        HTML_SLIDE_PATH, STATIC_PNG, width=PNG_WIDTH, height=PNG_HEIGHT, query="?static=1"
    ))
"""
    cells[15]["source"] = body.splitlines(keepends=True)
    cells[5]["source"] = "".join(cells[5]["source"]).replace("PLAYER TRAPS", "BUY / SELL / HOLD").splitlines(keepends=True)
