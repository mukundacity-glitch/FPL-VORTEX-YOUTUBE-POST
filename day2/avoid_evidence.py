"""An Avoid draft is about delaying a purchase, never automatically selling."""
from __future__ import annotations

from day2.buy_evidence import section_script, spoken_number
from day2.hold_evidence import fixture_phrase


def avoid_narration(e):
    n = len(e["last_appearances"])
    stats = e["last_appearance_totals"]
    name = e["spoken_name"]
    beats = [{"subheading":"Opening", "spoken":
              f"I'd wait before buying {name} at {e['price_m']:.1f} million. That's not the same as telling owners to sell."}]
    if n:
        values = []
        if stats["total_points"] is not None:
            values.append(f"{stats['total_points']} fantasy points")
        if e["position"] == "GKP":
            if stats["saves"] is not None:
                values.append(f"{stats['saves']} saves")
            if stats["clean_sheets"] is not None:
                values.append(f"{stats['clean_sheets']} clean sheets")
        elif stats["expected_goal_involvements"] is not None:
            values.append(f"{spoken_number(stats['expected_goal_involvements'])} expected goal involvements")
        if values:
            observed = " and ".join(((", ".join(values[:-1]), values[-1]))) if len(values)>1 else values[0]
            beats.append({"subheading":"What we've seen","spoken":f"In his last {n} completed appearances: {observed}."})
    else:
        beats.append({"subheading":"What we've seen", "spoken":
                      "There isn't enough completed match evidence to recommend spending a transfer here."})
    upcoming = e["upcoming_by_gameweek"]
    if upcoming:
        fixtures = fixture_phrase(upcoming[0])
        beats.append({"subheading":"Fixture check", "spoken":
                      f"Next up is {fixtures}. I wouldn't buy on the strength of one fixture."
                      if fixtures else "There's no fixture listed next Gameweek, so there's no need to rush in."})
    flagged = e["squad_status"] not in (None,"a") or e["availability_flag_pct"] not in (None,100)
    close = ("I'd reconsider after a clear fitness update and evidence that his minutes are back."
             if flagged else "I'd revisit if the role improves or there's a clear upgrade on the player you'd take out.")
    beats.append({"subheading":"What changes my mind", "spoken":close+" If you already own him, reassess the transfer separately."})
    return beats


def avoid_cards(profiles):
    return {pid: {"observed_avoid_evidence":e, "draft_narration":avoid_narration(e)}
            for pid,e in profiles.items()}


def avoid_script(brief):
    return section_script(brief,"avoid")
