"""Request a scheduled WC-FH artifact render only for an upcoming, unrendered FPL round."""
from datetime import datetime, timedelta, timezone
from io import BytesIO
import json
import os
from urllib.request import Request, urlopen
from zipfile import ZipFile

FPL = "https://fantasy.premierleague.com/api/"
GITHUB = "https://api.github.com/repos/"
UTC = timezone.utc

def timestamp(value):
    return datetime.fromisoformat(value.replace("Z", "+00:00"))

def get(url, token=None):
    headers = {"Accept": "application/json"}
    if token:
        headers.update(Accept="application/vnd.github+json", Authorization="Bearer " + token)
    request = Request(url, headers=headers)
    with urlopen(request, timeout=25) as response:
        return response.read(5_000_001)

def eligible(now, fetch):
    feed = json.loads(fetch(FPL + "bootstrap-static/"))
    deadlines = [(timestamp(e["deadline_time"]), int(e["id"])) for e in feed["events"]]
    future = [event for event in deadlines if event[0] > now]
    if not future:
        return None
    deadline, gw = min(future)
    fixtures = json.loads(fetch(FPL + f"fixtures/?event={gw}"))
    times = [(timestamp(f["kickoff_time"]), f.get("provisional_start_time") is True)
             for f in fixtures if f["event"] == gw and f.get("kickoff_time")]
    if not times or min(times)[1]:
        return None
    kickoff = min(times)[0]
    cutoff = min(deadline, kickoff - timedelta(hours=8))
    if kickoff - now > timedelta(hours=84) or cutoff - now < timedelta(hours=5):
        return None
    return gw, cutoff

def has_master(gw, cutoff, base, fetch):
    runs = json.loads(fetch(base + "/actions/workflows/wc-fh.yml/runs?branch=main&status=success&per_page=30"))
    for run in runs["workflow_runs"]:
        age = cutoff - timestamp(run["created_at"])
        if not timedelta() <= age <= timedelta(days=10):
            continue
        url = f"{base}/actions/runs/{run['id']}/artifacts?per_page=30"
        response = json.loads(fetch(url))
        assets = {a["name"]: a for a in response["artifacts"] if not a["expired"]}
        number = run["run_number"]
        report = assets.get(f"wc-fh-reports-{number}")
        if not report or not assets.get(f"wc-fh-final-{number}"):
            continue
        raw = fetch(f"{base}/actions/artifacts/{report['id']}/zip")
        if len(raw)>5_000_000:
            continue
        with ZipFile(BytesIO(raw)) as archive:
            files = [f"analysis/{chip}_auto_scene_manifest.json" for chip in ("free_hit", "wildcard")]
            if not set(files).issubset(archive.namelist()):
                continue
            if all(int(json.loads(archive.read(path))[0]["gameweek"]) == gw for path in files):
                return True
    return False

def main():
    target = eligible(datetime.now(UTC), get)
    if target is None:
        print("No confirmed upcoming round is in the source-render window.")
        return
    gw, cutoff = target
    base = GITHUB + os.environ["GITHUB_REPOSITORY"]
    if has_master(gw, cutoff, base, lambda url: get(url, token=os.environ["GH_TOKEN"])):
        print(f"GW{gw} already has a matching pair of masters.")
        return
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as output:
        output.write(f"render=true\ngameweek={gw}\n")
    print(f"Rendering source artifacts for GW{gw}, with posting cutoff {cutoff.isoformat()}.")

if __name__ == "__main__":
    main()
