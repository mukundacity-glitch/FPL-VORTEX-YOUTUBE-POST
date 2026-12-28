"""One verified missing FotMob match. Never edit the original archive."""
import csv
import hashlib
import shutil
from pathlib import Path

SOURCE = "https://www.fotmob.com/matches/arsenal-vs-crystal-palace/36ytc8#5795577"
MATCH = "26-27-prem-crystal-palace-vs-arsenal"
PATH = Path("2026-2027/By Tournament/Premier League/GW17/matches.csv")
# All periods, observed on 28 December 2026. Home first.
STATS = {"expected_goals_xg": (0.55, 1.33), "non_penalty_xg": (0.55, 1.33),
         "xg_set_play": (0.24, 0.32), "big_chances": (1, 4), "red_cards": (0, 0)}


def supplement(core, manifest):
    path = core / PATH
    if not path.exists():
        return core
    with path.open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    hits = [r for r in rows if r["match_id"] == MATCH]
    if len(hits) != 1:
        return core
    row = hits[0]
    values = {side+"_"+k: pair[i] for i, side in enumerate(("home", "away")) for k,pair in STATS.items()}
    missing = [k for k in values if not row[k].strip()]
    if not missing:
        return core
    if (row["kickoff_time"] != "2026-12-27T19:00:00" or row["finished"].lower() != "true"
            or "https://www.fotmob.com"+row["match_url"] != SOURCE
            or [float(row[k]) for k in ("home_team","away_team","home_score","away_score")] != [31,3,1,1]
            or any(float(row[k]) != values[k] for k in values if k not in missing)):
        raise ValueError("FotMob supplement conflicts with the official archive")
    for key in missing:
        row[key] = str(values[key])
    target = core.parent / (core.name + "-verified-gw17")
    shutil.copytree(core, target, dirs_exist_ok=True)
    with (target/PATH).open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(row))
        writer.writeheader()
        writer.writerows(rows)
    manifest["supplement"] = dict(source=SOURCE, match=MATCH, path=str(PATH),
                                  filled={k: values[k] for k in missing},
                                  sha256=hashlib.sha256((target/PATH).read_bytes()).hexdigest())
    return target
