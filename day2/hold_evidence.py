"""Write private Hold narration without re-fetching data or guessing future fixtures."""
from __future__ import annotations

from day2.buy_evidence import phrase_list, section_script, spoken_number


def fixture_phrase(week):
    return phrase_list([f"{match['opponent']} {'at home' if match['home'] else 'away'}"
                         for match in week["matches"]])


def hold_narration(e):
    recent = e["last_appearance_totals"]
    appearances = e["last_appearances"]
    n = len(appearances)
    name = e["spoken_name"]
    window = f"the last {n} completed appearances" if n > 1 else "the last completed appearance"
    flagged = e["availability_flag_pct"] is not None or e["squad_status"] not in (None, "a")
    opening = (f"I'd wait for team news before making a call on {name}." if flagged else
               f"If you already own {name}, here's why I wouldn't rush to use a transfer.")
    beats = [{"subheading": "Opening", "spoken": opening}]
    pos = e["position"]
    lines = []
    if n and pos == "GKP":
        if recent["saves"] is not None:
            lines.append(f"{recent['saves']} saves")
        if recent["clean_sheets"] is not None:
            lines.append(f"{recent['clean_sheets']} clean sheets")
    elif n:
        if pos == "DEF" and recent["defensive_contribution"] is not None:
            lines.append(f"{recent['defensive_contribution']} defensive contributions")
        if recent["expected_goals"] is not None:
            lines.append(f"{spoken_number(recent['expected_goals'])} expected goals")
        if recent["expected_goal_involvements"] is not None and pos != "DEF":
            lines.append(f"{spoken_number(recent['expected_goal_involvements'])} expected goal involvements")
    if lines:
        beats.append({"subheading": "Underlying numbers",
                      "spoken": f"In {window}: {phrase_list(lines)}. That's recent performance, not a forecast."})
    if n:
        starts = recent["starts"]
        average = recent["minutes"] / n
        if n == 5 and starts == 5:
            text = f"He started all five, averaging {average:.0f} minutes."
        elif starts is not None and n > 1:
            text = f"He started {starts} of those {n} and averaged {average:.0f} minutes."
        else:
            text = f"He played {recent['minutes']} minutes across that sample."
        if flagged:
            text += " Check the availability flag before deciding."
        else:
            text += " I'd watch the next team sheet rather than assume his role is locked."
        beats.append({"subheading": "Minutes", "spoken": text})
        if recent["total_points"] is not None:
            beats.append({"subheading": "Output",
                          "spoken": f"He scored {recent['total_points']} fantasy points in {window}."})
    horizon = e["upcoming_by_gameweek"]
    if horizon:
        current = fixture_phrase(horizon[0])
        positional = f"Next up: {current}." if current else "No fixture is listed for the next gameweek."
        after = next((week for week in horizon[1:] if week["matches"]), None)
        if after:
            positional += f" After that, the next listed match-up is {fixture_phrase(after)} in gameweek {after['gameweek']}."
        if current and after:
            positional += " I wouldn't decide on a transfer from the next game alone."
        beats.append({"subheading": "Fixtures", "spoken": positional})
    closing = (
        "If you have cover, you can bench him and save the transfer. I'd reassess if his minutes fall, "
        "if team news changes, or if you've got a clear upgrade."
    )
    if flagged:
        closing = ("If he's cleared and you have cover, you can still save the transfer. "
                   "If he's ruled out and you can't cover him, compare replacements before deciding.")
    if not n:
        closing = "There isn't enough completed match evidence to call it a hold yet. I'd wait for team news and compare your options."
    beats.append({"subheading": "Closing", "spoken": closing})
    return beats


def hold_cards_from_profiles(profiles):
    return {pid: {"observed_hold_evidence": e, "draft_narration": hold_narration(e)}
            for pid, e in profiles.items()}


def hold_script(brief):
    return section_script(brief, "hold")
