"""Project the canonical generic squad into Day 1's presentation contract.

No selection, captain, bench or prediction algorithms are run here.
"""
from collections import Counter
from math import fsum, isclose

from .day1_master_planning import _keyed, _quantity


def value_board(edition, *, club_assets=None):
    manifest = edition["manifest"]
    master = edition["forecasts"]
    target = manifest["target_gameweek"]
    generic = master["decisions"]["generic_free_hit_draft"]
    source = edition["decisions"]
    positions = Counter({"GK":2, "DEF":5, "MID":5, "FWD":3})
    roster = _keyed(generic["squad"],lambda p:p["id"],"master squad")
    if (len(roster)!=15 or Counter(p["position"] for p in roster.values())!=positions
        or max(Counter(p["team_id"] for p in roster.values()).values())>3):
        raise ValueError("Invalid canonical squad")
    projections = _keyed(master["tables"]["player_gameweek"],lambda p:p["player_id"],"GW prediction")
    teams = _keyed(edition["actuals"]["team_dimensions"],lambda p:p["team_id"],"club")
    fixtures = master["tables"]["team_fixture"]
    fixture_points = {}
    team_week_ids = {}
    for r in fixtures:
        team_week_ids.setdefault((r["team_id"], r["gameweek"]), set()).add(r["fixture_id"])
    for r in master["tables"]["player_fixture"]:
        if r["player_id"] in roster:
            player = roster[r["player_id"]]
            if (r["team_id"], r["position"]) != (player["team_id"], player["position"]):
                raise ValueError("Canonical player fixture identity mismatch")
            points = fixture_points.setdefault((r["player_id"], r["gameweek"]), {})
            if r["fixture_id"] in points:
                raise ValueError("Duplicate canonical player fixture")
            points[r["fixture_id"]] = _quantity(r["analytical_xpts"])
    plans = _keyed(source["plans"],lambda p:(p["decision"], p["gameweek"]),"plan")
    picks = _keyed(source["picks"],lambda p:(p["decision"], p["gameweek"],p["player_id"]),"pick")
    first = ("generic_free_hit_one_week",target)
    weeks = sorted(g for name,g in plans if name=="fixed_squad_lineup_only")
    if not weeks or weeks != list(range(target,min(target+5,39))):
        raise ValueError("Missing canonical fixed-squad plans")
    if set(plans) != {first, *(("fixed_squad_lineup_only",g) for g in weeks)}:
        raise ValueError("Unexpected canonical decision scope")
    if set(picks) != {(name,g,p) for name,g in plans for p in roster}:
        raise ValueError("Canonical decisions do not cover the selected squad")
    total = sum(p["cost_units"] for p in roster.values())
    budget = plans[first]["budget_tenths"]
    if type(budget) is not int or total>budget or any(p["budget_tenths"]!=budget for p in plans.values()):
        raise ValueError("Canonical budget differs")
    selected, weekly = {}, {}
    for scope, gw in plans:
        plan = plans[scope, gw]
        rows = [picks[scope,gw,p] for p in roster]
        for p in rows:
            pid = p["player_id"]
            if type(p["starts"]) is not bool or (p["starts"] and p["bench_order"] is not None):
                raise ValueError("Invalid canonical XI/bench flag")
            fixture_rows = fixture_points.get((pid, gw), {})
            if set(fixture_rows) != team_week_ids.get((roster[pid]["team_id"], gw), set()):
                raise ValueError("Incomplete canonical fixture coverage for selected player")
            value = fsum(fixture_rows.values())
            if gw == target and not isclose(value, _quantity(projections[pid]["analytical_xpts"]), abs_tol=1e-8):
                raise ValueError("Target forecast differs from fixture rows")
            if not isclose(_quantity(p["projected_xpts"]),value,abs_tol=1e-8):
                raise ValueError("Decision points differ from canonical forecast")
            if scope=="fixed_squad_lineup_only":
                weekly.setdefault(pid,{})[gw] = p["projected_xpts"]
        xi = [p["player_id"] for p in rows if p["starts"]]
        bench = [p for p in rows if not p["starts"]]
        if any(type(p["bench_order"]) is not int for p in bench):
            raise ValueError("Invalid canonical bench order")
        bench.sort(key=lambda p:p["bench_order"])
        captain, vice = plan["captain_id"], plan["vice_id"]
        if (len(xi)!=11 or [p["bench_order"] for p in bench]!=[1,2,3,4]
            or captain==vice or not {captain,vice}<=set(xi)):
            raise ValueError("Invalid canonical XI, bench or captaincy")
        counts = Counter(roster[p]["position"] for p in xi)
        if counts["GK"]!=1 or counts["DEF"]<3 or counts["MID"]<2 or counts["FWD"]<1:
            raise ValueError("Invalid canonical formation")
        points = fsum(p["projected_xpts"] for p in rows if p["starts"]) + picks[scope,gw,captain]["projected_xpts"]
        if not isclose(points,plan["captain_adjusted_xpts"],abs_tol=1e-8):
            raise ValueError("Canonical captained points do not reconcile")
        selected[scope,gw] = dict(gameweek=gw, formation=f"{counts['DEF']}-{counts['MID']}-{counts['FWD']}",
            starters=xi,bench=[p["player_id"] for p in bench],captainId=captain,viceCaptainId=vice)
    team_fixtures = sorted(fixtures,key=lambda f:(f["kickoff_utc"],f["fixture_id"]))
    recent = _keyed(edition["actuals"]["player_gameweek_outcomes"],lambda r:r["player_id"],"review player")
    def card(pid):
        p = roster[pid]
        f = projections[pid]
        if (p["team_id"],p["position"]) != (f["team_id"],f["position"]):
            raise ValueError("Canonical player identity mismatch")
        past = recent.get(pid)
        tiles = [
            dict(id=r["fixture_id"],gw=r["gameweek"],opponentId=r["opponent_id"],
                 opponentShortName=teams[r["opponent_id"]]["short_name"],opponentFullName=teams[r["opponent_id"]]["name"],
                 venue=r["venue"],fdr=r["overall_fdr"])
            for r in team_fixtures if r["team_id"]==p["team_id"] and r["gameweek"] in weeks
        ]
        return dict(id=pid,name=p["name"],fullName=p["full_name"],position=p["position"],teamId=p["team_id"],
                    clubShortName=teams[p["team_id"]]["short_name"],clubSpeechName=teams[p["team_id"]]["name"],
                    clubLogo=(club_assets or {}).get(p["team_id"],""),portrait="",photoCode=p["photo_code"],
                    price=p["cost_units"]/10,weekly=weekly[pid],fixtures=tiles,
                    nextGwXpts=f["analytical_xpts"],expectedMinutesNextGW=f["expected_minutes"],
                    recentForm=[dict(gameweek=past["gameweek"],points=past["points"],minutes=past["minutes"])] if past else [],
                    heroStats={}, captain=pid==selected[first]["captainId"],viceCaptain=pid==selected[first]["viceCaptainId"])
    first_plan = selected[first]
    projections_list=[dict(gameweek=g,xpts=plans["fixed_squad_lineup_only",g]["captain_adjusted_xpts"]) for g in weeks]
    date = manifest["forecast_calculated_at"]
    return dict(nextGameweek=target,formation=first_plan["formation"],
        starters=[card(i) for i in first_plan["starters"]],bench=[card(i) for i in first_plan["bench"]],
        budget=budget/10,totalCost=total/10,bank=(budget-total)/10,forecastHorizonWeeks=len(weeks),
        forecastEndGameweek=weeks[-1],fiveGwXpts=fsum(p["xpts"] for p in projections_list),
        projections=projections_list,maxProjection=max(p["xpts"] for p in projections_list),
        weeklyPlans=[selected["fixed_squad_lineup_only",w] for w in weeks],
        dataOrigin="MY-FPL-DATA", marketSnapshotUTC=date,
        modelLabel=f"VORTEX V3 · generic squad · forecast as of {date[:10]}",
        method="Verified MY-FPL-DATA generic squad and fixed-squad lineup plans; no local projections or selection.",
        narrationCues=[], forecastAsOf=date, forecastSha256=manifest["master_sha256"])
