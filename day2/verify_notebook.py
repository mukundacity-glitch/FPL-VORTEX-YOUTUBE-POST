"""Check the pinned notebook and its browser start gate without publishing."""
import ast
import copy
import json
import os
import contextlib
import io
import re
import traceback
import tempfile
from pathlib import Path
from . import shared
from .run_notebook import prepare_notebook, _cell_source, verify_final_audit
from .diagnostic import audit_location
from .release_contract import SCENES

def verify_transfer_desk(source, root):
    """Execute the exact patched final data/audio cell with controlled speech timing."""
    import asyncio
    from unittest.mock import patch
    from .test_final_transfer_desk import sample
    a = source.index("# SCENE 7 — FINAL TRANSFER DECISION DESK")
    b = source.index("# Measured narration runtime:", a)
    segment = source[a:b]
    if "scene7_recap_cards" in segment or "S7_NEXT_VIDEO_ITEMS" in segment:
        raise ValueError("Legacy recap survived the final presentation replacement")
    calls = []
    async def voice(*args, **kwargs):
        calls.append(args[0])
    anchors = []
    def phrase(path, anchor):
        anchors.append(anchor)
        return 4.0+5*(len(anchors)-1)
    ns = dict(_vx_mkt=sample(), target_gw=16, SCENE_SELECTION={"scene_07_outro":True},
              AUDIO_DIR=str(root), DATA_DIR=str(root), os=os, json=json, asyncio=asyncio,
              SCENE_DATA={}, vx_full_word_narration=lambda value, **kw:value,
              vx_generate_voiceover=voice, vx_audio_duration=lambda *args, **kw:49.0,
              vx_tts_phrase_time=phrase)
    with patch("day2.final_transfer_desk.player_opinion",return_value=""):
        exec(compile(segment,"<day2-final-transfer-desk>","exec"),ns)
    scene = ns["SCENE_DATA"]["scene_07_outro"]
    desk = scene["transfer_desk"]
    if len(calls)!=1 or len(desk["featured"])!=9 or len(set(p["id"] for p in desk["featured"]))!=9:
        raise ValueError("Final transfer desk did not produce nine distinct measured cards")
    if desk["cues"]!=[4.0+5*i for i in range(9)] or scene["duration"]!=49.0:
        raise ValueError("Final transfer desk audio timing mismatch")


def verify_recording_start(source, root):
    """Use the actual notebook init script with a real DEFCON page, not a mocked renderer."""
    from playwright.sync_api import sync_playwright
    from .defcon_slide import render

    scripts = [
        node.args[0].value for node in ast.walk(ast.parse(source))
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
        and node.func.attr == "add_init_script" and node.args
        and isinstance(node.args[0], ast.Constant)
        and isinstance(node.args[0].value, str) and "vx-video" in node.args[0].value
    ]
    if len(scripts) != 1:
        raise ValueError("Expected one Day 2 recording init script")
    path = root / "defcon-gate-fixture.html"
    sample = dict(rows=[dict(id=1, rank=1, price=5.0, pos="DEF", name="Fixture player",
                             average=10.0, previous=12, latest=14, minutes=89.0,
                             starts=15, minutes_weeks=15, status="a")],
                  headers=["GW1–GW13", "GW14", "GW15"], target=16)
    path.write_text(render(sample, [1.0], 10.0, lambda row: {}), encoding="utf-8")
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page()
        errors = []
        page.on("pageerror", lambda error: errors.append(type(error).__name__))
        page.add_init_script(scripts[0])
        page.goto(path.as_uri() + "?video=1")
        paused = page.locator(".focus").evaluate("el => getComputedStyle(el).animationPlayState")
        if errors or paused != "paused" or page.locator("html.vx-video:not(.vx-run)").count() != 1:
            raise RuntimeError("Day 2 DEFCON recording start gate was not armed")
        page.evaluate("document.documentElement.classList.add('vx-run')")
        if page.locator(".focus").evaluate("el => getComputedStyle(el).animationPlayState") != "running":
            raise RuntimeError("Day 2 DEFCON recording start gate did not release")
        browser.close()
    return path


