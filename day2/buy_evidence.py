"""Build private Buy-section evidence and narration from settled hub inputs."""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path

DISPLAY_MATCHES = 5
FIXTURE_GAMEWEEKS = 5
COMPARISON_MINUTES = 450
METRICS = ("total_points", "goals_scored", "assists", "expected_goals",
           "expected_goal_involvements", "starts", "saves", "clean_sheets", "defensive_contribution")


def metric(value):
    if value is None:
        return None
    if isinstance(value, bool):
        raise ValueError("Boolean is not player evidence")
    number = float(value)
    if not math.isfinite(number):
        raise ValueError("Non-finite player evidence")
    return int(number) if number.is_integer() else number


def complete_sum(values):
    values = list(values)
    return None if not values or any(v is None for v in values) else sum(values)


def hub_artifacts(directory, manifest):
    staged = {}
    for key in ("bootstrap", "history", "fixtures"):
        raw = (Path(directory) / f"{key}.json").read_bytes()
        if hashlib.sha256(raw).hexdigest() != manifest["files"][key]:
            raise ValueError(f"Verified MY-FPL-DATA {key} checksum mismatch")
        staged[key] = json.loads(raw)
    if sorted(map(int, staged["history"])) != manifest["finished_gameweeks"]:
        raise ValueError("History does not match verified settled rounds")
    return staged


def weekly_totals(history):
    by_player = {}
    for week in history.values():
        for row in week:
            by_player.setdefault(row["id"], []).append(row["stats"])
    return {
        pid: {k: complete_sum(metric(s.get(k)) for s in stats)
              for k in ("minutes", *METRICS)}
        for pid, stats in by_player.items()
    }


def recent_matches(history, fixtures, pid):
    matches = {}
    for gw, week in history.items():
        row = next((r for r in week if r["id"] == pid), None)
        if row is None:
            continue
        seen = set()
        played = []
        for note in row.get("explain", []):
            fid = note["fixture"]
            fields = {r["identifier"]: metric(r.get("value")) for r in note["stats"]}
            if fid in seen or fid in matches:
                raise ValueError(f"Duplicate appearance for player {pid}, fixture {fid}")
            seen.add(fid)
            minutes = fields.get("minutes", 0)
            if minutes is None or minutes < 0:
                raise ValueError(f"Missing or invalid minutes for player {pid}, fixture {fid}")
            if not minutes:
                continue
            fixture = fixtures.get(fid)
            if (not fixture or fixture["event"] != int(gw) or not fixture.get("kickoff_time")
                    or not (fixture["finished"] or fixture["finished_provisional"])):
                raise ValueError(f"Unsettled or unidentified appearance for player {pid}, fixture {fid}")
            # Preserve an explicit match-provider entry minute only if present; never
            # calculate 90 minus minutes as a claimed substitution timestamp.
            exact_entry=note.get("substitution_minute")
            if type(exact_entry) is int and 0<exact_entry<=130:
                fields["_entry_minute"]=exact_entry
            played.append((fixture, fields, minutes))
        if sum(item[2] for item in played) != metric(row["stats"].get("minutes")):
            raise ValueError(f"Fixture minutes do not reconcile for player {pid}, GW{gw}")
        for fixture, fields, minutes in played:
            stats = {k: fields.get(k) for k in METRICS}
            if len(played) == 1:
                stats = {k: metric(row["stats"].get(k)) if v is None else v for k, v in stats.items()}
            matches[fixture["id"]] = {"fixture_id": fixture["id"], "gameweek": int(gw),
                "kickoff": fixture["kickoff_time"], "minutes": minutes, **stats, "substitution_minute":fields.get("_entry_minute")}
    from day2.data import _timestamp as timestamp
    return sorted(matches.values(), key=lambda line: (timestamp(line["kickoff"]), line["fixture_id"]))[-DISPLAY_MATCHES:]


def fixtures_ahead(fixtures, teams, club, target):
    from day2.data import _timestamp as timestamp
    result = []
    for gw in range(target, min(target + FIXTURE_GAMEWEEKS, 39)):
        matches = [f for f in fixtures if f["event"] == gw and club in (f["team_h"], f["team_a"])]
        matches.sort(key=lambda row: (row["kickoff_time"] is None,
                                      timestamp(row["kickoff_time"]) if row["kickoff_time"] else None, row["id"]))
        result.append({"gameweek": gw, "matches": [
            {"fixture_id": f["id"], "home": f["team_h"] == club, "kickoff": f["kickoff_time"],
             "opponent": teams[f["team_a"] if f["team_h"] == club else f["team_h"]]["name"]}
            for f in matches]})
    return result


