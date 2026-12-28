"""Numbered Drive exports for the combined FDR and notebook workflow."""
import json
import shutil
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image
from .config import load
from .display_windows import STEMS

NAME = "FDR-XG -DEFCON-DATA"


def publish(drive, files):
    """Validate the entire batch before replacing any stable Drive file."""
    with TemporaryDirectory() as temp:
        staged = []
        for name, source in files.items():
            if not source.is_file() or not source.stat().st_size:
                raise ValueError(f"Missing output {name}")
            if name.endswith(".png"):
                with Image.open(source) as image:
                    image.verify()
            if name.endswith(".txt") and not source.read_text().strip():
                raise ValueError(f"Empty caption {name}")
            path = Path(temp)/name
            shutil.copyfile(source, path)
            staged.append(path)
        receipts = [drive.upload(drive.root, path) for path in staged]
        print(f"Drive verified {len(receipts)} files: {', '.join(files)}", flush=True)
        return receipts


def fdr(drive, output, season, state, summary):
    files = {NAME+".html": output/"FPL-FDR.html", NAME+".xlsx": output/"FPL-FDR.xlsx"}
    held = []
    for i, stem in enumerate(STEMS, 1):
        label = f"{i}."+stem.split("-",1)[1]
        if stem == "05-market-intelligence" and summary["market_board_covered"] < summary["market_board_scheduled"]:
            held.extend([label+".png", label+".txt"])
            continue
        files[label+".png"] = output/(stem+".png")
        files[label+".txt"] = output/(stem+"-caption.txt")
    receipts = publish(drive, files)
    internal = drive.folder(drive.folder(drive.root, "FORECAST-EVIDENCE"), "INTERNAL")
    with TemporaryDirectory() as temp:
        path = Path(temp)/f"state-{season}.json"
        shutil.copyfile(state, path)
        result = dict(files=receipts, internal_state=drive.upload(internal, path),
                      folder_id=drive.root, withheld_files=held)
        path = Path(temp)/"combined-fdr-publication.json"
        path.write_text(json.dumps(result, indent=2))
        drive.upload(internal, path)
        (output/"publication.json").write_bytes(path.read_bytes())
    summary.update(status="delivered", drive_folder_id=drive.root, withheld_files=held)
    (output/"run_summary.json").write_text(json.dumps(summary, indent=2))


def notebook_files(root):
    from xg_reports.run import REPORTS, validate_report
    files = {}
    for i, report in enumerate(REPORTS, len(STEMS)+1):
        validate_report(root/report, (2160,3840))
        for ext in (".png",".txt"):
            files[f"{i}.{report.replace('_','-')}{ext}"] = root/report/("1"+ext)
    return files


if __name__ == "__main__":
    from .drive import Drive
    cfg = load()
    publish(Drive({**cfg["source"], **cfg["drive"]}), notebook_files(Path(sys.argv[1])))
