"""Prospective congestion diagnostics; never change incumbent coefficients."""
from math import isfinite
from statistics import mean


def congestion_report(rows):
    groups = {"under_72h": [], "72h_or_more": []}
    missing = 0
    for row in rows:
        for side, other in (("home", "away"), ("away", "home")):
            rest = (row.get("listed_rest") or {}).get(side) or {}
            days = rest.get("days")
            if (rest.get("basis") != "all club competitions" or type(days) not in (int, float)
                    or not isfinite(days) or days <= 0):
                missing += 1
                continue
            goals = row[side + "_goals"]
            cs = int(row[other + "_goals"] == 0)
            pg, pc = row["arch_" + side + "_xg"], row["arch_" + side + "_cs"]
            groups["under_72h" if days < 3 else "72h_or_more"].append((goals, cs, pg, pc))
    result = {}
    for key, items in groups.items():
        result[key] = {"team_observations": len(items), "actual_goals": mean(x[0] for x in items) if items else None,
                       "projected_goals": mean(x[2] for x in items) if items else None,
                       "goal_residual_actual_minus_expected": mean(x[0]-x[2] for x in items) if items else None,
                       "actual_cs_rate": mean(x[1] for x in items) if items else None,
                       "projected_cs_rate": mean(x[3] for x in items) if items else None,
                       "cs_residual_actual_minus_expected": mean(x[1]-x[3] for x in items) if items else None}
    sufficient = all(v["team_observations"] >= 30 for v in result.values())
    return {"status": "descriptive comparison; not causal" if sufficient else "insufficient verified complete rest coverage",
            "groups": result, "excluded_team_observations": missing,
            "residual_difference_short_minus_normal": {
                k: result["under_72h"][k] - result["72h_or_more"][k] if sufficient else None
                for k in ("goal_residual_actual_minus_expected", "cs_residual_actual_minus_expected")},
            "minimum_per_group": 30, "applied_to_model": False,
            "limitation": "Schedule known before deadline; actual cup rescheduling and team/opponent confounding not controlled."}
