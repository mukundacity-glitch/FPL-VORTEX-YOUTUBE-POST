"""The Gameweek Brief: one source-aware opening for the existing Day 1 renderer.

No API calls, sample teams, guessed forecasts or scoring-rule constants live here.
The caller supplies the canonical snapshot and its actual endpoint retrieval times.
"""
from __future__ import annotations

from datetime import datetime, timezone
from html import escape
import json
import math
from pathlib import Path
from zoneinfo import ZoneInfo

VERSION = "GAMEWEEK-BRIEF-1"
TARGET_SECONDS = 38.0
MAX_AGE_SECONDS = 3600
EASTERN = ZoneInfo("America/New_York")
API = "https://fantasy.premierleague.com/api"


def _time(value):
    try:
        stamp = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        return stamp if stamp.tzinfo else None
    except (TypeError, ValueError):
        return None


def datum(value=None, *, source=None, retrieved_at=None, gameweek=None,
          now=None, methodology=None, status="FINAL"):
    """Missing provenance never acquires a verified label, even with a value."""
    now = now or datetime.now(timezone.utc)
    stamp = _time(retrieved_at)
    age = (now - stamp).total_seconds() if stamp else None
    finite = not isinstance(value, float) or math.isfinite(value)
    freshness = "unavailable" if value is None or not finite else (
        "not_verified" if not source or stamp is None or gameweek is None
        or age < -60 else "stale" if age > MAX_AGE_SECONDS else "fresh"
    )
    return dict(value=value if finite else None, source=source,
                retrievedAt=stamp.isoformat() if stamp else None,
                gameweek=gameweek, freshnessStatus=freshness,
                confidence="sourced" if freshness == "fresh" else "unverified",
                methodologyVersion=methodology, dataStatus=status)


def format_datum(item):
    state = item.get("freshnessStatus")
    if state in {"unavailable", "not_verified"}:
        return "Unavailable" if state == "unavailable" else "Not verified"
    value = item["value"]
    return f"{value:,}" if isinstance(value, int) else str(value)


def badge(item):
    state = item.get("freshnessStatus")
    stamp = _time(item.get("retrievedAt"))
    local = stamp.astimezone(EASTERN).strftime("%Y-%m-%d %H:%M:%S %Z %z") if stamp else "Timestamp unavailable"
    label = {"fresh": "Data verified", "stale": "Data may be stale",
             "unavailable": "Unavailable", "not_verified": "Not verified"}.get(state, "Not verified")
    status = str(item.get("dataStatus") or "UNKNOWN")
    version = " · " + str(item["methodologyVersion"]) if item.get("methodologyVersion") else ""
    return f"{label}: {local} · GW{item.get('gameweek') or '—'} · {status}{version}"


