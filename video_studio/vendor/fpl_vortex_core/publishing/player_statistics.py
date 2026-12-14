"""Official, settled-only player tables; live market values are separately time-stamped."""
from argparse import ArgumentParser
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from hashlib import sha256
from pathlib import Path
from statistics import mean, pvariance
from tempfile import NamedTemporaryFile
import csv
import io
import json
import os

from ..ingestion.gameweek_clock import classify
from ..ingestion.official_team_feed import BASE, checked_response, coherent_pair, coherent_schedule, fetch
from ..ingestion.point_in_time import instant
from ..ingestion.settled_player_lines import fixture_lines, RECONCILED_SCORE_COUNTS

POSITIONS = {1: "GK", 2: "DEF", 3: "MID", 4: "FWD"}
COUNTS = """minutes starts total_points goals_scored assists clean_sheets goals_conceded tackles
clearances_blocks_interceptions recoveries defensive_contribution bonus bps saves penalties_saved
penalties_missed own_goals yellow_cards red_cards""".split()
DECIMALS = """expected_goals expected_assists expected_goal_involvements expected_goals_conceded
influence creativity threat ict_index""".split()
TOTALS = tuple(COUNTS + DECIMALS)
SIGNED = {"total_points", "bps"}
RATE = tuple(k for k in TOTALS if k not in ("minutes", "starts")) + ("goal_involvements",)
# Do not substitute an unrelated metric or coerce an absent provider cell to zero.
UNAVAILABLE = {
    "non_penalty_expected_goals": "requires complete player penalty-attempt xG evidence",
    "shots": "no validated complete current player match source",
    "shots_on_target": "no validated complete current player match source",
    "expected_goals_on_target": "requires complete player post-shot data",
    "box_touches": "no validated complete current player match source",
    "penalties_scored": "requires complete verified penalty events",
    "penalties_attempted": "requires complete verified penalty events",
    "chances_created": "no validated complete current player match source",
    "crosses": "total crosses not established; accurate crosses are a different stat",
    "expected_goals_on_target_faced": "requires complete keeper-level post-shot data",
    "expected_goals_on_target_minus_goals": "requires verified comparable keeper goals attribution",
}
UNAVAILABLE_RATE = tuple(k for k in UNAVAILABLE if k not in ("penalties_scored", "penalties_attempted"))
HISTORY_MAX_AGE = timedelta(hours=24)
VERSION = 1


def decimal(value, name, minimum=0, maximum=100_000, nullable=False):
    if value is None and nullable:
        return None
    if type(value) not in (int, float, str):
        raise ValueError(f"Invalid numeric field: {name}")
    try:
        result = Decimal(str(value))
    except InvalidOperation as error:
        raise ValueError(f"Invalid numeric field: {name}") from error
    if not result.is_finite() or not minimum <= result <= maximum:
        raise ValueError(f"Nonfinite or out-of-range field: {name}")
    return result


def integer(value, name, minimum=0, maximum=1_000_000_000):
    if type(value) is not int or not minimum <= value <= maximum:
        raise ValueError(f"Invalid integer field: {name}")
    return value


def label(value, field, maximum=256):
    if not isinstance(value, str) or not 0 < len(value.strip()) <= maximum or not value.isprintable():
        raise ValueError(f"Invalid text field: {field}")
    return value


def ratio(value, denom, scale=1):
    return None if not denom else round(float(value / denom * scale), 6)


def keyed(rows):
    by_id = {}
    if not isinstance(rows, list) or not rows:
        raise ValueError("Missing official player records")
    for row in rows:
        pid = integer(row["id"], "player_id", 1)
        if pid in by_id:
            raise ValueError("Duplicate official player ID")
        by_id[pid] = row
    return by_id


def totals(row, fixtures):
    limit = max(0, fixtures)
    data = {k: integer(row[k], k, -100_000 if k in SIGNED else 0,
                       90 * limit if k == "minutes" else limit if k in ("starts", "clean_sheets") else 100_000)
            for k in COUNTS}
    data.update({k: decimal(row[k], k) for k in DECIMALS})
    if (abs(data["expected_goal_involvements"] - data["expected_goals"] - data["expected_assists"]) > Decimal(".0151") * max(1, limit)
            or data["bonus"] > 3 * limit or data["red_cards"] > limit):
        raise ValueError("Inconsistent xGI, bonus or red card count")
    return data