def verify_defcon_mp4(payload, mode, root, html):
    """Exercise the real Scene 2 MP4 call and ffprobe checks with offline fixtures."""
    import subprocess
    import wave
    from PIL import Image

    controls = ast.parse(_cell_source(payload["cells"][0]))
    shared_render = ast.parse(_cell_source(payload["cells"][1]))
    names = {"vx_replace_output_path", "_vx_wait_for_page_assets",
             "vx_render_html_animation_to_mp4_playwright", "vx_render_verified_scene"}
    definitions = [node for tree in (controls, shared_render) for node in tree.body
                   if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name in names]
    specs = [node.value for node in controls.body if isinstance(node, ast.Assign)
             and any(isinstance(t, ast.Name) and t.id == "VIDEO_MODE_SPECS" for t in node.targets)]
    if {node.name for node in definitions} != names or len(specs) != 1:
        raise ValueError("Expected the pinned Day 2 render entry points and quality profiles")

    (root / "slide_01_expected_minutes.html").write_bytes(html.read_bytes())
    Image.new("RGB", (3840, 2160), "#0a1420").save(root / "slide_01_expected_minutes.png")
    audio = root / "defcon-fixture.wav"
    with wave.open(str(audio), "wb") as sound:
        sound.setparams((1, 2, 48000, 0, "NONE", "not compressed"))
        sound.writeframes(bytes(2 * 48000 * 2))
    modes = ast.literal_eval(specs[0])
    width, height, fps = modes[mode]
    scene = "scene_02_expected_minutes"
    out = root / mode.lower()
    ns = dict(os=os, _vx_os=os, _vx_subprocess=subprocess, MP4_QUALITY=mode,
              VIDEO_MODE_SPECS=modes, VIDEO_WIDTH=width, VIDEO_HEIGHT=height,
              VIDEO_FPS=fps, RUNTIME_TEMP_DIR=str(root), SLIDE_DIR=str(root),
              MP4_DIR=str(out), SCENE_SELECTION={scene: True},
              SCENE_DATA={scene: {"audio_path": str(audio), "duration": 2.0,
                                  "audio_pre_roll": 0.0}})
    exec(compile(ast.Module(body=definitions, type_ignores=[]),
                 "<day2-render-definition-replay>", "exec"), ns)
    exec(compile(_cell_source(payload["cells"][8]), "<day2-defcon-mp4-replay>", "exec"), ns)
    if not ns.get("SCENE_02_RENDER_QA") or not (out / "scene_02_expected_minutes.mp4").stat().st_size:
        raise RuntimeError("Day 2 DEFCON MP4 was not verified")


def verify_complete_audit(payload, root):
    """Run the exact pinned notebook audit; reproduce the old failure first."""
    path = root / "audit-edition.ipynb"
    old = copy.deepcopy(payload)
    source = _cell_source(old["cells"][19])
    declared = '"get_ipython", "display", "_vx_day2_math", "_vx_season_start", "_vx_season_end"'
    if source.count(declared) != 1:
        raise ValueError("Canonical audit declaration is missing")
    old["cells"][19]["source"] = source.replace(
        declared, '"get_ipython", "display", "_vx_season_start", "_vx_season_end"', 1).splitlines(keepends=True)
    path.write_text(json.dumps(old), encoding="utf-8")
    try:
        verify_final_audit(old, path)
    except RuntimeError as error:
        if not ("possible undefined globals" in str(error)
                and "_vx_day2_math" in str(error)):
            raise
    else:
        raise RuntimeError("Old final audit did not reproduce the canonical binding failure")
    path.write_text(json.dumps(payload), encoding="utf-8")
    verify_final_audit(payload, path)
    # Confirm the scanner still rejects a genuinely undeclared runtime symbol.
    invalid = copy.deepcopy(payload)
    invalid["cells"][4]["source"] = (
        _cell_source(invalid["cells"][4]) + "\n_day2_test_undeclared_global()\n"
    ).splitlines(keepends=True)
    path.write_text(json.dumps(invalid), encoding="utf-8")
    try:
        verify_final_audit(invalid, path)
    except RuntimeError as error:
        if not ("possible undefined globals" in str(error)
                and "_day2_test_undeclared_global" in str(error)):
            raise
    else:
        raise RuntimeError("Final audit accepted a genuinely undeclared global")
    finally:
        path.unlink(missing_ok=True)
    # Validate the six active presentation/render pairs and assembly order.
    for key, presentation, render in zip(SCENES, (5, 7, 9, 13, 15, 17), (6, 8, 10, 14, 16, 18)):
        if key not in _cell_source(payload["cells"][presentation]) or key not in _cell_source(payload["cells"][render]):
            raise RuntimeError("Day 2 active scene mapping drift")
    if any("scene_04_top1k_matrix" in _cell_source(payload["cells"][i]) for i in (0, 11, 12, 20)):
        raise RuntimeError("Retired scene remains in active controls or assembly")


