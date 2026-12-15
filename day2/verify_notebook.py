"""Check the pinned notebook and its browser start gate without publishing."""
import ast
import os
import contextlib
import io
import re
import traceback
import tempfile
from pathlib import Path
from . import shared
from .run_notebook import prepare_notebook, _cell_source

def verify_outro_timeline(source):
    """Replay the production timeline expression after the Rank Matrix removal."""
    assignments = [
        node for node in ast.parse(source).body
        if isinstance(node, ast.Assign)
        and any(isinstance(target, ast.Name) and target.id == "scene7_timeline"
                for target in node.targets)
    ]
    if len(assignments) != 1:
        raise ValueError("Expected one Day 2 outro timeline")
    cards = [{"title": f"RECAP {i}"} for i in range(1, 5)]
    agenda = [{"title": f"NEXT {i}"} for i in range(1, 8)]
    triggers = {"title": 0.25, "cta": 17.0, "final": 20.0}
    triggers.update({f"recap_{i}": float(i) for i in range(1, 5)})
    triggers.update({f"next_{i}": float(i + 5) for i in range(1, 8)})
    ns = dict(scene7_recap_cards=cards, S7_NEXT_VIDEO_ITEMS=agenda,
              scene7_triggers=triggers, scene7_duration=24.0)
    exec(compile(ast.Module(body=assignments, type_ignores=[]), "<day2-outro-timeline>", "exec"), ns)
    result = ns["scene7_timeline"]
    for key, rows, prefix in (("recap", cards, "recap"), ("agenda", agenda, "next")):
        expected = [{"index": i, "start": triggers[f"{prefix}_{i}"], "label": row["title"]}
                    for i, row in enumerate(rows, 1)]
        if result[key] != expected:
            raise ValueError(f"Day 2 outro {key} timing does not match visible cards")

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
            source = _cell_source(payload["cells"][4])
            verify_outro_timeline(source)
            if mode == "FINAL":
                verify_recording_start(_cell_source(payload["cells"][1]), root)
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
        print("Pinned Day 2 notebook verification failed: " + kind + " " + " -> ".join(frames))
        raise SystemExit(1) from None
    print("Pinned Day 2 notebook compiled in both modes; DEFCON browser start gate passed.")
