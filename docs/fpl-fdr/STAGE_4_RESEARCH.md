# Stage 4 — team attack and defence research

Research branch only. The original incumbent, existing MAP challenger, production coefficients, promotion thresholds, graphics, Drive paths, schedule and unrelated workflows are unchanged.

The new offline `strength_research.py` runner compares a preregistered fixed MAP challenger with time-decay, xG/goals weighting, venue pooling, team shrinkage and promoted-team-prior ablations. All variants fit identical cutoff-admissible data. The inner objective is mean Poisson negative log likelihood from earlier outer predictions whose outcomes were available at the new cutoff. At least 30 fixtures and three gameweeks are needed; otherwise the fixed challenger is retained. The outer evaluation reports matched goals and clean-sheet metrics, paired GW-block intervals and conditional log-rate intervals. Conditional intervals are not calibrated predictive goal intervals.

Run on existing authorized files, without new data collection:

```sh
python -m fpl_fdr.strength_research --records training_matches.json --baseline backtest_predictions.json --bootstrap bootstrap-static.json --season 2026-2027 --output stage4_research.json
```

The records, bootstrap and evaluated rows can be extracted privately from verified existing archives containing those fields. Do not commit raw inputs or results containing restricted data. Output refuses to overwrite an existing file. `--strict` requires supplied original training availability and outcome availability timestamps; the tool checks timing, not provider authenticity. Legacy reconstructed results are development diagnostics only. The previously inspected GW1–13 sample must not be described as an independent test or retuned until it passes. No candidate has been independently validated or selected for production.

Remaining Stage 4 acceptance: run the ablations on verified matched development data, review sample coverage, quantify results, add only permissioned and timestamped manager/transfer/finishing/event features if justified, and collect independent untouched forward evidence. No coefficient change or automatic model promotion is authorized by this research report alone.

## Reconstructed development evaluation

Actual original archive SHA-256 and prior Actions artifact matched their recorded identities. A local reproduction of the branch's ablation loop using the archived production package evaluated 510 training matches and 130 matched outer fixtures. See `evidence/STAGE_4_DEVELOPMENT.json`. The fixed challenger was selected for GW1–3 and slower decay for GW4–13. CS log loss improved 0.56%, below the existing 1% gate, and the paired 95% interval crosses zero. Goals RMSE increased. This run is not execution of the exact branch source file; branch CI independently checks its implementation. No additional claims of performance, no tuning on the inspected sample, and no change to production.
