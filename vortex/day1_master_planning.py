"""Day 1 preview admission for a dated, read-only MY-FPL-DATA planning edition.

A forecast is valid as of its generation time, not a claim that a lineup is final.
This module does not run any model, create a publication, or regenerate an edition.
"""
from __future__ import annotations

import base64
import hashlib
import io
import json
import math
import re
from datetime import datetime
from urllib.parse import quote
from zipfile import BadZipFile, ZipFile

from .day1_master_readiness import COMMIT, _read

MODEL = "VORTEX-V3-LIVE-ROLE-VERIFIED-DEFCON"
DAY = r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)(?:0[1-9]|[12][0-9]|3[01])"
MAX_ZIP = 850_000
MAX_TOTAL = 12_000_000
TABLES = {"player_fixture", "player_gameweek", "player_horizon", "team_fixture", "team_horizon"}
BASE_FILES = {"forecasts/master.json", "forecasts/receipt.json",
         "decisions/decisions.json", "decisions/receipt.json",
         "decisions/plans.parquet", "decisions/picks.parquet",
         *(f"forecasts/{t}.parquet" for t in TABLES)}


def _utc(raw):
    d = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    if d.utcoffset() is None:
        raise ValueError("Forecast clock has no timezone")
    return d


def _sha(raw):
    return hashlib.sha256(raw).hexdigest()


def _json(raw):
    def unique(pairs):
        result = dict(pairs)
        if len(result) != len(pairs):
            raise ValueError("Duplicate JSON field in master edition")
        return result

    def nonfinite(_):
        raise ValueError("Nonfinite value in master edition")

    return json.loads(raw, object_pairs_hook=unique, parse_constant=nonfinite)


def _keyed(rows, key, label):
    out = {}
    for r in rows:
        k = key(r)
        if k in out:
            raise ValueError(f"Duplicate {label} key")
        out[k] = r
    return out


def _quantity(value, *, low=-math.inf, high=math.inf):
    if type(value) not in (int, float) or not math.isfinite(value) or not low <= value <= high:
        raise ValueError("Invalid master forecast number")
    return value


def _fixtures(rows, *, season, target):
    grouped = {}
    for r in rows:
        if r["season"] != season or type(r["gameweek"]) is not int or not target <= r["gameweek"] <= 38:
            raise ValueError("Invalid team fixture identity")
        for name in ("fixture_id", "team_id", "opponent_id"):
            if type(r[name]) is not int or r[name] < 1:
                raise ValueError("Invalid team or fixture identifier")
        _utc(r["kickoff_utc"])
        for name in ("attack_fdr", "defence_fdr", "overall_fdr"):
            _quantity(r[name], low=1, high=5)
        for name in ("projected_goals", "projected_goals_against"):
            _quantity(r[name], low=0)
        for name in ("clean_sheet_probability", "win_probability", "draw_probability", "loss_probability"):
            _quantity(r[name], low=0, high=1)
        if not math.isclose(sum(r[k] for k in ("win_probability", "draw_probability", "loss_probability")), 1, abs_tol=1e-8):
            raise ValueError("Team result probabilities do not reconcile")
        if r["venue"] not in ("H", "A"):
            raise ValueError("Invalid fixture venue")
        sides = grouped.setdefault(r["fixture_id"], {})
        if r["venue"] in sides:
            raise ValueError("Duplicate fixture venue")
        sides[r["venue"]] = r
    for sides in grouped.values():
        if sides.keys() != {"H", "A"}:
            raise ValueError("Missing team fixture side")
        h, a = sides["H"], sides["A"]
        if (h["team_id"], h["opponent_id"], h["gameweek"], _utc(h["kickoff_utc"])) != (
            a["opponent_id"], a["team_id"], a["gameweek"], _utc(a["kickoff_utc"])
        ) or h["team_id"] == a["team_id"]:
            raise ValueError("Conflicting team fixture sides")
    return grouped


