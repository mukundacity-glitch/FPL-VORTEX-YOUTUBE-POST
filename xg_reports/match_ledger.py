"""Complete the single missing GW17 match from the same FotMob match report."""
import csv
import json
from pathlib import Path

SOURCE = Path(__file__).resolve().parent/"source"/"5795577.json"
GW = Path("data/2026-2027/By Gameweek/GW17")


def read(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def write(path, rows):
    with path.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def complete(root):
    folder = root/GW
    if not (folder/"matches.csv").is_file():
        return False
    data = json.loads(SOURCE.read_text())
    mid = data["match_id"]
    matches, players, shots = [read(folder/name) for name in ("matches.csv","playermatchstats.csv","shots.csv")]
    if any(r["match_id"] == mid for r in players + shots):
        return False
    hits = [r for r in matches if r["match_id"] == mid]
    if len(hits) != 1:
        return False
    match = hits[0]
    if (match["kickoff_time"] != "2026-12-27T19:00:00" or match["finished"].lower() != "true"
            or "https://www.fotmob.com"+match["match_url"] != data["source"]
            or [float(match[k]) for k in ("home_team","away_team","home_score","away_score")] != [31,3,1,1]):
        raise ValueError("Unexpected Palace/Arsenal identity")
    roster = {r["player_code"]:r["player_id"] for r in read(folder.parents[1]/"players.csv")}
    people = {r["code"]:r for r in data["players"]}
    if len(people) != 31 or len(data["players"]) != 31 or len(data["shots"]) != 15:
        raise ValueError("Incomplete FotMob observations")
    for side, xg, set_play, chances in (("home",0.55,0.24,1),("away",1.33,0.32,4)):
        home = side == "home"
        team = [r for r in people.values() if r["home"] == home]
        attempts = [s for s in data["shots"] if people[s["code"]]["home"] == home]
        if (sum(p["minutes_played"] for p in team) != 990 or sum(p["start_min"]==0 for p in team)!=11
                or round(sum(s["xg"] for s in attempts),2) != xg
                or sum(s["outcome"]=="Goal" for s in attempts)!=1
                or any(s["situation"].lower()=="penalty" for s in attempts)):
            raise ValueError("Inconsistent FotMob observations")
        for field, value in dict(expected_goals_xg=xg, non_penalty_xg=xg, xg_set_play=set_play,
                                 big_chances=chances, red_cards=0).items():
            key = side+"_"+field
            if match[key] and float(match[key]) != value:
                raise ValueError("Archive disagrees with match report")
            match[key] = value
    for code, p in people.items():
        players.append(dict(match_id=mid, player_id=roster[code], penalties_scored=0, penalties_missed=0,
                            **{k:p[k] for k in ("minutes_played","start_min","xg","xa","saves")}))
    for i,s in enumerate(data["shots"],1):
        shots.append(dict(match_id=mid, player_id=roster[s["code"]], shot_index=i,
                          situation=s["situation"], xg=s["xg"], outcome=s["outcome"]))
    write(folder/"matches.csv", matches)
    write(folder/"playermatchstats.csv", players)
    write(folder/"shots.csv", shots)
    return True


def install(notebook):
    """Record a distinct local input revision in the notebook's temporary clone."""
    runtime = notebook._vx_runtime
    original = runtime.copy_raw_observations

    def copy(destination, season):
        upstream = original(destination, season)
        if season != "2026-27" or not complete(Path(destination)):
            return upstream
        runtime._git(destination, "add", "--", str(GW))
        runtime._git(destination, "-c", "user.name=FDR report builder", "-c",
                     "user.email=reports@localhost", "commit", "-m",
                     "Supplement missing match 5795577 from verified FotMob ledger")
        revision = runtime._git(destination, "rev-parse", "HEAD")
        print("GW17 match supplement", upstream, "local revision", revision)
        return revision
    runtime.copy_raw_observations = copy