def build_brief(snapshot, *, next_gw, now=None, forecasts=None,
                player_model_rows=(), fixture_model_rows=()):
    """Derive presenter results using applied multipliers; never invent bank/FT."""
    now = now or datetime.now(timezone.utc)
    gw = snapshot.get("gw")
    if not isinstance(gw, int) or not 1 <= gw < int(next_gw) <= 38:
        raise ValueError("Review and next gameweek are inconsistent")
    boot = snapshot.get("bootstrap") or {}
    events = {e["id"]: e for e in boot.get("events", [])}
    if gw not in events or next_gw not in events:
        raise ValueError("Gameweek absent from official event snapshot")
    event = events[gw]
    fixtures = [f for f in snapshot.get("fixtures", []) if f.get("event") == gw]
    final = bool(fixtures) and bool(event.get("finished")) and bool(event.get("data_checked")) and all(
        f.get("finished") and f.get("team_h_score") is not None
        and f.get("team_a_score") is not None for f in fixtures)
    status = "FINAL" if final and snapshot.get("status") == "FINAL" else "PROVISIONAL"
    meta = snapshot.get("provenance") or {}

    def official(value, endpoint, *, methodology=None):
        provenance = meta.get(endpoint) or {}
        return datum(value, source=provenance.get("source"),
                     retrieved_at=provenance.get("retrievedAt"), gameweek=gw,
                     now=now, methodology=methodology, status=status)

    history = snapshot.get("history") or {}
    current = next((h for h in history.get("current", []) if h.get("event") == gw), {})
    previous = next((h for h in history.get("current", []) if h.get("event") == gw - 1), {})
    picks_payload = snapshot.get("picks") or {}
    entry_history = picks_payload.get("entry_history") or {}
    picks = picks_payload.get("picks") or []
    stats = {p["id"]: p.get("stats", {}) for p in (snapshot.get("live") or {}).get("elements", [])}
    identities = {p["id"]: p for p in boot.get("elements", [])}
    complete = bool(picks) and all(p.get("element") in stats and
        stats[p["element"]].get("total_points") is not None and p.get("multiplier") is not None for p in picks)
    gross = sum(stats[p["element"]]["total_points"] * p["multiplier"] for p in picks) if complete else None
    # The official picks endpoint includes event_transfers_cost in entry_history.
    # The history row usually repeats it, but the two feeds can propagate at
    # different times. Match the settlement validator's source precedence so
    # a valid net score is not rejected merely because history omitted the cost.
    cost_from_picks = entry_history.get("event_transfers_cost")
    # Zero is a real, authoritative no-hit value; do not fall back to a stale
    # history cost merely because zero is falsey.
    if cost_from_picks is not None:
        cost_source, cost_value = "picks", cost_from_picks
    else:
        cost_source, cost_value = "history", current.get("event_transfers_cost")
    try:
        cost = int(cost_value) if cost_value is not None else None
    except (TypeError, ValueError):
        cost = None
    net = gross - cost if gross is not None and cost is not None else None

    recorded_raw = current.get("points")
    picks_recorded_raw = entry_history.get("points")
    try:
        recorded = int(recorded_raw) if recorded_raw is not None else None
    except (TypeError, ValueError):
        recorded = None
    try:
        picks_recorded = int(picks_recorded_raw) if picks_recorded_raw is not None else None
    except (TypeError, ValueError):
        picks_recorded = None

    # FPL endpoints are separate live snapshots and can briefly disagree while
    # event totals settle. Keep the episode running, but never present conflicting
    # score calculations as verified facts.
    reconciliation_issues = []
    if recorded_raw is not None and recorded is None:
        reconciliation_issues.append("history_points_invalid")
    if picks_recorded_raw is not None and picks_recorded is None:
        reconciliation_issues.append("picks_points_invalid")
    if recorded is not None and picks_recorded is not None and recorded != picks_recorded:
        reconciliation_issues.append("history_and_picks_points_disagree")
    if recorded is not None and gross is not None and recorded not in {gross, net}:
        reconciliation_issues.append("official_points_do_not_match_applied_player_points")
    score_reconciliation_status = (
        "UNVERIFIED" if reconciliation_issues else
        "VERIFIED" if recorded is not None and gross is not None
        and (recorded == gross or (net is not None and recorded == net)) else
        "INCOMPLETE"
    )
    if reconciliation_issues:
        # Event completion is not enough to call the presenter scoreboard final
        # when its independent official score feeds disagree.
        status = "PROVISIONAL"
    old_rank, rank = previous.get("overall_rank"), current.get("overall_rank")
    # Official multipliers include vice-captain promotion and triple captain;
    # the originally selected captain flag alone is not the applied outcome.
    captain = next((p for p in picks if (p.get("multiplier") or 0) > 1), None)
    captain = captain or next((p for p in picks if p.get("is_captain")), None)
    captain_points = (stats[captain["element"]]["total_points"] * captain["multiplier"]
                      if captain and complete else None)
    bench = [p for p in picks if p.get("position", 0) > 11]
    bench_points = sum(stats[p["element"]]["total_points"] for p in bench) if bench and complete else None
    scoreboard = {
        "Official GW points": official(recorded, "history"),
        "Before deductions": official(gross, "live", methodology="official-applied-multipliers-v1"),
        "After deductions": official(net, "live", methodology="applied-points-minus-official-hit-v1"),
        "Average score": official(event.get("average_entry_score"), "bootstrap"),
        "Previous overall rank": official(old_rank, "history"),
        "Overall rank": official(rank, "history"),
        "Rank movement": official(old_rank - rank if old_rank is not None and rank is not None else None, "history"),
        "Gameweek rank": official(current.get("rank"), "history"),
        "Captain points (applied)": official(captain_points, "live", methodology="official-applied-multipliers-v1"),
        "Bench points (raw)": official(bench_points, "live", methodology="original-bench-raw-points-v1"),
        "Transfer cost": official(cost, cost_source),
    }
    if reconciliation_issues:
        for key in ("Official GW points", "Before deductions", "After deductions",
                    "Captain points (applied)", "Bench points (raw)"):
            scoreboard[key]["freshnessStatus"] = "not_verified"
            scoreboard[key]["confidence"] = "unverified"
            scoreboard[key]["reconciliationIssues"] = list(reconciliation_issues)
    # Derived values inherit the least fresh of ALL their input sources.
    for key in ("Before deductions", "After deductions", "Captain points (applied)", "Bench points (raw)"):
        item = scoreboard[key]
        dependencies = [official(1, endpoint) for endpoint in ("live", "picks", "history")]
        if any(d["freshnessStatus"] == "not_verified" for d in dependencies):
            item["freshnessStatus"] = "not_verified"
        elif any(d["freshnessStatus"] == "stale" for d in dependencies):
            item["freshnessStatus"] = "stale"
        item["inputs"] = dependencies
        stamps = [_time(d["retrievedAt"]) for d in dependencies]
        if all(stamps):
            item["retrievedAt"] = min(stamps).isoformat()
        item["source"] = "Official FPL event-live + presenter picks + history"
        item["confidence"] = "sourced" if item["freshnessStatus"] == "fresh" else "unverified"
    players = []
    for pick in picks:
        pid = pick.get("element")
        identity, actual = identities.get(pid, {}), stats.get(pid, {})
        # Raw provider fields only: no hard-coded BPS or DEFCON scoring formula.
        fields = {k: official(actual.get(k), "live") for k in (
            "minutes", "goals_scored", "assists", "clean_sheets", "saves", "bonus",
            "defensive_contribution", "defensive_contribution_points", "yellow_cards",
            "red_cards", "own_goals", "penalties_saved", "penalties_missed", "total_points")}
        availability = {"a":"Available in official FPL snapshot", "d":"Doubtful — official FPL",
                        "i":"Injured — official FPL", "s":"Suspended — official FPL",
                        "u":"Unavailable — official FPL"}.get(identity.get("status"))
        fields["availability"] = official(identity.get("news") or availability, "bootstrap")
        fields["ownership"] = official(identity.get("selected_by_percent"), "bootstrap")
        fields["availability"]["gameweek"] = next_gw
        fields["ownership"]["gameweek"] = next_gw
        fields["expectedMinutes"] = datum(gameweek=next_gw)
        fields["xPts"] = datum(gameweek=next_gw)
        model_rows = [r for r in player_model_rows if r.get("player_id") == pid and r.get("gameweek") == next_gw]
        next_fixtures = [f for f in snapshot.get("fixtures", []) if f.get("event") == next_gw
                         and identity.get("team") in (f.get("team_h"), f.get("team_a"))]
        # Complete fixture coverage is mandatory for a double; a missing leg
        # must never silently become a single-fixture GW projection.
        expected_ids = {f.get("id") for f in next_fixtures}
        models_by_id = {r.get("fixture_id"): r for r in model_rows}
        if expected_ids and expected_ids == set(models_by_id) and len(model_rows) == len(expected_ids):
            for field, source_field in (("expectedMinutes", "expected_minutes"), ("xPts", "fixture_expected_points")):
                ready = all(r.get("calculation_status") == "READY" for r in model_rows)
                values = [r.get(source_field) for r in model_rows]
                stamps = [_time(r.get("forecast_timestamp")) for r in model_rows]
                if ready and all(isinstance(v, (int,float)) and math.isfinite(v) for v in values) and all(stamps):
                    versions = {r.get("model_version") for r in model_rows}
                    sources = {r.get("source_name") for r in model_rows}
                    if len(versions) == 1 and all(versions) and all(sources):
                        fields[field] = datum(round(sum(values), 1), source=" / ".join(sorted(sources)),
                            retrieved_at=min(stamps).isoformat(), gameweek=next_gw, now=now,
                            methodology=next(iter(versions)), status="MODEL ESTIMATE")
        fixtures_out = []
        teams = {t["id"]:t for t in boot.get("teams", [])}
        for f in next_fixtures:
            side = "home" if f.get("team_h") == identity.get("team") else "away"
            opponent = teams.get(f.get("team_a" if side == "home" else "team_h"), {})
            models = [r for r in fixture_model_rows if r.get("fixture_id") == f.get("id") and r.get("gameweek") == next_gw]
            model = models[0] if len(models) == 1 else {}
            ratings = {}
            for label in ("attack", "defence"):
                value = model.get(f"{label}_fdr_{side}")
                ratings[label] = datum(value if model.get("model_version") else None,
                    source=model.get("source_name"), retrieved_at=model.get("source_timestamp"),
                    methodology=model.get("model_version"), gameweek=next_gw, now=now, status="MODEL ESTIMATE")
            fixture = official(f"{opponent.get('short_name', 'Opponent unavailable')} ({'H' if side == 'home' else 'A'})", "fixtures")
            fixture["gameweek"] = next_gw
            fixtures_out.append(dict(opponent=fixture, ratings=ratings))
        players.append(dict(name=identity.get("web_name") or "Identity unavailable", fields=fields,
                            nextFixtures=fixtures_out))
    forecasts = forecasts or {}
    projections = {}
    for key, missing in (("xPts", "Projection unavailable"), ("xMinutes", "Minutes projection unavailable"),
                         ("attackFDR", "Fixture model unavailable"), ("defenceFDR", "Fixture model unavailable")):
        item = forecasts.get(key) or {}
        projections[key] = datum(item.get("value"), source=item.get("source"),
            retrieved_at=item.get("retrievedAt"), gameweek=item.get("gameweek"),
            methodology=item.get("methodologyVersion"), now=now, status="MODEL ESTIMATE")
        if item.get("gameweek") != next_gw or not item.get("methodologyVersion"):
            projections[key]["value"] = None
            projections[key]["freshnessStatus"] = "unavailable"
        projections[key]["missingLabel"] = missing
    return dict(version=VERSION, reviewGW=gw, nextGW=next_gw, status=status,
                scoreReconciliation=dict(
                    status=score_reconciliation_status,
                    issues=reconciliation_issues,
                    historyPoints=recorded,
                    picksPoints=picks_recorded,
                    calculatedGross=gross,
                    transferCost=cost,
                    calculatedNet=net,
                ),
                generatedAt=now.astimezone(EASTERN).isoformat(), scoreboard=scoreboard,
                players=players, projections=projections, personalTeamAvailable=bool(current and picks),
                modelDataAvailable=any(p["fields"]["xPts"]["freshnessStatus"] == "fresh" for p in players),
                nextTeamStatus="Current starting XI, bank and free transfers not verified",
                reviewSource=official(gw, "live"))