def value_rank(players, totals, target):
    def ratio(p):
        row = totals.get(p["id"], {})
        minutes, points = row.get("minutes"), row.get("total_points")
        if minutes is None or minutes < COMPARISON_MINUTES or points is None or not p["now_cost"]:
            return None
        return points / (p["now_cost"] / 10)
    value = ratio(target)
    if value is None:
        return None
    eligible = [ratio(p) for p in players if p["element_type"] == target["element_type"]
                and p["now_cost"] <= target["now_cost"] and p.get("status") != "u"]
    comparable = [v for v in eligible if v is not None]
    return {"rank": 1 + sum(v > value for v in comparable), "cohort_size": len(comparable),
            "min_minutes": COMPARISON_MINUTES, "cohort": "same position, at or below current price"}


def position_xgi_rank(players, totals, target):
    eligible = {}
    for p in players:
        if p["element_type"] != target["element_type"] or p.get("status") == "u":
            continue
        row = totals.get(p["id"], {})
        minutes, xgi = row.get("minutes"), row.get("expected_goal_involvements")
        if minutes is not None and minutes >= COMPARISON_MINUTES and xgi is not None:
            eligible[p["id"]] = xgi
    if target["id"] not in eligible:
        return None
    xgi = eligible[target["id"]]
    return {"rank": 1 + sum(v > xgi for v in eligible.values()),
            "cohort_size": len(eligible), "min_minutes": COMPARISON_MINUTES,
            "cohort": "same position", "measure": "settled cumulative xGI"}


def profile(data, manifest, player, totals, fixture_index, teams):
    pid = player["id"]
    completed = totals.get(pid, {})
    count = metric(completed.get("minutes"))
    price = player["now_cost"] / 10
    points = completed.get("total_points")
    latest = recent_matches(data["history"], fixture_index, pid)
    observed = {k: complete_sum(r[k] for r in latest) for k in ("minutes", *METRICS)}
    projected = fixtures_ahead(fixture_index.values(), teams, player["team"], manifest["next_gameweek"])
    return {
        "hub_revision": manifest["hub_revision"], "as_of": manifest["source_snapshot_at"],
        "observed_through_gameweek": manifest["finished_gameweeks"][-1],
        "player_id": pid, "name": f"{player['first_name']} {player['second_name']}",
        "spoken_name": (f"{player['first_name']} {player['second_name']}" if "." in player["web_name"]
                        else f"{player['first_name']} {player['web_name']}"
                        if player["web_name"] != player["first_name"] and player["web_name"] in player["second_name"]
                        else player["web_name"]),
        "club": teams[player["team"]]["name"], "price_m": price, "position_id": player["element_type"],
        "position": next((row["singular_name_short"] for row in data["bootstrap"].get("element_types", [])
                          if row["id"] == player["element_type"]), None),
        "ownership_pct": metric(player.get("selected_by_percent")),
        "availability_flag_pct": metric(player.get("chance_of_playing_next_round")),
        "squad_status": player.get("status"), "settled_totals": completed,
        "points_per_million": points / price if points is not None and price else None,
        "historical_xg_per_90": (90 * completed["expected_goals"] / count
                                  if count and completed.get("expected_goals") is not None else None),
        "historical_xgi_per_90": (90 * completed["expected_goal_involvements"] / count
                                   if count and completed.get("expected_goal_involvements") is not None else None),
        "observed_value_rank": value_rank(data["bootstrap"]["elements"], totals, player),
        "observed_xgi_rank": position_xgi_rank(data["bootstrap"]["elements"], totals, player),
        "last_appearances": latest, "last_appearance_totals": observed,
        "upcoming_by_gameweek": projected,
    }


def spoken_number(n):
    return f"{n:.2f}".rstrip("0").rstrip(".")


def phrase_list(values):
    return ", ".join(values[:-1]) + " and " + values[-1] if len(values) > 1 else "".join(values)


