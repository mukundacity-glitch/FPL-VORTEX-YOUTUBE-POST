"""Deadline-based walk-forward evaluation with earlier-fold-only CS calibration."""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

import numpy as np
from scipy.stats import spearmanr

from .probabilities import band, calibrated, calibrator, score_matrix, summary
from .strength import fit


def correlation(a, b) -> float | None:
    """A constant rating/outcome has undefined correlation, never a fabricated zero."""
    if len(a) < 2 or len(set(a)) < 2 or len(set(b)) < 2:
        return None
    value = float(spearmanr(a, b).statistic)
    return value if np.isfinite(value) else None


def metrics(rows: list[dict], prefix: str, config: dict) -> dict:
    """Score goals, CS, home/away bias, rating ranks and league-points ranks."""
    actual, predicted, odds, cs, afdr, dfdr, league_points, expected_points, conceded_points = [], [], [], [], [], [], [], [], []
    bias = {"home": [], "away": []}
    for r in rows:
        for side, other in (("home", "away"), ("away", "home")):
            goals = r[side + "_goals"]
            ga = r[other + "_goals"]
            prediction = r[prefix + side + "_xg"]
            probability = r[prefix + side + "_cs"]
            actual.append(goals)
            predicted.append(prediction)
            odds.append(probability)
            cs.append(int(ga == 0))
            bias[side].append(prediction - goals)
            afdr.append(band(prediction, config["probability"]["attack_thresholds"]))
            dfdr.append(band(probability, config["probability"]["defence_thresholds"]))
            league_points.append(3 if goals > ga else 1 if goals == ga else 0)
            conceded_points.append(3 if ga > goals else 1 if ga == goals else 0)
            expected_points.append(r[prefix + side + "_expected_points"])
    p = np.clip(odds, config["probability"]["epsilon"], 1 - config["probability"]["epsilon"])
    y = np.asarray(cs)
    residual = np.asarray(predicted) - np.asarray(actual)
    curve = []
    for lower, upper in zip(np.linspace(0, 1, config["calibration"]["bins"] + 1)[:-1], np.linspace(0, 1, config["calibration"]["bins"] + 1)[1:]):
        mask = (p >= lower) & ((p < upper) if upper < 1 else (p <= upper))
        if mask.any():
            curve.append({"lower": float(lower), "upper": float(upper), "count": int(mask.sum()), "predicted": float(p[mask].mean()), "observed": float(y[mask].mean())})
    hits = 0
    for r in rows:
        truth = 0 if r["home_goals"] > r["away_goals"] else 1 if r["home_goals"] == r["away_goals"] else 2
        chances = [r[prefix+"home_win"], r[prefix+"draw"], r[prefix+"away_win"]]
        best = max(chances)
        # Tied highest probabilities do not count as a unique correct forecast.
        hits += int(chances.count(best) == 1 and chances[truth] == best)
    return {"fixtures": len(rows), "team_observations": len(actual),
            "wdl_hits": hits, "wdl_accuracy": hits / len(rows), "goals_mae": float(np.abs(residual).mean()),
            "goals_rmse": float(np.sqrt(np.mean(residual ** 2))), "cs_brier": float(np.mean((p - y) ** 2)),
            "cs_log_loss": float(-np.mean(y * np.log(p) + (1 - y) * np.log1p(-p))),
            "home_goal_bias": float(np.mean(bias["home"])), "away_goal_bias": float(np.mean(bias["away"])),
            "attack_fdr_vs_goals_scored_spearman": correlation(afdr, actual),
            "attack_fdr_vs_league_points_scored_spearman": correlation(afdr, league_points),
            "defence_fdr_vs_goals_conceded_spearman": correlation(dfdr, [r[other + "_goals"] for r in rows for other in ("away", "home")]),
            "defence_fdr_vs_league_points_conceded_spearman": correlation(dfdr, conceded_points),
            "expected_vs_actual_league_points_spearman": correlation(expected_points, league_points), "cs_calibration": curve}


def paired_interval(rows: list[dict], config: dict) -> dict:
    """Cluster by GW, keeping both sides of a fixture and shared shocks together."""
    grouped = {}
    eps = config["probability"]["epsilon"]
    for r in rows:
        losses = {}
        for prefix in ("base_", "new_"):
            losses[prefix] = 0.
            for side, other in (("home", "away"), ("away", "home")):
                p = np.clip(r[prefix + side + "_cs"], eps, 1 - eps)
                y = int(r[other + "_goals"] == 0)
                losses[prefix] -= (y * np.log(p) + (1 - y) * np.log1p(-p)) / 2
        grouped.setdefault(r["gameweek"], []).append(losses["base_"] - losses["new_"])
    groups = list(grouped.values())
    rng = np.random.default_rng(config["probability"]["seed"])
    values = [float(np.mean([v for i in rng.integers(0, len(groups), size=len(groups)) for v in groups[i]])) for _ in range(config["backtest"]["bootstrap_samples"])]
    alpha = config["backtest"]["bootstrap_alpha"]
    low, high = np.quantile(values, [alpha / 2, 1 - alpha / 2])
    return {"metric": "baseline minus challenger CS log loss", "lower": float(low), "upper": float(high), "clusters": len(groups), "level": 1 - alpha}


