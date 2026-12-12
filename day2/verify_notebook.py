"""Compile the real pinned notebook, privately, without rendering or publishing."""
import os
import contextlib
import io
import re
import traceback
import tempfile
from pathlib import Path
from . import shared
from .run_notebook import prepare_notebook, _cell_source

def main():
    token = os.environ["FPL_DATA_READ_TOKEN"]
    if not token:
        raise RuntimeError("Private notebook verification requires read-only token")
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        shared.stage_profile(root, lambda path: shared.get_json(
            "https://api.github.com/repos/" + shared.REPO + path, token))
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
    print("Pinned Day 2 notebook compiled: DRAFT and FINAL, 21 cells each.")
