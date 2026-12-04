# FPL-FDR backtest

reconstructed rolling-origin evaluation

Completed fixtures: 130. Selected forecast: baseline.

| Metric | Replayed VORTEX baseline | Challenger raw | Challenger calibrated |
|---|---:|---:|---:|
| goals_mae | 0.9262 | 0.9401 | 0.9354 |
| goals_rmse | 1.1605 | 1.1671 | 1.1678 |
| cs_brier | 0.1950 | 0.1951 | 0.1957 |
| cs_log_loss | 0.5780 | 0.5774 | 0.5788 |
| home_goal_bias | 0.0022 | 0.0036 | -0.0327 |
| away_goal_bias | 0.1169 | 0.0797 | 0.0428 |
| expected_vs_actual_league_points_spearman | 0.3331 | 0.2878 | 0.2864 |

## Limits

- Not original archived forecasts: historical xG revisions may be present.
- Current FDR_2026 producer and archived forecasts are unavailable.
- Historical odds, pressers and point-in-time injuries unavailable: excluded from backtest.
- Evaluation selects a research model; GW14 onwards is the untouched forward confirmation window.
- Points here are team league points. Player FPL-points correlations require historical team/player membership and fixture-level totals.

Higher maths does not establish improvement. The incumbent is retained unless the configured paired-evidence gate passes.