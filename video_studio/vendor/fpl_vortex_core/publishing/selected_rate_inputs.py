"""Original current-season player rates from a pinned FPL Core data checkout.

Only the observed matching current-season rate scope is exercised. This is
private model-input evidence, not a claim of full live model equivalence.
"""
from __future__ import annotations

import argparse
from collections import defaultdict
import csv
from datetime import datetime, timezone
from hashlib import sha256
import io
import json
from math import isfinite
from pathlib import Path
import re
import subprocess
import tempfile

from ..adapters.day3_player_rates import player_rates
from ..benchmark.fdr_cycle import canonical
from ..ingestion.point_in_time import instant
from . import v3_input_bundle

PIN = "4436a0e074901c5fa0fa663c03da85f541afeb47"


def integer(value):
    x = float(value)
    if not isfinite(x) or not x.is_integer():
        raise ValueError("Invalid integer source field")
    return int(x)


def stamp(value):
    x = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if x.tzinfo is None:
        x = x.replace(tzinfo=timezone.utc)
    return x.astimezone(timezone.utc)


def match_key(gw, home, away, kickoff, hs, a_s):
    return (integer(gw), integer(home), integer(away), stamp(kickoff),
            integer(hs), integer(a_s))



def reconcile_penalty_ids(shots, match_stats, id_map):
    """Recover blank shot IDs only from uniquely reconcilable penalty counts."""
    groups = defaultdict(list)
    for row in shots:
        if row["situation"].lower() == "penalty":
            groups[row["match_id"]].append(row)
    recovered = []
    for mid, penalties in groups.items():
        if not any(not row["player_id"] for row in penalties):
            continue
        remaining = {}
        for row in match_stats:
            if row["match_id"] != mid:
                continue
            pid = integer(row["player_id"])
            if pid in remaining:
                raise ValueError(f"Duplicate player match statistics: {mid}")
            counts = {kind: integer(row[field] or 0) for kind, field in
                      (("goal", "penalties_scored"), ("miss", "penalties_missed"))}
            if min(counts.values()) < 0:
                raise ValueError(f"Negative penalty count: {mid}")
            remaining[pid] = counts

        def outcome(row):
            value = row["outcome"].lower()
            if value == "goal":
                return "goal"
            if value in {"post", "miss", "saved", "blocked", "attemptsaved", "missed"}:
                return "miss"
            raise ValueError(f"Unrecognized penalty outcome: {mid} {value}")

        unknown = defaultdict(list)
        for row in penalties:
            kind = outcome(row)
            if not row["player_id"]:
                unknown[kind].append(row)
                continue
            pid = integer(row["player_id"])
            if pid not in id_map or pid not in remaining or remaining[pid][kind] <= 0:
                raise ValueError(f"Penalty counts disagree with identified shot: {mid}")
            remaining[pid][kind] -= 1
        for kind in ("goal", "miss"):
            candidates = {pid: counts[kind] for pid, counts in remaining.items() if counts[kind]}
            missing = unknown[kind]
            if sum(candidates.values()) != len(missing) or (missing and len(candidates) != 1):
                raise ValueError(f"Ambiguous or inconsistent unmapped penalty: {mid} {kind}")
            if missing:
                pid = next(iter(candidates))
                if pid not in id_map:
                    raise ValueError(f"Unmapped penalty player: {mid}")
                for row in missing:
                    row["player_id"] = str(pid)
                    recovered.append(dict(match_id=mid, shot_index=integer(row["shot_index"]),
                                          player_id=pid, source="player_match_penalty_counts"))
    return recovered


