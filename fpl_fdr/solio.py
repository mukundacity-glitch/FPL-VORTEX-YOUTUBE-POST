"""Independent Solio Analytics fallback for the existing Market Edge slide only."""
from copy import deepcopy
from datetime import timedelta
import math

from .schedule import instant

URL = "https://fpl.solioanalytics.com/api/data/latest"


def projections(board, boot, fixtures, data, now):
    gw = board["gameweek"]
    stamp = instant(data["generatedAt"])
    deadline = instant(next(e["deadline_time"] for e in boot["events"] if e["id"] == gw))
    if (data["gameweek"] != gw or instant(data["deadlineIso"]) != deadline or now >= deadline
            or not timedelta() <= now - stamp <= timedelta(hours=5)):
        raise ValueError("Wrong round or expired Solio edition")
    teams = {t["id"]: t for t in boot["teams"]}
    games = [f for f in fixtures if f.get("event") == gw]
    if (not games or len(games) != len(board["matches"]) or
            any(f.get("started") or f.get("finished") or not f.get("kickoff_time")
                or instant(f["kickoff_time"]) <= now for f in games)):
        raise ValueError("Incomplete pre-match schedule")
    index = {}
    for f in games:
        for home in (True, False):
            tid, opp = (f["team_h"], f["team_a"]) if home else (f["team_a"], f["team_h"])
            if tid in index:
                raise ValueError("Cannot split double-gameweek projections")
            index[tid] = (teams[opp]["short_name"], home, opp)
    names = {t["name"]: t["id"] for t in teams.values()}
    rates, direct, listed = {}, {}, {}
    for r in data["bestCleanSheets"] + data["bestAttackingFixtures"]:
        tid = names[{"Leeds United": "Leeds"}.get(r["team"], r["team"])]
        code, home, opp = index[tid]
        if r["fixtures"] != [{"opponent": code, "isHome": home}]:
            raise ValueError("Opponent or venue mismatch")
        for key, value in ((tid, r["prGoalsFor"]), (opp, r["prGoalsAgainst"])):
            if not 0 < value < 10 or not math.isclose(rates.setdefault(key, value), value):
                raise ValueError("Invalid or inconsistent goals")
        if not math.isclose(math.exp(-rates[opp]), r["csProb"], abs_tol=1e-6):
            raise ValueError("Inconsistent clean sheet probability")
        listed[r["team"]] = dict(fixture=("vs " if home else "@ ") + code,
                                 code=teams[tid]["short_name"], goals=f"{rates[tid]:.2f}")
        direct[tid] = r["csProb"]
    if rates.keys() != index.keys():
        raise ValueError("Solio rankings omit a fixture")
    out = deepcopy(board)
    for g in out["matches"]:
        h, a = g["home"], g["away"]
        x, y = rates[h], rates[a]
        score = [math.floor(x), math.floor(y)]
        probability = math.prod(math.exp(-v)*v**k/math.factorial(k) for v,k in zip((x,y),score))
        g.update(estimate=dict(home_goals=x, away_goals=y, home_cs=direct.get(h, math.exp(-y)),
                               away_cs=direct.get(a, math.exp(-x)), score=score,
                               score_probability=probability, method="Solio Analytics + Poisson"),
                 books=None, total_books=None, quote_as_of=None, status="Solio projection")
    for r in out["rows"]:
        tid = r["team_id"]
        if tid in index:
            r.update(goals=rates[tid], cs=direct.get(tid, math.exp(-rates[index[tid][2]])), covered=1)
    out["rows"].sort(key=lambda r: (r["goals"] is None, -(r["goals"] or 0), r["code"]))
    out.update(direct_goals=listed, deadline=deadline.isoformat(), source="Solio Analytics", generated_at=stamp.isoformat(), quote_as_of=None,
               covered=len(games), one_x_two_only=0, method="Solio team projections and Poisson scorelines",
               derived_team_ids=sorted(rates.keys()-direct.keys()))
    return out


def fallback(board, client, boot, fixtures, now):
    if board["covered"] == len(board["matches"]):
        return board
    try:
        result = projections(board, boot, fixtures, client.request(URL+".json"), now)
    except (RuntimeError, ValueError, KeyError, TypeError, AttributeError, StopIteration) as exc:
        print("::warning::Solio projections unavailable or incomplete", type(exc).__name__)
        return board
    print(f"FPL-FDR: Solio Analytics GW{result['gameweek']} covers {result['covered']} fixtures")
    try:
        movement(result, client.request(URL+".md", binary=True).decode("utf-8"))
    except (RuntimeError, ValueError, StopIteration, IndexError, ArithmeticError, AttributeError):
        pass  # A missing comparison must never be presented as zero movement.
    return result


def movement(board, markdown):
    """Compare only directly listed two-decimal projections for identical matchups."""
    from decimal import Decimal
    lines = markdown.splitlines()
    prior = instant(next(line.split(": ", 1)[1] for line in lines if line.startswith("- Generated: ")))
    gw = board["gameweek"]
    deadline = next(line.split(": ", 1)[1] for line in lines if line.startswith(f"- Gameweek {gw} deadline: "))
    if (instant(deadline) != instant(board["deadline"]) or
            not timedelta() < instant(board["generated_at"]) - prior <= timedelta(days=2)):
        return
    start = lines.index("| # | Team | Fixtures | Proj. G For | Proj. G Against |") + 2
    changes = []
    for line in lines[start:]:
        if not line.startswith("|"):
            break
        _, name, fixture, goals, _ = [v.strip() for v in line.strip("|").split("|")]
        current = board["direct_goals"].get(name)
        if current and current["fixture"] == fixture:
            diff = Decimal(current["goals"]) - Decimal(goals)
            if diff.is_finite() and 0 < abs(diff) < 10:
                changes.append((abs(diff), current["code"], diff))
    if changes:
        board["movement"] = prior.strftime("%d %b %H:%M UTC") + " · " + " · ".join(
            f"{code} {diff:+.2f}" for _,code,diff in sorted(changes, reverse=True)[:3])