def admit(payload, *, season, review, target, deadline, schedule, now):
    """Read ZIP members in memory, validate the edition and compare official target fixtures."""
    if len(payload) > MAX_ZIP:
        raise ValueError("Master planning ZIP exceeds size limit")
    prefix = f"gw{review}_actuals/"
    names = ("player_dimensions", "team_dimensions", "player_fixture_outcomes",
             "player_gameweek_outcomes", "settled_fixtures", "provenance")
    checked = BASE_FILES | {f"{prefix}{name}.json" for name in names}
    expected = checked | {"manifest.json", "README.txt"}
    try:
        with ZipFile(io.BytesIO(payload)) as z:
            info = z.infolist()
            if (len(info) != len(expected) or {v.filename for v in info} != expected
                    or sum(v.file_size for v in info) > MAX_TOTAL):
                raise ValueError("Unexpected planning ZIP members")
            files = {name: z.read(name) for name in expected}
    except (BadZipFile, RuntimeError) as exc:
        raise ValueError("Corrupt master planning ZIP") from exc
    m = _json(files["manifest.json"])
    if (m["schema_version"], m["mode"], m["forecast_model"]) != (
        "vortex-frozen-planning-v1", "explicit_frozen_planning_only", MODEL
    ) or any(m[k] is not False for k in ("live", "automatic_publish", "includes_personal_squad")):
        raise ValueError("Unsupported master planning contract")
    if (m["season"], m["review_gameweek"], m["target_gameweek"], _utc(m["deadline"])) != (
        season, review, target, deadline
    ):
        raise ValueError("Master edition season, gameweek, or deadline does not match")
    if not _utc(m["forecast_calculated_at"]) <= _utc(m["forecast_frozen_at"]) <= now < deadline:
        raise ValueError("Master forecast is future-dated or target deadline passed")
    if set(m["files"]) != checked:
        raise ValueError("Missing or extra checked member")
    for name, ref in m["files"].items():
        if ref != {"bytes":len(files[name]), "sha256":_sha(files[name])}:
            raise ValueError("Master planning member digest mismatch")
    for id_key, path in (("master_sha256","forecasts/master.json"), ("decision_sha256","decisions/decisions.json")):
        if _sha(files[path]) != m[id_key]:
            raise ValueError("Master planning source hash mismatch")
    master = _json(files["forecasts/master.json"])
    decisions = _json(files["decisions/decisions.json"])
    a, b = master["metadata"], decisions["metadata"]
    if (a["selected_math"]["player_forecast"] != MODEL
        or (a["season"], a["gameweek"], _utc(a["target_deadline"])) != (season, target, deadline)
        or (b["season"], b["gameweek"], _utc(b["target_deadline"])) != (season, target, deadline)
        or b["source_edition_sha256"] != m["master_sha256"]
        or a["fixture_generated_at"] != m["forecast_calculated_at"]
        or a["original_forecast_frozen_at"] != m["forecast_frozen_at"]):
        raise ValueError("Forecast, decision, and manifest identities disagree")
    tables = master["tables"]
    if set(tables) != TABLES:
        raise ValueError("Unsupported forecast tables")
    tf = _fixtures(tables["team_fixture"], season=season, target=target)
    target_schedule = {(fid, sides["H"]["team_id"], sides["A"]["team_id"], _utc(sides["H"]["kickoff_utc"]))
                       for fid, sides in tf.items() if sides["H"]["gameweek"] == target}
    official = [(f["id"], f["team_h"], f["team_a"], _utc(f["kickoff_time"]))
                for f in schedule if f.get("event") == target]
    if not official or len(official) != len({x[0] for x in official}) or target_schedule != set(official):
        raise ValueError("Target fixtures have changed or are incomplete; refresh the master edition")
    pf = _keyed(tables["player_fixture"], lambda r: (r["fixture_id"], r["player_id"]), "player fixture")
    pg = _keyed(tables["player_gameweek"], lambda r: r["player_id"], "player gameweek")
    totals = {i: [] for i in pg}
    for (fid, player), row in pf.items():
        sides = tf.get(fid, {})
        canonical = pg.get(player)
        if (not canonical or row["season"] != season
            or (row["team_id"],row["position"]) != (canonical["team_id"],canonical["position"])
            or not any(s["team_id"]==row["team_id"] and s["gameweek"]==row["gameweek"] for s in sides.values())):
            raise ValueError("Player forecast and fixture do not reconcile")
        _quantity(row["analytical_xpts"])
        _quantity(row["expected_minutes"], low=0, high=90)
        if row["gameweek"] == target:
            totals[player].append(row)
    actuals = {name: _json(files[f"{prefix}{name}.json"]) for name in names}
    roster = _keyed(actuals["player_dimensions"], lambda r: r["player_id"], "player identity")
    if set(pg) != set(roster):
        raise ValueError("Incomplete player gameweek coverage")
    provenance = actuals["provenance"]
    if ((provenance["season"], provenance["exported_gameweek"]) != (season, review)
        or provenance["settlement_sha256"] != m["settlement_sha256"]
        or provenance["source_sha256"] != a["source_sha256"]["official_schedule"]):
        raise ValueError("Review and forecast edition identities do not reconcile")
    for p, row in pg.items():
        if (row["season"],row["gameweek"],row["team_id"],row["position"]) != (
            season,target,roster[p]["team_id"],roster[p]["position"]
        ):
            raise ValueError("Invalid player gameweek identity")
        rows = totals[p]
        expected = {fid for fid, h, a, _ in official if row["team_id"] in (h,a)}
        if row["fixture_count"] != len(rows) or {r["fixture_id"] for r in rows} != expected:
            raise ValueError("Blank or double gameweek forecast coverage differs")
        for k in ("analytical_xpts", "expected_minutes", "expected_goals", "expected_assists"):
            if not math.isclose(_quantity(row[k]), math.fsum(_quantity(r[k]) for r in rows), abs_tol=1e-8):
                raise ValueError("Player gameweek totals differ from fixture rows")
    for name in ("player_gameweek_outcomes","player_fixture_outcomes","settled_fixtures"):
        if not actuals[name] or any((r["season"],r["gameweek"]) != (season,review) for r in actuals[name]):
            raise ValueError("Missing or mixed actual results")
    return {"manifest":m, "forecasts":master, "decisions":decisions, "actuals":actuals}


