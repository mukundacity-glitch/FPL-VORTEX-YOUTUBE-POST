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


def day3_match_inputs(season_dir):
    """Supplement only the runner's freshly restored match files for GW17."""
    from fpl_fdr.core_supplement import PATH, supplement
    from xg_reports.match_ledger import GW, complete
    data = Path(season_dir).parent
    if Path(season_dir).name != "2026-2027":
        return
    with TemporaryDirectory() as temp:
        root = Path(temp)
        raw = root/"data"/PATH
        raw.parent.mkdir(parents=True)
        shutil.copyfile(data/PATH, raw)
        verified = supplement(root/"data", {})
        if verified != root/"data":
            shutil.copyfile(verified/PATH, data/PATH)
    complete(data.parent)
