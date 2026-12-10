"""Official 2026/27 player points, per fixture. This is not an xPts/BPS model.

Inputs are official, attributed event counts, not estimates or team totals.
Call once per fixture (never on double-gameweek aggregates). The provider
adjudicates assists, penalty saves, clean sheets, goals conceded including
post-dismissal goals, and final bonus points. We do not invent those inputs.
DEF's defensive_contribution is CBIT; MID/FWD includes ball recoveries.
"""
from __future__ import annotations

from dataclasses import dataclass, fields

SEASON = "2026-27"
RULE_SOURCES = (
    "https://www.premierleague.com/en/news/2174909/fpl-basics-scoring",
    "https://www.premierleague.com/en/news/4361991/whats-new-in-202526-fantasy-defensive-contributions",
    "https://www.premierleague.com/en/news/4661029/fpl-rules-copilot",
    "https://www.premierleague.com/en/news/2174907",
    "https://www.premierleague.com/en/news/4679879/whats-happening-with-fpl-chips-in-202627",
    "https://fantasy.premierleague.com/help/faqs",
)


@dataclass(frozen=True)
class FixtureEvents:
    """Single fixture; every field is required. Zero means confirmed zero."""
    minutes: int
    goals_scored: int
    assists: int
    clean_sheets: int
    goals_conceded: int
    saves: int
    penalties_saved: int
    penalties_missed: int
    yellow_cards: int
    red_cards: int
    own_goals: int
    bonus: int
    defensive_contribution: int


def score_fixture(season: str, position: str, events: FixtureEvents) -> dict[str, int]:
    """Return point components; sum the values for the player's fixture score."""
    if season != SEASON:
        raise ValueError(f"unsupported season: {season!r}; expected {SEASON}")
    if position not in ("GKP", "DEF", "MID", "FWD"):
        raise ValueError(f"unsupported FPL position: {position!r}")
    if not isinstance(events, FixtureEvents):
        raise TypeError("supply complete single-fixture FixtureEvents")
    e = events
    for field in fields(e):
        value = getattr(e, field.name)
        if type(value) is not int or value < 0:
            raise ValueError(f"{field.name} must be a nonnegative integer")
    if (e.minutes > 90 or e.bonus > 3 or e.red_cards > 1 or e.yellow_cards > 2
            or (e.yellow_cards == 2 and not e.red_cards) or e.clean_sheets > 1):
        raise ValueError("invalid single-fixture minutes, discipline, clean sheet or bonus")
    if e.clean_sheets and (e.minutes < 60 or e.goals_conceded):
        raise ValueError("credited clean sheet inconsistent with minutes or attributed goals conceded")
    goals = {"GKP": 10, "DEF": 6, "MID": 5, "FWD": 4}
    clean_sheet = {"GKP": 4, "DEF": 4, "MID": 1, "FWD": 0}
    threshold = {"DEF": 10, "MID": 12, "FWD": 12}.get(position)
    return {
        "minutes": int(e.minutes > 0) + int(e.minutes >= 60),
        "goals_scored": e.goals_scored * goals[position],
        "assists": 3 * e.assists,
        "clean_sheets": e.clean_sheets * clean_sheet[position],
        "goals_conceded": -(e.goals_conceded // 2) if position in ("GKP", "DEF") else 0,
        # FPL also credits saves to an outfield player deputising as goalkeeper.
        "saves": e.saves // 3,
        "penalties_saved": 5 * e.penalties_saved,
        "penalties_missed": -2 * e.penalties_missed,
        "own_goals": -2 * e.own_goals,
        "yellow_cards": 0 if e.red_cards else -e.yellow_cards,
        "red_cards": -3 * e.red_cards,
        "bonus": e.bonus,
        "defensive_contribution": 2 if threshold and e.defensive_contribution >= threshold else 0,
    }


def transfer_hit_points(season: str, transfers_made: int, free_transfers: int, *, chip: str | None = None) -> int:
    """Price a post-GW1 batch after the caller validates the chip and starting state.

    GW1's unlimited transfers, chip availability and multi-window manager state
    are separate planning concerns; never infer them from the final lineup.
    """
    _validate_chip(season, chip)
    if (type(transfers_made) is not int or transfers_made < 0
            or type(free_transfers) is not int or not 0 <= free_transfers <= 5):
        raise ValueError("Invalid post-GW1 transfer counts")
    return 0 if chip in ("wildcard", "free_hit") else 4 * max(0, transfers_made - free_transfers)


def _validate_chip(season, chip):
    if season != SEASON:
        raise ValueError(f"unsupported season: {season!r}; expected {SEASON}")
    if chip not in (None, "wildcard", "free_hit", "bench_boost", "triple_captain"):
        raise ValueError("Unsupported FPL chip identifier")


def score_manager_picks(season: str, scoring_xi, final_bench, *, captain: int, vice: int,
                        outcomes: dict, transfers_made: int, free_transfers: int,
                        chip: str | None = None) -> dict:
    """Apply captain, chip and hit math after a legal XI/auto-substitution decision.

    outcomes maps player IDs to official *gameweek* points and minutes, not one
    fixture in a double gameweek. This function must not run as a substitute
    for lineup selection, squad/club-budget validation or chip legality.
    """
    _validate_chip(season, chip)
    xi, bench = tuple(scoring_xi), tuple(final_bench)
    all_picks = xi + bench
    if (len(xi) != 11 or len(bench) != 4 or any(type(pid) is not int or pid < 1 for pid in all_picks)
            or len(set(all_picks)) != 15 or type(captain) is not int or type(vice) is not int
            or captain == vice or captain not in all_picks or vice not in all_picks):
        raise ValueError("Invalid scoring lineup or captain and vice")
    if not set(all_picks) <= outcomes.keys():
        raise ValueError("Missing official manager-pick outcomes")
    for pid in all_picks:
        row = outcomes[pid]
        if type(row["points"]) is not int or type(row["minutes"]) is not int or row["minutes"] < 0:
            raise ValueError("Invalid official player points or minutes")
    for leader in (captain, vice):
        if outcomes[leader]["minutes"] > 0 and leader not in xi:
            raise ValueError("An appearing original captain/vice cannot be removed by auto-substitution")
    effective = captain if outcomes[captain]["minutes"] > 0 else vice if outcomes[vice]["minutes"] > 0 else None
    headcount = 15 if chip == "bench_boost" else 11
    base = sum(outcomes[pid]["points"] for pid in all_picks[:headcount])
    extra = (2 if chip == "triple_captain" else 1) * outcomes[effective]["points"] if effective else 0
    hits = transfer_hit_points(season, transfers_made, free_transfers, chip=chip)
    return dict(effective_captain=effective, captain_bonus=extra, gross_points=base+extra,
                hit_points=hits, net_points=base+extra-hits)