def fixtures_by_club(fixtures, teams, rounds, target):
    upcoming = list(range(target, min(target+5, len(rounds)+1))) if target is not None else []
    data = {club: {gw: [] for gw in upcoming} for club in teams}
    for f in fixtures:
        gw = f["event"]
        if gw not in upcoming:
            continue
        if any(f[k] is not False for k in ("started", "finished")):
            raise ValueError("Future-gameweek fixture already started or finished")
        kickoff = f["kickoff_time"]
        if kickoff is not None and instant(kickoff) < instant(rounds[gw]["deadline_time"]):
            raise ValueError("Upcoming fixture kickoff precedes its deadline")
        for side, other in (("h", "a"), ("a", "h")):
            club, opponent = f["team_"+side], f["team_"+other]
            data[club][gw].append({
                "fixture_id": f["id"], "opponent_team_id": opponent,
                "opponent": label(teams[opponent]["short_name"], "team short name", 12),
                "venue": side.upper(), "kickoff_utc": kickoff,
                "official_difficulty": integer(f["team_"+side+"_difficulty"], "FPL difficulty", 1, 5),
            })
    return {c: [{"gameweek": gw, "fixtures": sorted(rows, key=lambda r: (
                  r["kickoff_utc"] is None, r["kickoff_utc"] or "", r["fixture_id"]))}
                for gw, rows in weeks.items()] for c, weeks in data.items()}


def form_by_event(values, completed):
    points = [values[gw]["total_points"] for gw in completed if gw in values]
    weights = [0.85 ** (len(points)-i-1) for i in range(len(points))]
    out = dict(points_ewma=ratio(sum(p*w for p,w in zip(points, weights)), sum(weights)),
               points_population_variance=round(pvariance(points), 6) if len(points) >= 2 else None,
               observed_gameweeks=len(points))
    for n in (3, 5):
        window = [values[gw] for gw in completed[-n:] if gw in values]
        out[f"last_{n}_observations"] = len(window)
        out[f"last_{n}_points_per_observed_gw"] = ratio(sum(w["total_points"] for w in window), len(window))
        out[f"last_{n}_xgi_per90"] = ratio(sum(w["expected_goal_involvements"] for w in window),
                                         sum(w["minutes"] for w in window), 90)
    return out