def run(baseline: list[dict], records: list[dict], boot: dict, config: dict, output: Path) -> tuple[dict, dict]:
    """Fit each candidate fold without its outcomes; score all available completed GWs."""
    ids = [int(t["id"]) for t in boot["teams"]]
    season_year = min(int(e["deadline_time"][:4]) for e in boot["events"])
    season = f"{season_year}-{season_year + 1}"
    probabilities, outcomes, evaluated = [], [], []
    for gw in sorted({r["gameweek"] for r in baseline}):
        fold = [r for r in baseline if r["gameweek"] == gw]
        cutoff = datetime.fromisoformat(fold[0]["cutoff"])
        state = fit(records, cutoff, ids, config["strength"], season)
        fitted = calibrator(probabilities, outcomes, config["calibration"], config["probability"]["epsilon"])
        updates = []
        for old in fold:
            r = dict(old)
            base = summary(score_matrix(r["baseline_home_xg"], r["baseline_away_xg"], 0., config["probability"]))
            rates = state.rates(r["home_team_id"], r["away_team_id"])
            matrix = score_matrix(*rates, state.rho, config["probability"])
            raw = summary(matrix)
            new = summary(calibrated(matrix, fitted, config["probability"]))
            for prefix, values in (("base_", base), ("raw_", raw), ("new_", new)):
                r.update({prefix + k: v for k, v in values.items()})
            for side, other in (("home", "away"), ("away", "home")):
                updates.append((raw[side + "_cs"], int(r[other + "_goals"] == 0)))
            r["calibration_training_observations"] = fitted["observations"]
            evaluated.append(r)
        probabilities.extend(v[0] for v in updates)
        outcomes.extend(v[1] for v in updates)
    if not evaluated:
        report = {"status": "no completed fixtures", "selected": "baseline", "fixtures": 0}
        final = calibrator([], [], config["calibration"], config["probability"]["epsilon"])
    else:
        scores = {key: metrics(evaluated, prefix, config) for key, prefix in (("baseline", "base_"), ("challenger_raw", "raw_"), ("challenger_calibrated", "new_"))}
        interval = paired_interval(evaluated, config)
        base, candidate = scores["baseline"], scores["challenger_calibrated"]
        gain = (base["cs_log_loss"] - candidate["cs_log_loss"]) / base["cs_log_loss"]
        enough = len(evaluated) >= config["backtest"]["selection_min_fixtures"]
        passed = enough and interval["lower"] > 0 and gain >= config["backtest"]["selection_min_relative_gain"] and candidate["goals_rmse"] <= base["goals_rmse"] + config["backtest"]["goal_rmse_tolerance"]
        report = {"status": "reconstructed rolling-origin evaluation", "selected": "challenger" if passed else "baseline", "fixtures": len(evaluated),
                  "gameweeks": sorted({r["gameweek"] for r in evaluated}), "metrics": scores, "paired_log_loss_gain_interval": interval,
                  "selection_passed": passed, "relative_cs_log_loss_gain": gain,
                  "limitations": ["Not original archived forecasts: historical xG revisions may be present.", "Current FDR_2026 producer and archived forecasts are unavailable.", "Historical odds, pressers and point-in-time injuries unavailable: excluded from backtest.", "Evaluation selects a research model; GW14 onwards is the untouched forward confirmation window.", "Points here are team league points. Player FPL-points correlations require historical team/player membership and fixture-level totals."]}
        final = calibrator(probabilities, outcomes, config["calibration"], config["probability"]["epsilon"])
    report['historical_timing'] = {'certified':False, 'availability_tagged_matches':sum(bool(r.get('available_at_utc') and r.get('fetched_at_utc')) for r in records),
                                   'status':'Availability-tagged rows are filtered at each fold; untagged historical archives remain reconstructed diagnostics',
                                   'limitation':'Original historical xG revisions and fixture/membership snapshots cannot be recovered from event dates'}
    report['data_quality'] = {'archive_matches':len(records), 'matches_missing_some_xg':sum(r['home_xg'] is None or r['away_xg'] is None for r in records),
                              'red_card_matches':sum(bool(r['red_card']) for r in records),
                              'red_card_policy':'challenger downweights; incumbent source may omit unverified historical incident timing'}
    output.mkdir(parents=True, exist_ok=True)
    (output / "backtest_predictions.json").write_text(json.dumps(evaluated, indent=2))
    (output / "backtest_report.json").write_text(json.dumps(report, indent=2))
    (output / "calibrator.json").write_text(json.dumps(final, indent=2))
    lines = ["# FPL-FDR backtest", "", str(report["status"]), "", f"Completed fixtures: {len(evaluated)}. Selected forecast: {report['selected']}.", ""]
    if evaluated:
        lines += ["| Metric | Replayed VORTEX baseline | Challenger raw | Challenger calibrated |", "|---|---:|---:|---:|"]
        for key in ("goals_mae", "goals_rmse", "cs_brier", "cs_log_loss", "home_goal_bias", "away_goal_bias", "expected_vs_actual_league_points_spearman"):
            lines.append("| " + key + " | " + " | ".join(f"{report['metrics'][m][key]:.4f}" if report['metrics'][m][key] is not None else "undefined" for m in ("baseline", "challenger_raw", "challenger_calibrated")) + " |")
        lines += ["", "## Limits", "", *["- " + s for s in report["limitations"]], "", "Higher maths does not establish improvement. The incumbent is retained unless the configured paired-evidence gate passes."]
    (output / "BACKTEST.md").write_text("\n".join(lines))
    if evaluated:
        plot_calibration(report, output)
    return report, final