def narration(evidence):
    name, price = evidence["spoken_name"], evidence["price_m"]
    settled = evidence["settled_totals"]
    recent = evidence["last_appearance_totals"]
    n = len(evidence["last_appearances"])
    window = f"his last {n} appearances" if n > 1 else "his last appearance"
    position = evidence["position"]
    opening = {
        "GKP": f"Before spending {price:.1f} million on {name}, I'd ask what that keeper transfer actually solves.",
        "DEF": f"If defence is where your team needs work, here's the case for {name} at {price:.1f} million.",
        "FWD": f"Is {name} worth a transfer at {price:.1f} million? Here's what I'd weigh up.",
    }.get(position, f"Let's look at what {price:.1f} million buys you with {name}.")
    beats = [{"subheading": "Opening", "spoken": opening}]
    if settled.get("total_points") is not None:
        text = f"He has {settled['total_points']} points through the last settled gameweek."
        rank = evidence["observed_value_rank"]
        if rank and rank["cohort_size"] >= 3 and rank["rank"] <= 3:
            text += f" For past points per million, he ranks {rank['rank']} out of {rank['cohort_size']} at his position and price or cheaper."
        beats.append({"subheading": "Value", "spoken": text})
    if n and recent["total_points"] is not None:
        text = f"In {window}, he scored {recent['total_points']} fantasy points."
        if position != "GKP" and recent["goals_scored"] is not None and recent["goals_scored"] > 0:
            g = recent["goals_scored"]
            text += f" That included {g} {'goal' if g == 1 else 'goals'}."
        beats.append({"subheading": "Form", "spoken": text})
    if n:
        underlying = None
        if position == "GKP":
            if recent["saves"] is not None and recent["clean_sheets"] is not None:
                underlying = f"He made {recent['saves']} saves and kept {recent['clean_sheets']} clean sheets in {window}."
        elif position == "DEF" and recent["defensive_contribution"] is not None:
            underlying = (f"He recorded {recent['defensive_contribution']} defensive contributions in {window}. "
                          "That adds another route to points when the clean sheet goes.")
        elif recent["expected_goals"] is not None:
            xg = recent["expected_goals"]
            underlying = (f"He had {spoken_number(xg)} expected goals in {window}. "
                          "That's a measure of the chances he's had, not what he's guaranteed next.")
        if underlying:
            beats.append({"subheading": "Underlying numbers", "spoken": underlying})
    if n:
        mins, starts = recent["minutes"], recent["starts"]
        if starts == n and n == 5:
            text = f"He started all five and played {mins} minutes."
        elif starts is not None:
            text = f"He started {starts} of those {n} matches and played {mins} minutes."
        else:
            text = f"He played {mins} minutes in {window}."
        if evidence["availability_flag_pct"] is not None or evidence["squad_status"] not in (None, "a"):
            text += " There's an availability flag, so check team news before you move."
        else:
            text += " That tells us how he's been used, not whether he'll start the next one."
        beats.append({"subheading": "Minutes", "spoken": text})
    upcoming = evidence["upcoming_by_gameweek"]
    if upcoming:
        next_round = upcoming[0]["matches"]
        names = [f"{f['opponent']} {'at home' if f['home'] else 'away'}" for f in next_round]
        later = [f"{f['opponent']} {'at home' if f['home'] else 'away'}"
                 for week in upcoming[1:] for f in week["matches"]]
        text = "Next up: " + phrase_list(names) + "." if names else "No fixture is listed for the next gameweek."
        if later:
            text += " After that: " + phrase_list(later) + "."
        blanks = [str(week["gameweek"]) for week in upcoming[1:] if not week["matches"]]
        if blanks:
            text += " No fixture is currently listed for " + phrase_list([f"gameweek {g}" for g in blanks]) + "."
        beats.append({"subheading": "Fixtures", "spoken": text})
    closing = {
        "GKP": "If your keeper is fit and has usable fixtures, I'd save the transfer. Spend here only if it fixes a real problem.",
        "DEF": "I'd make this move for a defender you expect to start most weeks, not for a one-week punt. Check team news before spending the transfer.",
    }.get(position, "I'd make the move only if it improves your starting eleven or pays for a better move elsewhere. "
                    "If it's a sideways switch for a four-point hit, I'd save the transfer.")
    beats.append({"subheading": "Closing", "spoken": closing})
    return beats


def build_player_evidence(directory, manifest, player_ids):
    if not player_ids:
        return {}
    data = hub_artifacts(directory, manifest)
    players = {p["id"]: p for p in data["bootstrap"]["elements"]}
    totals = weekly_totals(data["history"])
    fixtures = {f["id"]: f for f in data["fixtures"]}
    teams = {t["id"]: t for t in data["bootstrap"]["teams"]}
    return {pid: profile(data, manifest, players[pid], totals, fixtures, teams)
            for pid in dict.fromkeys(player_ids)}


def buy_cards_from_profiles(profiles):
    return {pid: {"observed_buy_evidence": e, "draft_narration": narration(e)}
            for pid, e in profiles.items()}


def build_buy_cards(directory, manifest, player_ids):
    return buy_cards_from_profiles(build_player_evidence(directory, manifest, player_ids))


def section_script(brief, section):
    lines = [f"# Day 2 · GW{brief['gameweek']} {section.title()} research · private narration draft", "",
             "Observed evidence only. Forecast verdicts and publication are not enabled.", ""]
    candidates = brief["sections"].get(section, [])
    if not candidates:
        lines += ["No reviewed candidates for this section. No narration generated.", ""]
    for candidate in candidates:
        lines += [f"## {candidate['name']} · {candidate['club']}", ""]
        for beat in candidate.get("draft_narration", []):
            lines += [f"### {beat['subheading']}", "", beat["spoken"], ""]
    return "\n".join(lines) + "\n"


def buy_script(brief):
    return section_script(brief, "buy")
