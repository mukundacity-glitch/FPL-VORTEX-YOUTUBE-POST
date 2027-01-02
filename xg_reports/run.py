"""GitHub-owned runner for the unchanged eight-report Colab source."""
from __future__ import annotations
import argparse
import hashlib
import json
import os
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.request import Request, urlopen

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

SOURCE = Path(__file__).resolve().parent / "source" / "FINAL_XG-8 POST.ipynb"
SOURCE_HASH = "5661657b4f5d23837485b92398ee7d92d6d7dfaa077d0fa26ec18630926eb89b"
CELLS = (3, 5, 7, 9)
REPORTS = ("TEAM_STATS", "xG", "DEFCON", "GAME_STATE", "OPPONENT_EXPLOIT", "OWNERSHIP", "NEXT6_XPTS", "CHIP_STRATEGY")
API = "https://fantasy.premierleague.com/api/"

def get_json(url):
    with urlopen(Request(url, headers={"User-Agent":"FPL-VORTEX-report/1"}), timeout=45) as response:
        return json.load(response)

def timestamp(value):
    result = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if result.utcoffset() is None:
        raise ValueError("Timestamp lacks timezone")
    return result

def target_event(boot, now):
    future = [e for e in boot["events"] if timestamp(e["deadline_time"]) > now and not e.get("finished")]
    return min(future, key=lambda e:timestamp(e["deadline_time"])) if future else None

def gate():
    now = datetime.now(timezone.utc)
    event = target_event(get_json(API+"bootstrap-static/"), now)
    allowed = bool(event and (os.getenv("GITHUB_EVENT_NAME") != "schedule" or
        timestamp(event["deadline_time"])-now <= timedelta(hours=36)))
    with open(os.environ["GITHUB_OUTPUT"],"a") as out:
        out.write("run="+str(allowed).lower()+"\n")
    print("Next gameweek:", event["id"] if event else "none", "eligible:", allowed)

def notebook_sources():
    raw = SOURCE.read_bytes()
    if hashlib.sha256(raw).hexdigest() != SOURCE_HASH:
        raise ValueError("Notebook bytes differ from reviewed Drive migration")
    cells = json.loads(raw)["cells"]
    if len(cells) != 16 or any(cells[i]["cell_type"] != "code" for i in CELLS):
        raise ValueError("Unexpected notebook structure")
    return [("".join(cells[i]["source"]), i) for i in CELLS]

def load_notebook():
    # dataclasses in the notebook require a real registered module.
    import types
    module = types.ModuleType("vortex_xg_notebook")
    module.__file__ = str(SOURCE)
    sys.modules[module.__name__] = module
    for source, i in notebook_sources():
        exec(compile(source, f"{SOURCE.name}:cell-{i}", "exec"), module.__dict__)
    return module

def validate_report(path, size):
    from PIL import Image
    caption=(path/"1.txt").read_text(encoding="utf-8").strip()
    if not caption or len(caption)>280 or len(re.findall(r"(?<!\w)#\w+", caption))!=3:
        raise ValueError("Caption contract failed: "+path.name)
    with Image.open(path/"1.png") as image:
        if image.size!=size:
            raise ValueError("Image resolution mismatch: "+path.name)
        image.verify()
    meta=json.loads((path/"1.metadata.json").read_text())
    status=json.loads((path/"status.json").read_text())
    if not status.get("current"):
        raise ValueError("Report not current: "+path.name)
    if not isinstance(meta,dict):
        raise ValueError("Missing report metadata")

def main(output, edition=None):
    from xg_reports.analysis import generate
    output=output.resolve()
    edition=edition.resolve() if edition else None
    output.mkdir(parents=True,exist_ok=True)
    old=Path.cwd()
    argv=sys.argv[:]
    try:
        os.chdir(output)
        sys.argv=["vortex-xg-reports"]
        n=load_notebook()
        if tuple(n.REPORT_NAMES)!=REPORTS:
            raise ValueError("Unexpected report inventory")
        from xg_reports.archive_history import install
        install(n)
        from xg_reports.match_ledger import install as install_ledger
        install_ledger(n)
        from xg_reports.data_export import install as install_export
        install_export(n)
        if edition is not None:
            from xg_reports.forecast_inputs import install as install_forecast
            install_forecast(n, edition)
        results=n.run_all(force=True)
        if not isinstance(results,dict):
            raise RuntimeError("Original notebook returned no current results")
        failures=[name for name in REPORTS if results.get(name) is None]
        if failures:
            raise RuntimeError("Original reports not current: "+", ".join(failures))
        for name in REPORTS:
            validate_report(output/name, n.OUTPUT_SIZE)
        if edition is None:
            return
        generate(n, output, edition)
        for i in range(1,4):
            from PIL import Image
            with Image.open(output/"GW_TARGETS"/f"Analysis {i}.png") as picture:
                if picture.size!=n.OUTPUT_SIZE:
                    raise ValueError("Analysis resolution mismatch")
                picture.verify()
            text=(output/"GW_TARGETS"/f"Analysis {i}.txt").read_text().strip()
            if n.x_len(text)>280 or len(re.findall(r"(?<!\w)#\w+",text))!=3:
                raise ValueError("Analysis caption invalid")
        summary={"status":"ready","reports":list(REPORTS)+["GW_TARGETS"],
                 "checked_utc":datetime.now(timezone.utc).isoformat(),
                 "source_sha256":SOURCE_HASH,"publication":"private Drive output only"}
        (output/"delivery_status.json").write_text(json.dumps(summary,indent=2)+"\n")
    finally:
        sys.argv=argv
        os.chdir(old)

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__, epilog="Examples: python xg_reports/run.py notebook --output xg-output; python xg_reports/run.py generate --output xg-output --edition current-edition")
    p.add_argument("command",choices=["gate","generate","notebook"])
    p.add_argument("--output",type=Path)
    p.add_argument("--edition",type=Path)
    a=p.parse_args()
    if a.command=="notebook":
        if not a.output: p.error("notebook requires --output")
        main(a.output)
    elif a.command=="gate":
        gate()
    else:
        if a.output is None or a.edition is None:
            p.error("generate requires --output and --edition")
        main(a.output,a.edition)
