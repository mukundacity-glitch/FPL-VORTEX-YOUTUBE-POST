"""Player report slides using MY-FPL-DATA observations and its staged forecast."""

from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
import gzip
from io import BytesIO
from hashlib import sha256
import json
from math import isfinite

from video_studio.defcon_player_stats import build_defcon_player_stats
from video_studio.report_observations import reporting_period
from video_studio.xg_player_stats import build_xg_player_stats

from .day1_preflight import fetch_json
from .day1_value_board import POSITION, gameweek_horizon
from .football_identity import full_club_name

FEATURED_PLAYERS = 3
METRICS = ("minutes", "goals_scored", "expected_goals", "expected_assists",
           "defensive_contribution", "clean_sheets")
ARCHIVE_LIMIT = 64 * 1024 * 1024


def fixture_identity(fixture):
    return tuple(fixture[key] for key in (
        "event", "team_h", "team_a", "kickoff_time", "team_h_score", "team_a_score"
    ))


def read_observation_archive(directory, period, gw, *, now=None):
    now = now or datetime.now(timezone.utc)
    raw = (directory / "latest.json.gz").read_bytes()
    receipt = json.loads((directory / "status.json").read_bytes())
    if len(raw) > ARCHIVE_LIMIT or sha256(raw).hexdigest() != receipt["sha256"]:
        raise ValueError("MY-FPL-DATA historical archive checksum mismatch")
    with gzip.GzipFile(fileobj=BytesIO(raw)) as stream:
        payload = stream.read(ARCHIVE_LIMIT + 1)
    if len(payload) > ARCHIVE_LIMIT:
        raise ValueError("Oversized MY-FPL-DATA historical archive")
    archive = json.loads(payload)
    if (archive["schema_version"] != 1 or receipt["schema_version"] != 1
            or receipt["complete"] is not True or archive["next_gameweek"] != gw
            or archive["period"]["season"] != period["season"]
            or archive["through_gameweek"] != period["gameweek"]
            or any(archive[key] != receipt[key] for key in (
                "next_gameweek", "through_gameweek", "generated_at", "source_commit"
            ))):
        raise ValueError("MY-FPL-DATA historical archive does not match the current FPL period")
    for field in ("generated_at", "source_snapshot_at"):
        stamp = datetime.fromisoformat(archive[field].replace("Z", "+00:00"))
        if stamp.utcoffset() is None or not timedelta(0) <= now - stamp <= timedelta(hours=24):
            raise ValueError("MY-FPL-DATA historical archive is stale or future-dated")
    past = reporting_period(archive["bootstrap"], archive["fixtures"])
    expected = {f["id"]: fixture_identity(f) for f in period["fixtures"]}
    archived = {f["id"]: fixture_identity(f) for f in past["fixtures"]}
    if (archived != expected or len(archived) != past["fixture_count"]
            or period["fixture_count"] != receipt["verified_fixtures"]
            or set(archive["live"]) != {str(f["event"]) for f in period["fixtures"]}):
        raise ValueError("MY-FPL-DATA historical coverage differs from completed official fixtures")
    return archive, receipt["sha256"]


def season_observations(bootstrap, period, archive, *, fetch=fetch_json):
    """Use event observations for single appearances and fixture lines for doubles."""
    roster = {p["id"]: p for p in bootstrap["elements"]}
    archived_codes = {p["id"]: p["code"] for p in archive["bootstrap"]["elements"]}
    fixtures_by_week = defaultdict(dict)
    for fixture in period["fixtures"]:
        fixtures_by_week[fixture["event"]][fixture["id"]] = fixture
    player_totals = defaultdict(Counter)
    fixture_ids = defaultdict(set)
    summaries = {}
    for week, fixtures in fixtures_by_week.items():
        covered = Counter()
        seen = set()
        for record in archive["live"][str(week)]["elements"]:
            pid = record["id"]
            if pid in seen:
                raise ValueError(f"Duplicate MY-FPL-DATA player {pid} in GW{week}")
            seen.add(pid)
            appearances = []
            excluded = False
            explained_minutes = 0
            for line in record["explain"]:
                mins = sum(s["value"] for s in line["stats"] if s["identifier"] == "minutes")
                explained_minutes += mins
                if mins <= 0:
                    continue
                fid = line["fixture"]
                if fid in fixtures:
                    appearances.append((fid, mins))
                else:
                    excluded = True
            if explained_minutes != record["stats"]["minutes"]:
                raise ValueError(f"Incomplete minutes evidence for player {pid} in GW{week}")
            if not appearances:
                continue
            player = roster.get(pid)
            if player is None or archived_codes.get(pid) != player["code"]:
                raise ValueError(f"Historical player {pid} does not match the official roster")
            # In a double GW or a partial round with live minutes, event totals
            # cannot safely be assigned to individual completed fixtures.
            fixture_rows = None
            if len(appearances) > 1 or excluded:
                if pid not in summaries:
                    summaries[pid] = {r["fixture"]: r for r in fetch(f"/element-summary/{pid}/")["history"]}
                fixture_rows = summaries[pid]
            for fid, mins in appearances:
                if fid in fixture_ids[pid]:
                    raise ValueError(f"Duplicate observation for player {pid}, fixture {fid}")
                stats = record["stats"] if fixture_rows is None else fixture_rows[fid]
                if fixture_rows is not None and (stats["element"], stats["round"]) != (pid, week):
                    raise ValueError(f"Historical fixture identity mismatch for player {pid}")
                values = {key: float(stats[key]) for key in (*METRICS, "total_points")}
                if (values["minutes"] != mins or not 0 < mins <= 90
                        or any(not isfinite(v) for v in values.values())
                        or any(values[key] < 0 for key in METRICS)
                        or not values["defensive_contribution"].is_integer()):
                    raise ValueError(f"Invalid MY-FPL-DATA observation for player {pid}, fixture {fid}")
                totals = player_totals[pid]
                totals.update(values)
                pos = player["element_type"]
                if pos in (2, 3, 4):
                    totals["hits"] += values["defensive_contribution"] >= (10 if pos == 2 else 12)
                fixture_ids[pid].add(fid)
                covered[fid] += 1
        if any(covered[fid] < 22 for fid in fixtures):
            raise ValueError(f"Incomplete player appearances in historical GW{week}")
    return [
        dict(player_id=pid, current_team_id=roster[pid]["team"],
             position=roster[pid]["element_type"], matches_played=len(fixture_ids[pid]),
             appearance_fixture_ids=sorted(fixture_ids[pid]), points=totals["total_points"],
             defcon_threshold_hits=totals["hits"], defcon_appearances=len(fixture_ids[pid]),
             **{key: totals[key] for key in METRICS})
        for pid, totals in player_totals.items()
    ]


