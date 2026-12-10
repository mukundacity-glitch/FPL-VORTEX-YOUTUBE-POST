"""Read-only adapter for the one current-season master forecast calculation.

No fit, model fallback, or forecasts derived from official ep_next.
Day 2 currently displays one fixture per club in the target week.
"""
import hashlib
import json
import math
from datetime import datetime, timezone
from pathlib import Path

MASTER_REF = "05c49f7ed272fbaead2690b49a94eb18a125963a"
SOURCE = "MY-FPL-DATA"


def read_master(path, bootstrap, fixtures, edition, *, now=None):
    raw = Path(path).read_bytes()
    doc = json.loads(raw)
    meta = doc["metadata"]
    gw = int(edition["gameweek"])
    now = now or datetime.now(timezone.utc)
    def stamp(v):
        return datetime.fromisoformat(v.replace("Z", "+00:00"))
    if (meta["season"] != edition["season"] or meta["start_gameweek"] != gw
            or meta["through_gameweek"] != 38
            or stamp(meta["target_deadline"]) != stamp(edition["deadline"])
            or not stamp(meta["calculated_at"]) <= now < stamp(meta["target_deadline"])
            or (now - stamp(meta["calculated_at"])).total_seconds() > 7200):
        raise ValueError("Master forecast does not match current official edition")
    table = doc["tables"]
    teams = {}
    for r in table["team_fixture"]:
        fid = int(r["fixture_id"])
        if fid in teams:
            raise ValueError("Duplicate master fixture")
        teams[fid] = r
        for side in ("home", "away"):
            if not all(1 <= float(r[f"{kind}_fdr_{side}"]) <= 5
                       for kind in ("attack", "defence", "overall")):
                raise ValueError("Invalid master FDR")
    scheduled = {int(f["id"]): f for f in fixtures if f.get("event") is not None
                 and gw <= int(f["event"]) <= 38 and f.get("kickoff_time")}
    if scheduled.keys() != teams.keys():
        raise ValueError("Master fixtures do not cover the official remaining schedule")
    for fid, f in scheduled.items():
        r = teams[fid]
        if (r["gameweek"], r["home_team_id"], r["away_team_id"], stamp(r["kickoff_time"])) != (
                f["event"], f["team_h"], f["team_a"], stamp(f["kickoff_time"])):
            raise ValueError("Master fixture identity mismatch")
    roster = {int(p["id"]): p for p in bootstrap["elements"]}
    master_roster = {int(p["player_id"]): p for p in doc["roster"]}
    if roster.keys() != master_roster.keys():
        raise ValueError("Master roster differs from the current official roster")
    for pid, p in roster.items():
        q = master_roster[pid]
        if (int(p["code"]), int(p["team"])) != (int(q["player_code"]), int(q["team_id"])):
            raise ValueError("Master player identity mismatch")
    by_player = {}
    seen = set()
    for r in table["player_fixture"]:
        pid, fid = int(r["player_id"]), int(r["fixture_id"])
        if (pid, fid) in seen or pid not in roster or fid not in teams:
            raise ValueError("Invalid or duplicate player-fixture forecast")
        seen.add((pid, fid))
        t = teams[fid]
        if (r["gameweek"] != t["gameweek"] or int(roster[pid]["team"]) != r["team_id"]
                or r["team_id"] not in (t["home_team_id"], t["away_team_id"])
                or r["calculation_status"] != "READY"):
            raise ValueError("Unready or inconsistent master forecast")
        if not all(math.isfinite(float(r[k])) for k in ("analytical_xpts", "expected_minutes",
                        "start_probability", "appearance_probability", "sixty_minute_probability",
                        "expected_goals", "expected_assists", "player_model_confidence")):
            raise ValueError("Nonfinite master forecast")
        if not (0 <= r["expected_minutes"] <= 90 and
                0 <= r["start_probability"] <= r["appearance_probability"] <= 1 and
                0 <= r["sixty_minute_probability"] <= r["appearance_probability"]):
            raise ValueError("Invalid master minutes probabilities")
        if r["gameweek"] == gw:
            if pid in by_player:
                raise ValueError("Day 2 single-fixture cards need a double-gameweek layout before this gameweek")
            by_player[pid] = r
    expected = {(pid, fid) for pid, p in roster.items() for fid, t in teams.items()
                if int(p["team"]) in (t["home_team_id"], t["away_team_id"])}
    if seen != expected:
        raise ValueError("Incomplete master player-fixture grid")
    horizons = {int(r["player_id"]): r for r in table["player_horizon"]}
    if len(horizons) != len(table["player_horizon"]) or horizons.keys() != roster.keys():
        raise ValueError("Incomplete master horizon forecasts")
    pool = {}
    for pid, r in by_player.items():
        h = horizons[pid]
        if not all(math.isfinite(float(h[k])) for k in ("final_gameweek_xpts", "next_3_xpts", "next_5_xpts", "next_6_xpts")):
            raise ValueError("Unresolved master horizon")
        if not math.isclose(r["analytical_xpts"], h["final_gameweek_xpts"], abs_tol=1e-8):
            raise ValueError("Master fixture and horizon points differ")
        pool[pid] = dict(r, **{k: h[k] for k in ("next_3_xpts", "next_5_xpts", "next_6_xpts")},
            final_gameweek_xpts=r["analytical_xpts"], current_gw_xpts=r["analytical_xpts"],
            current_gw_expected_minutes=r["expected_minutes"],
            current_gw_player_confidence=r["player_model_confidence"])
    return {"players": pool, "teams": teams, "metadata": meta,
            "sha256": hashlib.sha256(raw).hexdigest()}


def display_fixtures(fixtures, master):
    """Copy schedule data, substituting master FDR only for future fixtures."""
    result = []
    for f in fixtures:
        row = dict(f)
        t = master["teams"].get(int(f["id"]))
        if t:
            for source, side in (("h", "home"), ("a", "away")):
                # Existing Day 2 tiles are discrete 1–5; keep full precision too.
                value = float(t[f"overall_fdr_{side}"])
                row[f"team_{source}_difficulty"] = max(1, min(5, int(math.floor(value + 0.5))))
                for kind in ("overall", "attack", "defence"):
                    row[f"master_{kind}_fdr_{source}"] = t[f"{kind}_fdr_{side}"]
        result.append(row)
    return result


def fixture_score(row, fixtures, teams, clamp):
    """Editorial ranking input only: use the selected positional master FDR."""
    scores, labels = [], []
    for fx in fixtures.get(int(row["team_id"]), []):
        key = "defence_fdr" if row.get("pos") in {"GKP", "GK", "DEF"} else "attack_fdr"
        score = clamp((6.0 - float(fx[key])) / 5.0 * 100.0)
        scores.append(score)
        opp = teams[int(fx["opp"])]
        labels.append(f"GW{fx['gw']} {opp['short_name']} {fx['ha']}")
    return (sum(scores) / len(scores) if scores else 0.0), scores, labels