def deadline_copy(timestamp):
    """Return one Eastern deadline label and its speakable equivalent."""
    deadline = _time(timestamp)
    if not deadline:
        return "", ""
    local = deadline.astimezone(EASTERN)
    clock = f"{local.hour % 12 or 12}:{local:%M}"
    am = local.hour < 12
    return (f"{local:%A} at {clock} {'AM' if am else 'PM'} ET",
            f"{local:%A} at {clock} {'a.m.' if am else 'p.m.'} Eastern time")


def _numeric(value, *, minimum=0, maximum=None, integral=False):
    if isinstance(value, bool):
        return None
    try:
        result = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(result) or result < minimum or maximum is not None and result > maximum:
        return None
    if integral:
        return int(result) if result.is_integer() else None
    return result


def _recent_hook_points(history, events, fixtures, review_gw):
    """Only score a run with three consecutive, officially finalized gameweeks."""
    weeks = sorted(e["id"] for e in events.values()
                   if e["id"] <= review_gw and e.get("finished") and e.get("data_checked"))[-3:]
    if len(weeks) != 3 or weeks != list(range(weeks[-1] - 2, weeks[-1] + 1)):
        return None
    finished = {f.get("id"): f.get("event") for f in fixtures if f.get("finished")}
    rows = [r for r in history if r.get("round") in weeks]
    ids = [r.get("fixture") for r in rows]
    values = [_numeric(r.get("total_points"), minimum=-100, integral=True) for r in rows]
    if (set(r["round"] for r in rows) != set(weeks) or None in ids or len(set(ids)) != len(ids)
            or any(finished.get(r["fixture"]) != r["round"] for r in rows) or None in values):
        return None
    return sum(values), len(weeks)