def reconcile(boot, fixtures, event_bodies, *, observed):
    rounds, target = coherent_schedule(boot, fixtures, observed=observed)
    clock = classify(rounds, target, fixtures, observed=observed)
    if any(r["status"] == "conflicting_finalization" for r in clock["rounds"]):
        raise ValueError("An official score lock conflicts with its fixture results")
    completed = clock["completed_gameweeks"]
    if set(event_bodies) != set(completed):
        raise ValueError("Settled-event coverage does not match the official clock")
    roster, teams = keyed(boot["elements"]), keyed(boot["teams"])
    by_fixture = {f["id"]: f for f in fixtures}
    next_by_club = fixtures_by_club(fixtures, teams, rounds, target)
    historic, appearances, hits = defaultdict(dict), Counter(), Counter()
    points_by_explain_checks = 0
    for gw in completed:
        event = keyed(event_bodies[gw]["elements"])
        round_size = sum(f["event"] == gw for f in fixtures)
        if round_size and not event.keys() & roster.keys():
            raise ValueError(f"GW{gw} contains no players in the current official roster")
        explained = set()
        for pid, item in event.items():
            stats = totals(item["stats"], round_size)
            lines = list(fixture_lines(item["explain"], by_fixture, gw))
            apps = sum(r["minutes"] > 0 for r in lines)
            explained.update(r["fixture_id"] for r in lines)
            if (sum(r["minutes"] for r in lines) != stats["minutes"]
                    or sum(r["points"] for r in lines) != stats["total_points"]
                    or stats["starts"] > apps or stats["clean_sheets"] > apps):
                raise ValueError(f"Player {pid} GW{gw} history does not reconcile")
            for category in RECONCILED_SCORE_COUNTS:
                if sum(r["score_counts"][category] for r in lines) != stats[category]:
                    raise ValueError(f"Player {pid} GW{gw} {category} explanation does not reconcile")
            historic[pid][gw] = stats
            appearances[pid] += apps
            hits[pid] += sum(r["dc_hit"] for r in lines)
            points_by_explain_checks += 1
        if explained != {f["id"] for f in fixtures if f["event"] == gw}:
            raise ValueError(f"GW{gw} missing fixture explanations")

    # Full season totals agree when no match is awaiting official settlement.
    unresolved = [f for f in fixtures if f["event"] not in completed
                  and (f["started"] is True or f["finished"] is True)]
    partial = bool(unresolved)
    unsettled_club_matches = Counter(club for f in unresolved for club in (f["team_h"], f["team_a"]))
    exact_fields = comparisons = 0
    if not partial:
        exact_fields = len(TOTALS)
    out = []
    for pid, p in sorted(roster.items()):
        club = integer(p["team"], "club", 1, 20)
        position_id = integer(p["element_type"], "position", 1, 4)
        price = integer(p["now_cost"], "price in tenths", 1, 1000)
        change = integer(p["cost_change_start"], "season price move in tenths", -999, 999)
        event_move = p.get("cost_change_event")
        if event_move is not None:
            event_move = integer(event_move, "event price move in tenths", -999, 999)
        if price - change <= 0:
            raise ValueError("Nonpositive starting price")
        votes_in = integer(p["transfers_in_event"], "event transfers in")
        votes_out = integer(p["transfers_out_event"], "event transfers out")
        season_in = integer(p["transfers_in"], "season transfers in")
        season_out = integer(p["transfers_out"], "season transfers out")
        if votes_in > season_in or votes_out > season_out:
            raise ValueError("Event transfers exceed season transfers")
        if p["status"] not in ("a", "d", "i", "s", "u", "n"):
            raise ValueError("Unknown official player status")
        chance = decimal(p["chance_of_playing_next_round"], "availability percent", 0, 100, True)
        pressure = decimal(p.get("price_change_percent"), "price pressure percent", -100_000, 100_000, True)
        # Validate bootstrap even when ongoing matches make reconciliation inappropriate.
        season = totals(p, len(fixtures))
        settled = {k: sum(w[k] for w in historic[pid].values()) for k in TOTALS}
        if not partial:
            for k in TOTALS:
                if settled[k] != season[k]:
                    raise ValueError(f"Player {pid} conflicting official season/event {k}")
                comparisons += 1
        else:
            # Allow only possible contributions from actually started, unsettled matches.
            # A historic transfer can be ambiguous; do not silently inflate the bound
            # or release a truncated settled history as if it were complete.
            maximum = unsettled_club_matches[club]
            for k, cap in (("minutes", 90 * maximum), ("starts", maximum),
                           ("clean_sheets", maximum), ("bonus", 3 * maximum),
                           ("red_cards", maximum)):
                if not 0 <= season[k]-settled[k] <= cap:
                    raise ValueError(f"Player {pid} settled {k} cannot reconcile to unresolved club fixtures")
        settled["appearances"] = appearances[pid]
        settled["goal_involvements"] = settled["goals_scored"] + settled["assists"]
        position = POSITIONS[position_id]
        if hits[pid] > appearances[pid] or (position == "GK" and hits[pid]):
            raise ValueError("Invalid official player DEFCON hit count")
        settled["defcon_hits"] = hits[pid] if position != "GK" else None
        settled.update(dict.fromkeys(UNAVAILABLE))
        per90 = {k: ratio(settled[k], settled["minutes"], 90) for k in RATE}
        per90.update(dict.fromkeys(UNAVAILABLE_RATE))
        out.append({
            "player_id": pid, "player_code": integer(p["code"], "player code", 1),
            "player": label(p["web_name"], "player"), "team_id": club,
            "team": label(teams[club]["short_name"], "team short name", 12),
            "position": position, "photo": label(p["photo"], "photo filename", 96),
            "availability_status": p["status"], "chance_of_playing_next_round_pct": chance,
            "price_gbp_m": price / 10, "ownership_pct": decimal(p["selected_by_percent"], "ownership", 0, 100),
            "price_pressure_pct": pressure, "season_price_delta_gbp_m": change / 10,
            "event_price_delta_gbp_m": event_move / 10 if event_move is not None else None,
            "season_price_delta_pct": ratio(change, price-change, 100),
            "transfers_in_event": votes_in, "transfers_out_event": votes_out,
            "net_transfers_event": votes_in-votes_out, "transfers_in_season": season_in,
            "transfers_out_season": season_out, "net_transfers_season": season_in-season_out,
            "next_five_gameweeks": next_by_club[club], "totals": settled, "per90": per90,
            "minutes_per_appearance": ratio(settled["minutes"], appearances[pid]),
            "points_per_gbp_m": ratio(settled["total_points"], Decimal(price)/10),
            "defcon_hit_pct": ratio(hits[pid], appearances[pid], 100) if position != "GK" else None,
            "form": form_by_event(historic[pid], completed),
        })
    for position in POSITIONS.values():
        qualified = [p for p in out if p["position"] == position and p["totals"]["minutes"] >= 180]
        values = [p["per90"]["total_points"] for p in qualified]
        center, spread = (mean(values), pvariance(values)**.5) if len(values) >= 2 else (0, 0)
        for p in out:
            if p["position"] == position:
                p["form"]["points_per90_position_z"] = ratio(p["per90"]["total_points"]-center, spread) if (
                    spread and p["totals"]["minutes"] >= 180) else None
    if len({p["player_code"] for p in out}) != len(out):
        raise ValueError("Duplicate stable official player code")
    def coverage(first, values):
        counts = {k: 0 for k in first}
        for row in values:
            if set(row) != set(counts):
                raise ValueError("Inconsistent player table columns")
            for key, value in row.items():
                counts[key] += value is not None
        return counts
    covered = {group: coverage(out[0][group], (r[group] for r in out))
               for group in ("totals", "per90", "form")}
    return {"metadata": {"schema_version": VERSION, "season": clock["season"], "next_gameweek": target,
                         "next_deadline_utc": clock["next_deadline_utc"], "settled_gameweeks": completed,
                         "unfinished_gameweeks": clock["unfinished_after_deadline"],
                         "unassigned_fixture_ids": clock["unassigned_fixture_ids"], "live_market_only": True,
                         "player_count": len(out), "event_player_rows": points_by_explain_checks,
                         "season_reconciled_metrics": exact_fields, "season_reconciled_values": comparisons,
                         "season_live_reconciliation": "bounded_unsettled_matches" if partial else "exact",
                         "unavailable_fields": UNAVAILABLE, "non_null_counts": covered},
            "players": out}


