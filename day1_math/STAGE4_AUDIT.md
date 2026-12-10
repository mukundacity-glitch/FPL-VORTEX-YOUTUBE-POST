# Stage 4a: local observation ingestion checkpoint (not Stage 4 completion)

- Existing official capture brackets bootstrap, fixtures and settled player events with freshness and identity checks. New CLI saves observations locally and explicitly marks forecasts and production disabled.
- Local CSV normalization ports the pure compute and penalty reconciliation routines from [pinned MY-FPL-DATA]( https://github.com/mukundacity-glitch/MY-FPL-DATA/blob/5a268e9962afeadc0bf49a54e315df16848d2bec/fpl_vortex_core/src/fpl_vortex_core/publishing/selected_rate_inputs.py ) (source commit 5a268e9962afeadc0bf49a54e315df16848d2bec). Removed checkout verification and publishing wrapper; supplied local CSV files are hashed and reconciled to official fixture identities. Historical source authenticity and data rights still require verification before use.
- No existing kernel, manifest, workflow, graphics, scheduling or publishing file changed.
- Nine new test cases supplied. The 41 existing tests passed on the user's Mac before this change. New tests and live API capture are not executed here; runtime DNS/network access is unavailable and the private repository cannot be cloned into this environment. Run local tests before relying on the checkpoint.
- No historical data was imported. Prior-season history, team context, direct approved historical source refresh, complete roster/role/gameweek/DEFCON normalization into calculate_predictions(), full fresh live forecast, FDR, scoring and historical benchmarking remain incomplete. No accuracy improvement or live forecast claimed.

Run from repository root:
```bash
python -B -m unittest discover -s day1_math/tests -v
python -B -m day1_math.live_observations --output /tmp/day1-live-observations
```
Optional local historical data input: add `--history-root /path/to/local/history` (contains data/YYYY-YYYY/players.csv and By Gameweek/GWn/ CSVs). No checkout required.