def build_opening(brief, cards, *, bootstrap, fixtures, hook, history=(), fixture_board=(),
                  fixture_weeks=(), market=None, name_for=None, live_feature=None, agenda_motion=None):
    """The intro's spoken copy and displayed facts share the same source values."""
    from .football_identity import full_club_name

    name_for = name_for or (lambda p: p["name"])
    players = {p["id"]: p for p in bootstrap.get("elements", [])}
    teams = {t["id"]: t for t in bootstrap.get("teams", [])}
    events = {e["id"]: e for e in bootstrap.get("events", [])}
    review, upcoming = brief["reviewGW"], brief["nextGW"]
    if upcoming not in events or hook.get("gameweek") != upcoming:
        raise ValueError("The intro and title must use the same upcoming gameweek")
    event = events.get(review, {})
    player = players.get(hook.get("player_id"), {})
    player_name = name_for({"id": player["id"], "name": hook["name"]}) if player else ""
    question = brief["headlineDilemma"]
    if player_name and hook.get("action") in {"buy", "sell"} and question != "Time to rethink your team?":
        question = f"Time to {hook['action']} {player_name}?"
    cold, facts = [], []
    if live_feature is None:
        recent = _recent_hook_points(history, events, fixtures, review) if player else None
        if recent:
            points, weeks = recent
            cold.append(f"{player_name}: {points} Fantasy Premier League points across the last {weeks} completed gameweeks.")
            facts.append(f"{player_name}: {points} FPL points · last {weeks} completed GWs")
        team = teams.get(player.get("team"))
        if team and team.get("name"):
            ranks = [t.get("position") for t in teams.values()]
            # Some FPL feeds populate position with zero for every club.
            if all(type(rank) is int for rank in ranks) and sorted(ranks) == list(range(1, len(teams) + 1)):
                team_name = full_club_name(team, speech=True)
                rank = team["position"]
                cold.append(f"{team_name} sit in position {rank}.")
                facts.append(f"{team_name} · league position {rank}")
        ownership = _numeric(player.get("selected_by_percent"), maximum=100)
        if ownership is not None:
            cold.append(f"{ownership:g} percent of managers still hold him.")
            facts.append(f"{ownership:g}% owned")
        price = _numeric(player.get("now_cost"), integral=True)
        if price is not None and price > 0:
            cold.append(f"The price is {price / 10:.1f} million pounds. The question is whether the numbers still justify it.")
            facts.append(f"£{price / 10:.1f}m")
    deadline_label, deadline_spoken = deadline_copy(events[upcoming].get("deadline_time"))
    welcome = f"Welcome to Gameweek {upcoming}."
    if deadline_spoken:
        welcome += f" The deadline is {deadline_spoken}."

    average = _numeric(event.get("average_entry_score"), integral=True)
    highest = _numeric(event.get("highest_score"), integral=True)
    top = event.get("top_element_info") or {}
    top_points = _numeric(top.get("points"), minimum=-100, integral=True)
    scorer = players.get(top.get("id")) if top.get("id") == event.get("top_element") else None
    provisional = brief["status"] != "FINAL"
    tense = "is" if provisional else "was"
    scores = [label for label in (f"the average score {tense} {average}" if average is not None else "",
                                  f"the top score {tense} {highest}" if highest is not None else "") if label]
    review_copy = f"The Gameweek {review} review."
    review_labels = ["Provisional"] if provisional else []
    if scores:
        review_copy += (" So far, " if provisional else " ") + " and ".join(scores) + "."
        if not provisional:
            review_copy = review_copy.replace(". the ", ". The ", 1)
        review_labels.extend(([f"Average {average}"] if average is not None else []) +
                             ([f"Top score {highest}"] if highest is not None else []))
    if scorer and scorer.get("web_name") and top_points is not None:
        leader = name_for({"id": scorer["id"], "name": scorer["web_name"]})
        review_copy += f" {leader} {'leads' if provisional else 'led'} the way with {top_points} points."
        review_labels.append(f"{leader} {top_points} pts")

    fixture_copy, fixture_labels = "Players and fixtures.", []
    ratings = [(r.get("team"), _numeric(r.get("average_fdr"), minimum=1, maximum=5)) for r in fixture_board]
    ratings = [(team_name, score) for team_name, score in ratings if team_name and score is not None]
    # Don't declare league-wide extrema from a partial fixture board or a tied rating.
    if fixture_weeks and len(ratings) == len(teams) and len(teams) > 1 and len({r[0] for r in ratings}) == len(teams):
        ratings.sort(key=lambda r: r[1])
        low, high = ratings[0], ratings[-1]
        if round(low[1], 2) < round(ratings[1][1], 2) and round(ratings[-2][1], 2) < round(high[1], 2):
            first, last = fixture_weeks[0], fixture_weeks[-1]
            window = f"Gameweek {first}" if first == last else f"Gameweeks {first} to {last}"
            fixture_copy += (f" From {window}, {low[0]} have the best run at an average difficulty of {low[1]:.2f}. "
                             f"{high[0]} face the wall at {high[1]:.2f}.")
            fixture_labels = [f"GW{first}–{last}", f"{low[0]} {low[1]:.2f}", f"{high[0]} {high[1]:.2f}"]

    market_copy = "The market outlook."
    market_labels = []
    if market and market.get("gameweek") == upcoming and market.get("title_hook") == hook:
        for side, desc in (("in", "most transferred in"), ("out", "most transferred out")):
            rows = market["categories"].get(side, [])
            if rows and (len(rows) == 1 or rows[0][side] > rows[1][side]):
                name = name_for(rows[0])
                market_copy += f" {name} is the {desc}."
                market_labels.append(f"{name} · {side.upper()}")
    market_copy += " We will ask which moves are worth making, and which are worth a hit."

    # The actual Scene 5 spend/bank does not exist until its later live build.
    # Never borrow the presenter’s previous bank or a previous episode’s board.
    definitions = {
        "review": ("The Gameweek", review_copy, review_labels),
        "numbers": ("The numbers behind the points", "The numbers behind the points. Expected goals, expected assists, and which of them will carry forward.", []),
        "fixtures": ("Players and fixtures", fixture_copy, fixture_labels),
        "market": ("The market outlook", market_copy, market_labels),
        "value": ("The Value Board", "The Value Board picks the squad for the deadline, with a captain and the budget behind the picks.", []),
    }
    opening_cards = []
    for index, card in enumerate(cards):
        anchor, speech, labels = definitions[card["key"]]
        prefix = ("One.", "Two.", "Three.", "Four.", "And five.")[index]
        opening_cards.append(dict(card, anchor=f"{prefix} {anchor}", speech=f"{prefix} {speech}",
                                  subtitle=" · ".join(labels) or card["subtitle"]))
    end = (f"By the end, you will have a verdict on {player_name} and a squad built on data, not noise."
           if player_name else "By the end, you will have a squad built on data, not noise.")
    if not any(card["key"] == "value" for card in cards):
        end = "By the end, you will have a plan built on data, not noise."
    brief.update(headlineDilemma=question, hookFacts=facts, deadlineLabel=deadline_label)
    if live_feature is not None:
        # The intro's player is deliberately independent of the existing video
        # title and market scenes. They retain their shared hook unchanged.
        question = "Worth keeping this week?" if live_feature else "Where is the edge this week?"
        motion = dict(agenda_motion or {})
        brief.update(earlyThoughts=live_feature, agendaMotion=motion, headlineDilemma=question, hookFacts=[])
        headlines = {
            "review": "The Gameweek review.",
            "numbers": "The numbers behind the points.",
            "fixtures": "Players and fixtures.",
            "market": "The market outlook.",
            "value": "The Value Board.",
        }
        for item in opening_cards:
            prefix = item["anchor"].split(" ", 1)[0]
            heading = headlines[item["key"]]
            item.update(speech=f"{prefix} {heading}", anchor=f"{prefix} {heading.rstrip('.')}")
            if item["key"] == "review" and motion.get("reviewPlayer"):
                top = motion["reviewPlayer"]
                lead = "leads so far" if provisional else "led the round"
                headline = f"{top['name']} {lead} with {top['points']} points."
                item["speech"] += f" {headline}"
                motion["reviewCue"] = headline
        return "\n\n".join([
            " ".join([*live_feature.get("speech", []), question]),
            "This is Fantasy Premier League Vortex.",
            " ".join([welcome.split(" The deadline is ")[0], *live_feature.get("blank", []),
                      *(["The deadline is " + welcome.split(" The deadline is ")[1]] if " The deadline is " in welcome else [])]),
            " ".join(c["speech"] for c in opening_cards), "Let's review the result.",
        ]), opening_cards
    sections = ["\n".join([*cold, "", question]).strip(), "This is Fantasy Premier League Vortex.", welcome,
                "Points tell you what happened. The numbers tell you what happens next. Here is the brief.",
                "\n".join(c["speech"] for c in opening_cards), end, "Let's review the result."]
    return "\n\n".join(sections), opening_cards