def _native(value):
    if isinstance(value, Decimal):
        return float(value)
    raise TypeError("Non-JSON value")


def canonical(item):
    return json.dumps(item, default=_native, allow_nan=False, sort_keys=True,
                      ensure_ascii=False, separators=(",", ":")).encode()


def source_receipt(route, response):
    raw, observed, effective = response
    return {"url": BASE+route, "observed_at": observed.isoformat(),
            "effective_at": effective.isoformat(), "sha256": sha256(raw).hexdigest()}


def capture(*, live_load=fetch, history_load=None, settled_sink=None):
    boot_source, fix_source = coherent_pair(live_load)
    boot, fixtures = json.loads(boot_source[0]), json.loads(fix_source[0])
    observed = max(boot_source[1], fix_source[1])
    rounds, target = coherent_schedule(boot, fixtures, observed=observed)
    clock = classify(rounds, target, fixtures, observed=observed)
    ledger = {r: source_receipt(r, src) for r, src in
              (("bootstrap-static/", boot_source), ("fixtures/", fix_source))}
    events = {}
    history_load = history_load or (lambda r: fetch(r, max_source_age=int(HISTORY_MAX_AGE.total_seconds())))
    for gw in clock["completed_gameweeks"]:
        route = f"event/{gw}/live/"
        src = checked_response(history_load, route, max_age=HISTORY_MAX_AGE)
        last = max((instant(f["kickoff_time"])+timedelta(minutes=90) for f in fixtures
                    if f["event"] == gw), default=instant(rounds[gw]["deadline_time"]))
        if src[2] < last:
            raise ValueError(f"GW{gw} settled response predates the last completed match")
        events[gw] = json.loads(src[0])
        ledger[route] = source_receipt(route, src)
    result = reconcile(boot, fixtures, events, observed=observed)
    generated = datetime.now(timezone.utc)
    if generated - min(boot_source[2], fix_source[2]) > timedelta(minutes=30):
        raise ValueError("Current roster or fixtures expired during refresh")
    if target is not None and generated >= instant(rounds[target]["deadline_time"]):
        raise ValueError("Official deadline crossed during refresh; recapture")
    result["metadata"].update(sources=ledger, generated_at=generated.isoformat(),
                              market_as_of=boot_source[2].isoformat())
    if settled_sink is not None:
        settled_sink.update(events)
    return result


