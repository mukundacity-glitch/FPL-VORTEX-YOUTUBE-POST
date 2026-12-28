"""Verified input supplements for the independent video renderers."""
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
import hashlib
import shutil


@contextmanager
def observations(root, manifest):
    from xg_reports.match_ledger import GW, SOURCE, complete
    if not (Path(root)/GW/"matches.csv").is_file():
        yield root, manifest
        return
    with TemporaryDirectory() as temp:
        copy = Path(temp)/"observations"
        shutil.copytree(root, copy)
        if complete(copy):
            yield copy, dict(manifest, supplement_sha256=hashlib.sha256(SOURCE.read_bytes()).hexdigest())
        else:
            yield root, manifest