def build_timeline(words, *, duration, phrase_span, cards, extended=False, hook_question=None, feature_cues=None, agenda_motion=None):
    """Measured speech cues; frame capture must never guess a narration boundary."""
    ceiling = 150 if extended else 40
    if not 0 < duration <= ceiling:
        raise ValueError(f"Opening must finish within {ceiling} seconds; got {duration:.2f}s.")
    def at(phrase):
        result = phrase_span(words, phrase, required=True, context="Gameweek Brief")
        return round(float(result[0]), 3)
    timeline = dict(hook=0.0, brand=at("This is"), title=at("Welcome"),
                    cards=[at(c["anchor"]) for c in cards],
                    transition=at("Let's review"), end=duration)
    if hook_question:
        timeline["question"] = at(hook_question)
        if not 0 <= timeline["question"] < timeline["brand"]:
            raise ValueError("Opening question must land before the title sting")
    if feature_cues:
        timeline["feature"] = {key: at(phrase) for key, phrase in feature_cues.items()}
        if any(not 0 <= cue < timeline["brand"] for cue in timeline["feature"].values()):
            raise ValueError("Opening feature cues must precede the title sting")
    if agenda_motion:
        by_key = {card.get("key"): (i, timeline["cards"][i]) for i, card in enumerate(cards)}
        if agenda_motion.get("reviewCue") and "review" in by_key:
            _, review_at = by_key["review"]
            eligible = [word for word in words if float(word["start"]) >= review_at-.035]
            start, span = phrase_span(eligible, agenda_motion["reviewCue"], required=True, context="Agenda review spotlight")
            timeline["agendaReview"] = [round(start,3), round(start+span,3)]
        if agenda_motion.get("matchups") and "fixtures" in by_key:
            index, fixture_at = by_key["fixtures"]
            eligible = [word for word in words if float(word["start"]) >= fixture_at-.035]
            start, _ = phrase_span(eligible, "fixtures", required=True, context="Agenda fixture crest cycle")
            next_at = timeline["cards"][index+1] if index+1 < len(cards) else timeline["transition"]
            timeline["agendaFixtures"] = [round(start,3), next_at]
    timeline["handoff"] = max(timeline["transition"], duration - 0.5)
    order = [timeline["hook"], timeline["brand"], timeline["title"], *timeline["cards"], timeline["transition"], duration]
    if any(b <= a for a, b in zip(order, order[1:])):
        raise ValueError("Opening narration boundaries overlap or are out of order")
    return timeline