def latest(token, *, season, review, target, deadline, schedule, now, read=_read):
    """Find same-gameweek editions; pin Git SHA and rank by verified timestamp."""
    if (not token or not re.fullmatch(r"[0-9]{4}-[0-9]{2}",season)
        or type(target) is not int or type(review) is not int or not 1 <= review < target <= 38):
        raise ValueError("Invalid Day 1 planning request")
    prefix = f"refs/heads/planning/{season}-gw{target}-v3-"
    refs = read("/git/matching-refs/" + quote(prefix.removeprefix("refs/"), safe="/"), token)
    if not isinstance(refs,list) or len(refs)>32:
        raise ValueError("Invalid or ambiguous master planning ref listing")
    editions = []
    validation_errors = []
    for r in refs:
        label, obj = r["ref"], r["object"]
        day = label.removeprefix(prefix)
        if not label.startswith(prefix) or not re.fullmatch(DAY,day):
            continue
        sha = obj["sha"]
        if obj["type"]!="commit" or not COMMIT.fullmatch(sha):
            raise ValueError("Master planning ref is not an immutable Git commit")
        path = f"consumer/planning/{season}/GW{target}-{day}/FPL-Vortex-{season}-GW{target}-V3-{day.title()}.zip"
        try:
            record = read(f"/contents/{path}?ref={sha}", token, max_bytes=1_250_000)
            if record["path"] != path or record["type"] != "file" or record["encoding"] != "base64":
                raise ValueError("Unexpected master planning file")
            raw = base64.b64decode("".join(record["content"].split()),validate=True)
            if (len(raw)!=record["size"] or
                hashlib.sha1(f"blob {len(raw)}\0".encode()+raw).hexdigest() != record["sha"]):
                raise ValueError("Master planning Git digest mismatch")
            result = admit(raw,season=season, review=review,target=target,deadline=deadline,
                           schedule=schedule,now=now)
            result["commit"] = sha
            editions.append(result)
        except (KeyError, TypeError, ValueError) as exc:
            validation_errors.append(exc)
    if not editions:
        if validation_errors:
            raise ValueError("No compatible MY-FPL-DATA planning edition passed validation") from validation_errors[0]
        raise ValueError("No MY-FPL-DATA planning edition for the official target gameweek")
    times = {}
    for release in editions:
        calculated = _utc(release["manifest"]["forecast_calculated_at"])
        frozen = _utc(release["manifest"]["forecast_frozen_at"])
        key = calculated, frozen
        if key in times and release["manifest"]["master_sha256"] != times[key]["manifest"]["master_sha256"]:
            raise ValueError("Conflicting master editions for one timestamp")
        times[key] = release
    return times[max(times)]