def plot_calibration(report: dict, output: Path) -> None:
    """A reproducible reliability diagram with observed sample counts in every bin."""
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    with plt.rc_context({'font.family':'DejaVu Sans','font.size':13,'text.color':'#f6f5fa','axes.labelcolor':'#f6f5fa','xtick.color':'#c9c3d9','ytick.color':'#c9c3d9'}):
        fig, ax = plt.subplots(figsize=(9.6,5.4),dpi=200,facecolor='#100d20')
        ax.set_facecolor('#191629')
        ax.plot([0,1],[0,1],color='#aaa2bb',linestyle='--',label='Perfect calibration')
        for key,label,color in [('baseline','VORTEX baseline','#70e0ee'),('challenger_raw','Challenger raw','#bf83ff'),('challenger_calibrated','Challenger calibrated','#ffb76b')]:
            curve=report['metrics'][key]['cs_calibration']
            ax.plot([p['predicted'] for p in curve],[p['observed'] for p in curve],marker='o',color=color,label=label)
            for p in curve:
                ax.annotate(str(p['count']),(p['predicted'],p['observed']),xytext=(4,4),textcoords='offset points',fontsize=8,color=color)
        ax.set(xlim=(0,1),ylim=(0,1),xlabel='Predicted clean-sheet probability',ylabel='Observed clean-sheet frequency',title=f"FPL VORTEX — {report['fixtures']} reconstructed fixture forecasts")
        ax.grid(alpha=.15)
        ax.legend(facecolor='#191629',labelcolor='#f6f5fa',fontsize=10,loc='lower right')
        fig.text(.1,.015,'Numbers show bin sample sizes. Earlier-fold calibration only. Historical odds and news excluded.',fontsize=9,color='#c9c3d9')
        fig.tight_layout(rect=(0,.04,1,1))
        fig.savefig(output/'calibration.png',facecolor=fig.get_facecolor())
        fig.savefig(output/'calibration.svg',facecolor=fig.get_facecolor())
        plt.close(fig)


def run_incumbent(baseline, config, output):
    """Daily replay of the selected production equations; no second model is fitted."""
    evaluated = []
    for old in baseline:
        r = dict(old)
        values = summary(score_matrix(r["baseline_home_xg"], r["baseline_away_xg"], 0., config["probability"]))
        r.update({"base_" + k: v for k,v in values.items()})
        evaluated.append(r)
    scores = metrics(evaluated, "base_", config) if evaluated else None
    report = {"status":"reconstructed rolling-origin incumbent evaluation",
              "selected":"baseline", "fixtures":len(evaluated),
              "gameweeks":sorted({r["gameweek"] for r in evaluated}),
              "metrics":{"baseline":scores} if scores else {},
              "selection_passed":False,
              "limitations":["Historical replay, not original live odds or injury forecasts.",
                             "Only one production model; archived research retained separately."]}
    output.mkdir(parents=True, exist_ok=True)
    (output/"backtest_predictions.json").write_text(json.dumps(evaluated, indent=2))
    (output/"backtest_report.json").write_text(json.dumps(report, indent=2))
    final = {"status":"not used by the selected incumbent"}
    (output/"calibrator.json").write_text(json.dumps(final, indent=2))
    lines = ["# FPL-FDR incumbent daily backtest", "", report["status"], "",
             f"Completed fixtures: {len(evaluated)}."]
    if scores:
        lines += [f"Goals RMSE: {scores['goals_rmse']:.4f}",
                  f"CS Brier: {scores['cs_brier']:.4f}",
                  f"W/D/L match rate: {scores['wdl_hits']}/{len(evaluated)} ({scores['wdl_accuracy']:.1%})"]
    lines += ["", *report["limitations"]]
    (output/"BACKTEST.md").write_text("\n".join(lines))
    return report, final