def build_intro_agenda(selected_scenes, *, next_gw, review_gw=None,
                       review_status=None, review_segments=None, brief=None):
    """Editorial promises, not fabricated mini-statistics in the agenda."""
    if "00_intro" not in selected_scenes:
        return []
    if "gw_review" not in selected_scenes or review_gw is None or not 1 <= int(review_gw) < int(next_gw) <= 38:
        raise ValueError("The Gameweek Brief must lead directly into a valid Gameweek Review")
    available = {s.get("id") for s in review_segments or []}
    if not {"headline", "editorial_squad_context", "editorial_routes", "editorial_verdict"} <= available:
        raise ValueError("Review agenda references missing editorial sections")
    rows = [
        ("gw_review", "review", "GAMEWEEK REVIEW", f"GW{review_gw} · " + ("Final points" if review_status == "FINAL" else "Provisional — results may change"),
         "Gameweek review", "Gameweek review."),
        ("03_projected_goals", "numbers", "NUMBERS BEHIND THE POINTS", "What the returns say about repeatable value",
         "Numbers behind the points", "Numbers behind the points: what might carry forward?"),
        ("02_fdr", "fixtures", "PLAYERS AND FIXTURES", "Position comparisons and next-opponent context",
         "Players and fixtures", "Players and fixtures."),
        ("02_fdr", "market", "MARKET OUTLOOK", "Buy, hold or wait — compare the alternatives",
         "Market outlook", "Market outlook: which moves are worth making?"),
        ("04_value_board", "value", "THE VALUE BOARD", f"Recommended squad for Gameweek {next_gw}",
         "Value Board", "The Value Board picks the squad for the deadline."),
    ]
    cards = [dict(key=k, title=t, subtitle=s, anchor=a, speech=v)
             for scene, k, t, s, a, v in rows if scene in selected_scenes]
    if brief:
        by_key = {card["key"]: card for card in cards}
        score = brief["scoreboard"]["Official GW points"]
        rank = brief["scoreboard"]["Rank movement"]
        by_key["review"]["subtitle"] = f"GW{review_gw} · {format_datum(score)} points · rank movement {format_datum(rank)} · {brief['status']}"
        if not brief["personalTeamAvailable"]:
            by_key["review"]["subtitle"] = f"GW{review_gw} · Presenter team unavailable"
    return cards