def main():
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        shared.stage_profile(root)
        # Compile-only fixture, never used by the production renderer. The
        # separate asset-recovery job verifies the real approved crest.
        from PIL import Image
        asset_dir = root / "compile-fixture-assets"
        asset_dir.mkdir()
        Image.new("RGB", (32, 32), "white").save(asset_dir / "logo1.png")
        os.environ["DAY2_ASSET_DIR"] = str(asset_dir)
        for mode in ("DRAFT", "FINAL"):
            payload = prepare_notebook(root / shared.NOTEBOOK_PATH, mode, root, root / "output")
            verify_complete_audit(payload, root)
            source = _cell_source(payload["cells"][4])
            verify_transfer_desk(source, root)
            if mode == "DRAFT":
                html = verify_recording_start(_cell_source(payload["cells"][1]), root)
            verify_defcon_mp4(payload, mode, root, html)
            if source.count("_vx_day2_math.players") < 6:
                raise ValueError("Canonical forecast anchors missing")
            if "LIVE FIVE-GW FIXTURE-ADJUSTED XPTS" in source:
                raise ValueError("Legacy projection fallback survived")
            if len(payload["cells"]) != 21:
                raise ValueError("Notebook structure changed")

if __name__ == "__main__":
    try:
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            main()
    except Exception as error:
        allowed = {"verify_notebook.py", "shared.py", "run_notebook.py", "math_alignment.py", "analysis_cards.py", "player_images.py", "visuals.py"}
        frames = [f"{Path(f.filename).name}:{f.lineno}" for f in traceback.extract_tb(error.__traceback__)
                  if Path(f.filename).name in allowed]
        kind = type(error).__name__
        if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,79}", kind):
            kind = "Exception"
        cell = re.fullmatch(r"DAY2_FINAL\.ipynb::cell-(\d+)", str(getattr(error, "filename", "")))
        if cell and 0 <= int(cell[1]) <= 20:
            frames.append(f"notebook-cell-{cell[1]}:{error.lineno}")
        line = audit_location(error)
        if line is not None:
            frames.append(f"notebook-cell-19:{line}")
        print("Pinned Day 2 notebook verification failed: " + kind + " " + " -> ".join(frames))
        # Only the static audit's Python identifier list is public; never print
        # arbitrary exception messages, notebook contents or runtime values.
        detail = str(error)
        prefix = "Final audit failed: possible undefined globals:\n- "
        if line is not None and detail.startswith(prefix):
            rows = detail[len(prefix):].split("\n- ")
            if all(re.fullmatch(r"cell (?:[0-9]|1[0-9]|20): [A-Za-z_][A-Za-z0-9_]*(?:, [A-Za-z_][A-Za-z0-9_]*)*", row) for row in rows):
                print("Static undefined identifiers: " + "; ".join(rows))
        raise SystemExit(1) from None
    print("Pinned Day 2 notebook: old audit failure reproduced, corrected complete 21-cell audit and six scene mappings passed in both profiles; DEFCON browser gate and draft/4K MP4 replays passed.")
