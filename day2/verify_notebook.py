"""Compile the real pinned notebook, privately, without rendering or publishing."""
import os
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
    main()