def caption_cues(words):
    """Readable groups of measured words, never single-word flashing captions."""
    cues, chunk = [], []
    for word in words:
        if chunk and (len(chunk) >= 8 or float(word["start"]) - float(chunk[0]["start"]) > 3.4):
            cues.append(dict(start=chunk[0]["start"],
                end=float(chunk[-1]["start"])+float(chunk[-1]["duration"]),
                text=" ".join(w["text"] for w in chunk)))
            chunk = []
        chunk.append(word)
    if chunk:
        cues.append(dict(start=chunk[0]["start"],
            end=float(chunk[-1]["start"])+float(chunk[-1]["duration"]),
            text=" ".join(w["text"] for w in chunk)))
    return cues


def render_brief(brief, *, logo_html="", cards=(), timeline=None, review_uri=None):
    """One responsive HTML surface, deterministic __seek for the existing 4K renderer."""
    from .day1_spotlight import broadcast_fonts
    template = Path(__file__).with_name("day1_brief.html").read_text(encoding="utf-8")
    metrics = "".join(
        '<article class="metric"><span>'+escape(label)+'</span><strong>'+escape(format_datum(item))+
        '</strong><small>'+escape(badge(item))+'</small></article>' for label, item in brief["scoreboard"].items())
    agenda = "".join('<button class="agenda-card" data-index="'+str(i)+'" type="button">'
        '<span class="number">'+f"{i+1:02}"+'</span><span><strong>'+escape(c["title"])+
        '</strong><small>'+escape(c["subtitle"])+'</small></span><span class="arrow" aria-hidden="true">↗</span></button>'
        for i, c in enumerate(cards))
    player_rows = []
    for player in brief["players"]:
        fields = player["fields"]
        cells = "".join('<td>'+escape(format_datum(fields[k]))+'<small>'+escape(badge(fields[k]))+'</small></td>'
            for k in ("minutes", "total_points", "availability", "xPts", "expectedMinutes"))
        fixtures = "".join('<p>'+escape(format_datum(f["opponent"]))+'<small>'+escape(badge(f["opponent"]))+'</small>'+
            'Attack FDR: '+escape(format_datum(f["ratings"]["attack"]))+' · Defence FDR: '+escape(format_datum(f["ratings"]["defence"]))+
            '<small>'+escape(badge(f["ratings"]["attack"]))+' · '+escape(badge(f["ratings"]["defence"]))+'</small></p>'
            for f in player.get("nextFixtures", [])) or "Blank GW or fixtures unavailable"
        player_rows.append('<tr><th scope="row">'+escape(player["name"])+'</th>'+cells+'<td>'+fixtures+'</td></tr>')
    browser_brief = dict(brief)
    if "earlyThoughts" in brief:
        browser_brief["earlyThoughts"] = True
        browser_brief.pop("agendaMotion", None)
    payload = json.dumps(dict(brief=browser_brief, timeline=timeline, reviewUri=review_uri), ensure_ascii=False).replace("<", "\\u003c")
    from .day1_intro_feature import image_tag, markup, player_card
    agenda_motion = brief.get("agendaMotion") or {}
    review_player = agenda_motion.get("reviewPlayer") or {}
    review_card = (player_card(review_player, element_id="intro-review-player", kicker="GAMEWEEK SPOTLIGHT")
                   if review_player else "")
    pairs = "".join('<div class="intro-matchup" hidden>' +
                    image_tag(home, hname, "fixture-crest") + image_tag(away, aname, "fixture-crest") + '</div>'
                    for home, hname, away, aname in agenda_motion.get("matchups", []))

    opening_logo, opening_player, opening_notes, opening_chart = markup(brief.get("earlyThoughts", {}), logo_html)
    for key, value in {"LOGO": logo_html, "AGENDA": agenda, "METRICS": metrics,
                       "INTRO_LOGO": opening_logo, "INTRO_PLAYER": opening_player,
                       "INTRO_NOTES": opening_notes, "INTRO_CHART": opening_chart,
                       "INTRO_REVIEW_PLAYER": review_card, "INTRO_MATCHUPS": pairs,
                       "HOOK_TEXT": escape(str(brief.get("headlineDilemma") or "Which transfers are worth making?")),
                       "HOOK_FACTS": "".join(f"<li>{escape(fact)}</li>" for fact in brief.get("hookFacts", [])),
                       "DEADLINE": escape(brief.get("deadlineLabel") or ""),
                       "GW": str(brief["reviewGW"]), "NEXT": str(brief["nextGW"]),
                       "STATUS": escape(brief["status"]), "STAMP": escape(badge(brief["reviewSource"])),
                       "PLAYERS": "".join(player_rows), "PAYLOAD": payload}.items():
        template = template.replace("__"+key+"__", value)
    from .day1_hero_card import hero_css, hero_runtime
    return (template.replace("<style>", "<style>" + broadcast_fonts() + hero_css(), 1)
            .replace("<!--VX_HERO_RUNTIME-->", "<script>" + hero_runtime() + "</script>", 1))