def compute(root, *, players, fixtures, season, cutoff, settled_gameweeks, include_observations=False):
    if not re.fullmatch(r"20[0-9]{2}-[0-9]{2}", season):
        raise ValueError("Invalid season")
    year = int(season[:4])
    if int(season[-2:]) != (year + 1) % 100:
        raise ValueError("Invalid season identity")
    root = Path(root) / "data" / f"{year}-{year+1}"
    hashes = {}
    def read(relative, required):
        raw = (root / relative).read_bytes()
        hashes[relative] = sha256(raw).hexdigest()
        reader = csv.DictReader(io.StringIO(raw.decode("utf-8-sig")))
        if not set(required) <= set(reader.fieldnames or []):
            raise ValueError(f"Missing provider columns: {relative}")
        return list(reader)

    id_map = {}
    for row in read("players.csv", ("player_id", "player_code", "position")):
        pid, code = integer(row["player_id"]), integer(row["player_code"])
        if pid <= 0 or code <= 0 or pid in id_map:
            raise ValueError("Invalid or duplicate provider player identity")
        id_map[pid] = (code, row["position"])
    roster = {p["player_code"]: p["position"] for p in players}
    if len(roster) != len(players):
        raise ValueError("Duplicate official stable player code")
    for p in players:
        match = id_map.get(p["player_id"])
        if match is not None and match[0] != p["player_code"]:
            raise ValueError("Provider and official player IDs disagree")

    expected = {match_key(f["gameweek"], f["home_code"], f["away_code"], f["kickoff_time"],
                          f["home_score"], f["away_score"]): f["fixture_id"] for f in fixtures}
    if len(expected) != len(fixtures) or set(settled_gameweeks) != {k[0] for k in expected}:
        raise ValueError("Invalid official settled fixture coverage")
    used, all_matches, all_shots, coverage = set(), [], [], set()
    roles, team_matches = [], []
    excluded_player_rows = excluded_shots = 0
    recovered_penalty_ids = []
    limit = instant(cutoff)

    for gw in sorted(settled_gameweeks):
        folder = f"By Gameweek/GW{gw}"
        dates = {}
        for row in read(folder+"/matches.csv", ("match_id","tournament","finished","kickoff_time",
                  "home_team","away_team","home_score","away_score","gameweek")):
            mid = row["match_id"]
            if "-prem-" not in mid.lower():
                continue
            if row["finished"].lower() != "true":
                continue
            key = match_key(row["gameweek"], row["home_team"], row["away_team"],
                            row["kickoff_time"], row["home_score"], row["away_score"])
            if key not in expected or key in used or mid in dates or key[0] != gw or key[3] >= limit:
                raise ValueError(f"Provider fixture does not reconcile: GW{gw} {mid}")
            used.add(key)
            dates[mid] = key[3].isoformat()
            if include_observations:
                team_matches.append(dict(row))
        if set(dates) == set() and any(k[0] == gw for k in expected):
            raise ValueError(f"Missing provider fixtures in GW{gw}")

        # The original kernel normalizes sparse numerical cells to zero.
        # Preserve its existing semantics, but require match and shot coverage.
        match_rows, shot_rows = defaultdict(int), defaultdict(int)
        match_stats = read(folder+"/playermatchstats.csv", ("match_id","player_id","minutes_played","xg","xa","saves",
                           "penalties_scored","penalties_missed"))
        for row in match_stats:
            mid = row["match_id"]
            if mid not in dates:
                continue
            pid = integer(row["player_id"])
            if pid not in id_map:
                excluded_player_rows += 1
                continue
            code, position = id_map[pid]
            match_rows[mid] += 1
            all_matches.append(dict(season_label=season, match_id=mid, player_code=code,
                historical_position=position, match_date=dates[mid], gameweek=gw,
                **{k: float(row[k] or 0) for k in ("minutes_played","xg","xa","saves")}))
            if include_observations:
                mins = float(row["minutes_played"] or 0)
                start = row.get("start_min")
                if mins == 0 or start not in (None, ""):
                    roles.append(dict(player_code=code, match_date=dates[mid], match_id=mid,
                                      minutes_played=mins, is_starting=bool(mins > 0 and float(start)==0)))
        shots = [r for r in read(folder+"/shots.csv", ("match_id","player_id","shot_index","situation","xg","outcome"))
                 if r["match_id"] in dates]
        recovered_penalty_ids.extend(reconcile_penalty_ids(shots, match_stats, id_map))
        for row in shots:
            mid = row["match_id"]
            if mid not in dates:
                continue
            shot_rows[mid] += 1
            pid = integer(row["player_id"]) if row["player_id"] else None
            if pid not in id_map:
                if row["situation"].lower() == "penalty":
                    raise ValueError(f"Unmapped penalty: {mid}")
                excluded_shots += 1
                continue
            all_shots.append(dict(season_label=season, match_id=mid, player_code=id_map[pid][0],
                shot_index=integer(row["shot_index"]), situation=row["situation"], xg=float(row["xg"] or 0)))
        for mid in dates:
            if not match_rows[mid] or not shot_rows[mid]:
                raise ValueError(f"Missing match or shot ledger: {mid}")
            coverage.add((season,mid))

    if used != set(expected) or not expected:
        raise ValueError("Provider does not cover every official settled fixture")
    rates = player_rates(all_matches, all_shots, shot_coverage=coverage,
                         roster=roster, cutoff=cutoff)
    evidence = dict(scope="private_original_current_season_rate_inputs",
                       fixtures=len(used), player_match_rows=len(all_matches),
                       shot_rows=len(all_shots), excluded_unmapped_player_rows=excluded_player_rows,
                       excluded_unmapped_nonpenalty_shots=excluded_shots,
                       recovered_penalty_ids=recovered_penalty_ids, source_sha256=hashes)
    if include_observations:
        penalty = defaultdict(float)
        for row in all_shots:
            if row["situation"].lower()=="penalty":
                penalty[row["match_id"],row["player_code"]] += row["xg"]
        for row in all_matches:
            row["penalty_xg"] = penalty[row["match_id"],row["player_code"]]
        evidence.update(player_match_rows_raw=all_matches, role_rows=roles, team_matches=team_matches)
    return rates,evidence


