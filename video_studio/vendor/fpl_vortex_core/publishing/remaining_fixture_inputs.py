"""Build full-season fixture/player identities from one private official capture.

No forecast or availability extrapolation. Unassigned or undated matches
remain pending; blanks and doubles are explicit, not inferred points.
"""
from collections import defaultdict
from ..ingestion.point_in_time import instant

FIELDS = ("id", "event", "team_h", "team_a", "kickoff_time", "started", "finished")


def build(players, fixtures, target_fixtures, *, gameweek, deadline):
    if type(gameweek) is not int or not 1 <= gameweek <= 38:
        raise ValueError("Invalid target gameweek")
    cutoff = instant(deadline)
    roster = defaultdict(list)
    ids, codes = set(), set()
    for p in players:
        pid, code, team = (p[k] for k in ("player_id", "player_code", "team_id"))
        if any(type(n) is not int or n < 1 for n in (pid, code, team)) or pid in ids or code in codes:
            raise ValueError("Invalid or duplicate roster identity")
        ids.add(pid)
        codes.add(code)
        roster[team].append(p)
    if not roster:
        raise ValueError("Empty remaining-season roster")
    confirmed, pending, seen = [], [], set()
    for source in fixtures:
        row = {k: source[k] for k in FIELDS}
        fid, event, home, away, kickoff, started, finished = (row[k] for k in FIELDS)
        if (type(fid) is not int or fid < 1 or fid in seen
                or type(home) is not int or type(away) is not int
                or home == away or home not in roster or away not in roster
                or (event is not None and (type(event) is not int or not 1 <= event <= 38))):
            raise ValueError("Invalid or duplicate remaining fixture identity")
        seen.add(fid)
        if started is not False or finished is not False:
            raise ValueError("Remaining fixture is not unplayed")
        if event is None or event < gameweek or kickoff is None:
            if kickoff is not None:
                instant(kickoff)
            pending.append(row)
        else:
            if instant(kickoff) < cutoff:
                raise ValueError("Remaining fixture predates target deadline")
            confirmed.append(row)
    confirmed.sort(key=lambda r: (r["event"], instant(r["kickoff_time"]), r["id"]))
    pending.sort(key=lambda r: r["id"])
    target = [{k: r[k] for k in ("id", "team_h", "team_a", "kickoff_time")}
              for r in confirmed if r["event"] == gameweek]
    if sorted(target, key=lambda r: r["id"]) != sorted(target_fixtures, key=lambda r: r["id"]):
        raise ValueError("Target fixtures differ from full-season schedule")
    by_team_week = defaultdict(list)
    rows = []
    for f in confirmed:
        for team, opponent, venue in ((f["team_h"], f["team_a"], "H"), (f["team_a"], f["team_h"], "A")):
            by_team_week[team, f["event"]].append(f["id"])
            for p in sorted(roster[team], key=lambda r: r["player_id"]):
                rows.append({"fixture_id": f["id"], "gameweek": f["event"],
                             "player_id": p["player_id"], "player_code": p["player_code"],
                             "team_id": team, "opponent_id": opponent,
                             "venue": venue, "kickoff_time": f["kickoff_time"]})
    weeks = []
    for team in sorted(roster):
        for gw in range(gameweek, 39):
            ids = by_team_week[team, gw]
            waiting = [f["id"] for f in pending if team in (f["team_h"], f["team_a"])
                       and (f["event"] in (None, gw) or f["event"] < gameweek)]
            coverage = ("partial" if ids else "pending") if waiting else ("complete" if ids else "blank")
            weeks.append({"team_id": team, "gameweek": gw, "fixture_ids": ids,
                          "unresolved_fixture_ids": waiting, "coverage": coverage})
    return {"schema_version": "remaining-fixture-inputs-v1", "start_gameweek": gameweek,
            "through_gameweek": 38, "scope": "private_input_capture_only",
            "confirmed": confirmed, "pending": pending, "player_fixtures": rows,
            "team_gameweeks": weeks}
