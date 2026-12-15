"""Matched benchmark of original VORTEX and original official FPL difficulty."""
from math import isfinite
from .backtest import correlation
from .probabilities import band


def valid_fdr(value):
    return type(value) in (int, float) and isfinite(value) and 1 <= value <= 5


def official_rank_benchmark(rows, config):
    """Same fixture sides, same original information cutoff; no causal claim."""
    common = []
    for row in rows:
        for side, other in (("home", "away"), ("away", "home")):
            official = row.get("official_" + side + "_fdr")
            if not valid_fdr(official):
                continue
            goals, against = row[side + "_goals"], row[other + "_goals"]
            attack = band(row["arch_" + side + "_xg"], config["probability"]["attack_thresholds"])
            defence = band(row["arch_" + side + "_cs"], config["probability"]["defence_thresholds"])
            points = 3 if goals > against else 1 if goals == against else 0
            common.append((row["fixture_id"], row["gameweek"], official, attack, defence,
                           (attack + defence) / 2, goals, int(against == 0), points))
    def rho(x, y):
        return correlation([r[x] for r in common], [r[y] for r in common]) if len(common) >= 3 else None
    return {"status": "matched original pre-deadline forecasts" if common else "no matched original forecasts",
            "fixtures": len({r[0] for r in common}), "gameweeks": len({r[1] for r in common}),
            "team_observations": len(common), "metric": "Spearman rank correlation; more negative is better for these targets",
            "official_fpl": {"goals": rho(2, 6), "clean_sheets": rho(2, 7), "league_points": rho(2, 8)},
            "vortex": {"goals": rho(3, 6), "clean_sheets": rho(4, 7), "league_points": rho(5, 8)},
            "external_providers": {"FPL Copilot": "no authenticated timestamped comparator archive",
                                   "FPL Review": "no authenticated timestamped comparator archive"},
            "promotion": "none; descriptive benchmark, not proof of superiority"}