def generate(root, bundle, output):
    root, bundle, output = map(Path, (root, bundle, output))
    revision = subprocess.check_output(["git","-C",str(root),"rev-parse","HEAD"],text=True).strip()
    if revision != PIN:
        raise ValueError("Unexpected original core source revision")
    if subprocess.check_output(["git","-C",str(root),"status","--porcelain"], text=True).strip():
        raise ValueError("Provider checkout is not clean")
    initial = json.loads((bundle/"receipt.json").read_bytes())
    receipt = v3_input_bundle.verify(bundle, season=initial["season"], gameweek=initial["gameweek"])
    players = json.loads((bundle/"players.json").read_bytes())
    fixtures = json.loads((bundle/"settled_fixtures.json").read_bytes())
    rates, evidence = compute(root, players=players, fixtures=fixtures, season=receipt["season"],
                              cutoff=receipt["cutoff"], settled_gameweeks=receipt["settled_gameweeks"])
    if output.exists():
        raise ValueError("Choose a new rate output directory")
    raw = canonical(rates)
    report = dict(evidence, source_commit=revision, snapshot_id=receipt["snapshot_id"],
                  season=receipt["season"], gameweek=receipt["gameweek"], cutoff=receipt["cutoff"],
                  player_count=len(rates), rates_sha256=sha256(raw).hexdigest(),
                  production_release_enabled=False, forecast_recomputed=False)
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        path = Path(tmp)/"rates"
        path.mkdir()
        (path/"player_rates.json").write_bytes(raw)
        (path/"receipt.json").write_bytes(canonical(report))
        if (path/"player_rates.json").read_bytes() != raw:
            raise ValueError("Rate export readback differs")
        path.rename(output)
    print(f"Calculated original player rates for {len(rates)} players over {report['fixtures']} reconciled fixtures; no production release.")
    return report


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for flag in ("core-root","bundle","output"):
        cli.add_argument("--"+flag, required=True, type=Path)
    a = cli.parse_args()
    generate(a.core_root, a.bundle, a.output)
