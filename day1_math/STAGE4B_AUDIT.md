# Stage 4B checkpoint: normalized historical observations

Stage 4A verified by user's Mac: 50/50 tests; 679 players, settled GW1–14; actual 11 MB official snapshot. Stage 4B uses the same original model data provider (FPL-Core-Insights, whose public README permits reuse with attribution), downloading only CSV observations from an immutable source commit and caching them with SHA-256 verification. Current season match/shot coverage reconciles against the fresh official settled schedule. Prior season contributes team priors only, preserving the upstream original scope. No separate Git checkout or provider executable code.

Original normalization functions derived from https://github.com/mukundacity-glitch/MY-FPL-DATA/blob/5a268e9962afeadc0bf49a54e315df16848d2bec/fpl_vortex_core/src/fpl_vortex_core/publishing/current_predictions.py. Preserved original red-card match exclusion, roster continuity baseline, current-season player history, and historical role assumptions. The provider warns lineup timings may be incomplete; source completeness and actual forecast accuracy still require validation. Hashes establish local consistency, not independent proof of data accuracy or original pre-deadline availability. No historical forecast is reused.

New tests supplied: 10. Expected total: 60; not executed in this environment. No live download or normalization run verified here. The official snapshot and historical data cache stay local to the user's machine. Stage 4C must run the existing forecast kernels on these arguments, validate output coverage/scoring, and handle pending/blank/double fixtures. Historical benchmarking is separate. No production files changed.

Run in the existing venv:
```bash
python -B -m unittest discover -s day1_math/tests -v
python -B -m day1_math.stage4b --history-cache /tmp/day1-history --output /tmp/day1-model-inputs
```

A completed Stage 4B prints historical_rates_normalized=true and forecast_recomputed=false; production_enabled must remain false.