def build_player_reports(bootstrap, fixtures, master, directory):
    gw = master["start_gameweek"]
    period = reporting_period(bootstrap, [f for f in fixtures if f.get("event") and f["event"] < gw])
    if period["target_gameweek"] != gw:
        raise ValueError("Day 1 player reports do not match the next official deadline")
    archive, digest = read_observation_archive(directory, period, gw)
    players = bootstrap["elements"]
    observations = season_observations(bootstrap, period, archive)
    defcon = build_defcon_player_stats(players, observations)["rows"]
    xg = build_xg_player_stats(players, observations)["rows"]
    xpts = sorted(
        (r for r in master["tables"]["player_gameweek"]
         if r["gameweek"] == gw and r["coverage"] == "complete" and r["expected_minutes"] > 0),
        key=lambda r: (-r["analytical_xpts"], -r["expected_minutes"], r["player_id"]),
    )
    roster = {p["id"]: p for p in players}
    clubs = {t["id"]: t for t in bootstrap["teams"]}
    opponents = defaultdict(list)
    for f in fixtures:
        if f.get("event") != gw:
            continue
        opponents[f["team_h"]].append(f"{clubs[f['team_a']]['short_name']} (H)")
        opponents[f["team_a"]].append(f"{clubs[f['team_h']]['short_name']} (A)")

    def featured(rows, metric):
        result = []
        for row in rows[:FEATURED_PLAYERS]:
            p = roster[row["player_id"]]
            club = clubs[p["team"]]
            result.append({
                "id": p["id"], "name": p["web_name"], "teamId": club["id"],
                "club": full_club_name(club, speech=True), "position": POSITION[p["element_type"]],
                "price": p["now_cost"] / 10, "photoCode": p["code"],
                "clubLogo": f"https://resources.premierleague.com/premierleague/badges/100/t{club['code']}.png",
                "value": row[metric], "details": row,
            })
        if not result:
            raise ValueError(f"No verified players for the Day 1 {metric} slide")
        return result

    forecasts = featured(xpts, "analytical_xpts")
    horizon = gameweek_horizon(gw)
    selected_ids = {player["id"] for player in forecasts}
    weeks = {
        (row["player_id"], row["gameweek"]): row
        for row in master["tables"]["player_gameweek"]
        if row["player_id"] in selected_ids and row["gameweek"] in horizon
    }
    for player in forecasts:
        player["matchups"] = " + ".join(opponents[player["teamId"]])
        player["forecastRun"] = [
            {"gameweek": week, "coverage": row["coverage"], "value": row["analytical_xpts"]}
            for week in horizon
            for row in (weeks[player["id"], week],)
        ]
    return {
        "gameweek": gw, "history": period["range"], "throughGameweek": period["gameweek"],
        "provisional": period["provisional"], "fixtureCount": period["fixture_count"],
        "archiveSha256": digest, "forecastSha256": master["forecast_sha256"],
        "slides": [
            {"key": "defcon", "players": featured(defcon, "defcon_hit_rate_pct")},
            {"key": "xg", "players": featured(xg, "expected_goals_per90")},
            {"key": "xpts", "players": forecasts},
        ],
    }
