"""Last settled round's observed team xG minus pre-kickoff market estimate."""
from collections import defaultdict
from math import fsum, isfinite
from types import SimpleNamespace

from .market_coverage import recover
from .schedule import instant
from .temporal import validate_timing


def _xg_pair(row):
    values = tuple(row.get(k) for k in ("home_xg", "away_xg"))
    if all(type(v) in (int, float) and isfinite(v) and v >= 0 for v in values):
        return values
    return None


def compare(teams, events, fixtures, observations, snapshots, now, config, normalise):
    """Read existing checksum-verified odds snapshots only. No network or model fallback."""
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
    receipts = []
    if snapshots is not None and actuals and cutoff < now:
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
    comparisons = {}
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
                deltas=deltas, matches=list(comparisons.values()))
