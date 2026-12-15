"""Last settled round's observed team xG minus pre-kickoff market estimate."""
import csv
from collections import defaultdict
from datetime import datetime
from io import StringIO
from math import fsum, isfinite
from types import SimpleNamespace
from zoneinfo import ZoneInfo

from .market_coverage import ALIASES, recover
from .odds import devig
from .schedule import instant
from .temporal import validate_timing


def _xg_pair(row):
    values = tuple(row.get(k) for k in ("home_xg", "away_xg"))
    if all(type(v) in (int, float) and isfinite(v) and v >= 0 for v in values):
        return values
    return None


def closing_url(events):
    """Use the official first deadline's year, including a winter refresh."""
    start = min(instant(row["deadline_time"]).year for row in events)
    return f"https://www.football-data.co.uk/mmz4281/{start % 100:02d}{(start + 1) % 100:02d}/E0.csv"


def closing_rates(raw, teams, games, config, normalise):
    """Reconstruct only documented average pre-match closing 1X2 and totals."""
    from .market_board import infer

    if not raw or len(raw) > 2_000_000:
        return {}
    def name(value):
        text = normalise(value)
        aliases = {**ALIASES, "nott m forest": "nottm forest", "nottingham forest": "nottm forest", "man united": "man utd"}
        return "".join(c for c in aliases.get(text, text).casefold() if c.isalnum())
    # Normalise documentary source labels; require the same match score and UK-time kickoff.
    teams_by_id = {t["id"]: name(t["name"]) for t in teams}
    keys = {(teams_by_id[g["team_h"]], teams_by_id[g["team_a"]],
             instant(g["kickoff_time"]), g["team_h_score"], g["team_a_score"]): g["id"]
            for g in games}
    prices = defaultdict(list)
    try:
        rows = csv.DictReader(StringIO(raw.decode("utf-8-sig")))
        for row in rows:
            if row.get("Div") != "E0":
                continue
            try:
                kickoff = datetime.strptime(row["Date"]+" "+row["Time"], "%d/%m/%Y %H:%M")
                kickoff = kickoff.replace(tzinfo=ZoneInfo("Europe/London"))
                key = (name(row["HomeTeam"]), name(row["AwayTeam"]), kickoff,
                       int(row["FTHG"]), int(row["FTAG"]))
                fid = keys.get(key)
                if fid is None:
                    continue
                odds = [float(row[k]) for k in ("AvgCH", "AvgCD", "AvgCA", "AvgC>2.5", "AvgC<2.5")]
                if not all(isfinite(v) and v > 1 for v in odds):
                    prices[fid].append(None)
                    continue
            except (ValueError, TypeError, KeyError, OverflowError):
                continue
            prices[fid].append(dict(probabilities=devig(odds[:3]).tolist()+[float(devig(odds[3:])[0])],
                                    total_line=2.5))
    except (UnicodeError, csv.Error):
        return {}
    return {fid: result for fid, quotes in prices.items() if len(quotes)==1 and quotes[0] is not None
            if (result := infer(quotes[0], config["probability"], config["market"])) is not None}


