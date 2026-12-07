"""Honest five-scene Day 1 plans when a normal review/preview pair is impossible."""
from .adaptive import gameweek_context, revision_identity
from .snapshot import instant

KEYS = ("00_intro", "gw_review", "03_projected_goals", "02_fdr", "04_value_board")
TITLES = ("The Gameweek Brief", "Gameweek Review", "The Numbers Behind the Points",
          "Market Outlook", "The Value Board")


def boundary_mode(snapshot):
    data = snapshot.data
    if not data["fixtures"]:
        raise ValueError("Empty official season fixture feed cannot establish a blank week")
    ctx = gameweek_context(snapshot)
    nxt = ctx["preview_gw"]
    next_flags = [e["id"] for e in data["bootstrap"]["events"] if e.get("is_next") is True]
    if len(next_flags) > 1 or (next_flags and next_flags != [nxt]):
        raise ValueError("Inconsistent official upcoming event; wait for the feed to advance")
    if ctx["season_opening"]:
        return "season_opening"
    if ctx["season_closing"]:
        return "season_closing"
    if not any(f.get("event") == nxt for f in data["fixtures"]):
        return "blank_preview"
    return None


def plan(snapshot):
    mode = boundary_mode(snapshot)
    if mode is None:
        raise ValueError("Use the standard Day 1 notebook for an active review and scheduled preview")
    data = snapshot.data
    ctx = gameweek_context(snapshot)
    review, nxt = ctx["review_gw"], ctx["preview_gw"]
    label = {"season_opening":"Season opening", "season_closing":"Final deadline passed",
             "blank_preview":"Blank fixture schedule"}[mode]
    focus = ctx["focus_gw"]
    section = []
    def scene(headline, detail, voice):
        n=len(section)
        section.append(dict(key=KEYS[n], title=TITLES[n], headline=headline, detail=detail, narration=voice))
    fixtures = data["fixtures"]
    teams = {t["id"]:t.get("name") for t in data["bootstrap"]["teams"]}
    def name(team):
        result = teams[team]
        if not isinstance(result,str) or not result.strip():
            raise ValueError("Missing official team name")
        return result
    preview_matches = [f for f in fixtures if nxt is not None and f.get("event")==nxt]
    review_matches = [f for f in fixtures if review is not None and f.get("event")==review]
    if mode == "season_opening":
        when = instant(ctx["preview_deadline_utc"]).strftime("%d %B at %H:%M UTC")
        scene(f"Gameweek {nxt} is ahead", f"First deadline: {when}",
              f"Welcome to FPL Vortex. The first deadline on the official calendar is {when}. This is the opening brief for gameweek {nxt}.")
        scene("No previous gameweek", "No official deadline squad to review.",
              "There is no previous deadline to review. A manager score and a settled rank do not yet exist for this season.")
    elif mode == "season_closing":
        scene("No next deadline listed", f"Last official deadline: GW{review}.",
              f"The last deadline on the official calendar has passed. Gameweek {review} is the focus, but a deadline alone does not mean the scores are final.")
    else:
        scene(f"No fixtures assigned to GW{nxt}", f"The GW{nxt} deadline remains on the official calendar.",
              f"Welcome to FPL Vortex. The official feed currently assigns no matches to gameweek {nxt}. That does not cancel the deadline or prove that fixtures will not be rescheduled.")
    if review is not None:
        done, left = ctx["completed_count"], ctx["remaining_count"]
        status = "Official fixture results checked" if ctx["score_locked"] else "Fixture review is provisional"
        scene(f"GW{review}: {done} at full time", f"{left} not yet verified full time. {status}.",
              f"In gameweek {review}, {done} fixtures have reached verified full time, and {left} have not. {status}. This review does not substitute fixture totals for your manager's points.")
    # Display actual fixture facts; not xG, projections or an optimistic zero.
    completed = [f for f in review_matches if ctx["fixture_states"][f["id"]]=="COMPLETE"]
    if completed:
        goals=sum(f["team_h_score"]+f["team_a_score"] for f in completed)
        scene(f"{goals} goals in completed fixtures", f"GW{review}: {len(completed)} officially finished matches; not predicted goals.",
              f"Across {len(completed)} officially finished fixtures in gameweek {review}, the recorded scores add up to {goals} goals. These are recorded results, not projections.")
    else:
        scene("No completed-score sample", "No goals or forecast has been imputed.",
              "There is no completed-score sample for this review. Rather than treating missing data as zero, we leave the comparison unscored.")
    timed = sorted((f for f in preview_matches if f.get("kickoff_time")), key=lambda f:(instant(f["kickoff_time"]),f["id"]))
    if timed:
        first=timed[0]; h,a=name(first["team_h"]),name(first["team_a"])
        scene(f"{h} vs {a}", f"First listed kickoff: {instant(first['kickoff_time']).strftime('%d %b %H:%M UTC')}.",
              f"The first dated fixture listed for gameweek {nxt} is {h} against {a}. That is a fixture, not a recommendation to buy or sell.")
    else:
        msg = "No next gameweek in this season" if nxt is None else f"No dated fixture in GW{nxt}"
        scene(msg, "No fixture-based transfer target is claimed.",
              f"{msg}. A blank or absent fixture list cannot support a new fixture-based transfer recommendation.")
    assigned = len(preview_matches)
    scene("No verified projected XI", f"{assigned} assigned preview fixtures." if nxt is not None else "No upcoming official gameweek.",
          "The Value Board is withheld for this edition. Without a verified squad and matching planning inputs, naming a starting eleven or assigning expected points would be misleading.")
    return {"mode":mode,"season":data["season"],"label":label,"focus_gw":focus,"review_gw":review,
            "preview_gw":nxt,"snapshot_id":snapshot.snapshot_id,
            "content_revision":revision_identity(snapshot,ctx,render_version="day1-boundary-v1"),
            "scenes":section}