def csv_body(doc):
    out = io.StringIO(newline="")
    def flatten(row):
        values = {}
        for k, v in row.items():
            if isinstance(v, dict):
                values.update({f"{k}_{n}": x for n, x in v.items()})
            elif k == "next_five_gameweeks":
                values[k] = canonical(v).decode()
            elif isinstance(v, str) and v.lstrip().startswith(("=", "+", "-", "@")):
                # Export spreadsheet-safe labels; JSON preserves the original text.
                values[k] = "'" + v
            else:
                values[k] = v
        return values
    rows = [flatten(p) for p in doc["players"]]
    w = csv.DictWriter(out, fieldnames=list(rows[0]))
    w.writeheader()
    w.writerows(rows)
    return out.getvalue().encode()


def _atomic(path, raw):
    with NamedTemporaryFile(dir=path.parent, delete=False) as temp:
        tmp = Path(temp.name)
        try:
            temp.write(raw)
            temp.flush()
            os.fsync(temp.fileno())
            os.replace(tmp, path)
        finally:
            tmp.unlink(missing_ok=True)


def verify_export(destination):
    destination = Path(destination)
    receipt = json.loads((destination/"latest.json").read_bytes())
    bundle = receipt["bundle_sha256"]
    if not isinstance(bundle, str) or len(bundle) != 64 or any(c not in "0123456789abcdef" for c in bundle):
        raise ValueError("Invalid player export pointer")
    bodies = {ext: (destination/bundle/f"player_statistics.{ext}").read_bytes() for ext in ("json", "csv")}
    if sha256(bodies["json"]).hexdigest() != bundle or any(
            sha256(raw).hexdigest() != receipt["files"][ext] for ext, raw in bodies.items()):
        raise ValueError("Player export integrity failure")
    doc = json.loads(bodies["json"])
    if csv_body(doc) != bodies["csv"] or doc["metadata"]["player_count"] != len(doc["players"]):
        raise ValueError("Player CSV differs from canonical JSON")
    return doc


def export(doc, destination):
    destination = Path(destination)
    # Normalize decimal types and key ordering before deriving secondary formats.
    body = canonical(doc)
    doc = json.loads(body)
    flat = csv_body(doc)
    key = sha256(body).hexdigest()
    folder = destination / key
    folder.mkdir(parents=True, exist_ok=True)
    bodies = {"json": body, "csv": flat}
    for ext, raw in bodies.items():
        path = folder/f"player_statistics.{ext}"
        if path.exists() and path.read_bytes() != raw:
            raise ValueError("Existing player bundle content conflicts")
        if not path.exists():
            _atomic(path, raw)
        if path.read_bytes() != raw:
            raise ValueError("Player file read-back differs")
    pointer = {"bundle_sha256": key, "files": {k: sha256(v).hexdigest() for k,v in bodies.items()}}
    _atomic(destination/"latest.json", canonical(pointer))
    if verify_export(destination) != doc:
        raise ValueError("Player bundle read-back differs")
    return pointer


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--verify-only", action="store_true")
    args = parser.parse_args()
    if args.verify_only:
        print(json.dumps(verify_export(args.output)["metadata"], sort_keys=True))
        raise SystemExit(0)
    snapshot = capture()
    result = export(snapshot, args.output)
    print(json.dumps({"result": result, "player_count": snapshot["metadata"]["player_count"],
                      "season": snapshot["metadata"]["season"],
                      "next_gameweek": snapshot["metadata"]["next_gameweek"],
                      "event_player_rows": snapshot["metadata"]["event_player_rows"],
                      "season_reconciled_values": snapshot["metadata"]["season_reconciled_values"]}))