def compare(teams, events, fixtures, observations, snapshots, now, config, normalise, *, closing=None):
    """Prefer a complete closing-odds edition; otherwise use a complete local odds archive."""
    from .market_board import build

    by_week = defaultdict(list)
    for fixture in fixtures:
        by_week[fixture.get("event")].append(fixture)
    eligible = [e for e in events if e.get("finished") and e.get("data_checked")
                and by_week[e["id"]]
                and all(g.get("finished") and g.get("kickoff_time")
                        for g in by_week[e["id"]])]
    if not eligible:
        return dict(gameweek=None, covered=0, expected=0, deltas={})
    event = max(eligible, key=lambda e: e["id"])
    games = by_week[event["id"]]
    cutoff = min(instant(event["deadline_time"]),
                 *(instant(g["kickoff_time"]) for g in games))
    actual_lookup = defaultdict(list)
    for row in observations:
        try:
            key = (row["home"], row["away"], instant(row["kickoff"]),
                   row["home_goals"], row["away_goals"])
            actual_lookup[key].append(_xg_pair(row))
        except (KeyError, ValueError, TypeError):
            continue
    actuals = {}
    for g in games:
        key = (g["team_h"], g["team_a"], instant(g["kickoff_time"]),
               g["team_h_score"], g["team_a_score"])
        hits = actual_lookup.get(key, ())
        if len(hits) == 1 and hits[0] is not None:
            actuals[g["id"]] = hits[0]
    market_source = None
    comparisons = {}
    if closing is not None and actuals and cutoff < now:
        try:
            close = closing_rates(closing(closing_url(events)), teams, games, config, normalise)
        except (OSError, RuntimeError, ValueError):
            close = {}
        for g in games:
            fid = g["id"]
            if fid in actuals and fid in close:
                xh, xa = actuals[fid]
                comparisons[fid] = dict(fixture_id=fid, home=g["team_h"], away=g["team_a"],
                                        home_delta=xh-close[fid]["home_goals"],
                                        away_delta=xa-close[fid]["away_goals"])
        if len(comparisons) == len(games):
            market_source = "Football-Data.co.uk closing consensus"
    best_closing = comparisons
    if market_source is None:
        comparisons = {}
    receipts = []
    if market_source is None and snapshots is not None and actuals and cutoff < now:
        for path in (snapshots.root / "observations").glob("*.json"):
            try:
                receipt = snapshots.receipt(path.stem)
                if receipt.get("name") != "market_odds":
                    continue
                stamp = validate_timing(receipt)
                if (stamp < cutoff
                        and (cutoff - stamp).total_seconds() <= 7 * 86400
                        and receipt.get("availability_evidence") == "observed_fetch"):
                    receipts.append((stamp, path.stem, receipt))
            except (OSError, ValueError, KeyError, TypeError):
                continue
    # Restore the schedule state as known before kickoff solely for the market parser.
    # The actuals index is joined afterwards and cannot affect the estimates.
    targets = [dict(g, started=False, finished=False) for g in games if g["id"] in actuals]
    pre_event = dict(event, finished=False)
    for observed_at, receipt_id, receipt in sorted(receipts, key=lambda r: (r[0], r[1]), reverse=True):
        remaining = [g for g in targets if g["id"] not in comparisons]
        if not remaining:
            break
        try:
            feed = SimpleNamespace(data=snapshots.read(receipt), stale=False)
            quotes, _ = recover(feed, teams, remaining, observed_at, config["market"], normalise)
            historic = build(teams, [pre_event], remaining, quotes, observed_at, config)
        except (OSError, ValueError, TypeError, KeyError):
            continue
        for row in historic["matches"]:
            estimate = row["estimate"]
            if estimate is None:
                continue
            fid = row["fixture_id"]
            xh, xa = actuals[fid]
            comparisons[fid] = dict(fixture_id=fid, home=row["home"], away=row["away"],
                                    home_delta=xh-estimate["home_goals"],
                                    away_delta=xa-estimate["away_goals"],
                                    observed_at=observed_at.isoformat(), receipt_id=receipt_id)
    if market_source is None and len(comparisons) == len(games):
        market_source = "Archived pre-deadline market odds"
    if market_source is None:
        # Never mix closing and earlier prices in the same league comparison.
        return dict(gameweek=event["id"], covered=max(len(comparisons), len(best_closing)),
                    expected=len(games), deltas={}, source=None)
    expected = defaultdict(int)
    matched = defaultdict(list)
    for g in games:
        for side in ("home", "away"):
            team = g["team_h" if side == "home" else "team_a"]
            expected[team] += 1
            if g["id"] in comparisons:
                matched[team].append(comparisons[g["id"]][side + "_delta"])
    deltas = {str(team): fsum(rows) for team, rows in matched.items()
              if len(rows) == expected[team]}
    return dict(gameweek=event["id"], covered=len(comparisons), expected=len(games),
                deltas=deltas, matches=list(comparisons.values()), source=market_source)
