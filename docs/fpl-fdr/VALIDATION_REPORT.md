# Stage 1 validation report

Baseline commit: `1b9b261d82fb012dfb4296efb0381f1eb66e3e88`.
Verified baseline artifact: [FPL-FDR run 47443426771](https://github.com/mukundacity-glitch/FPL-VORTEX-YOUTUBE-POST/actions/runs/47443426771), ZIP SHA-256 `949a0dee4cbab1e8ca686f103dcb5107fd53e20d2de216955b17ace09aec54c1`.

## Mathematics and no-regression evidence

Existing team-model code, parameters, selection, rendering, workflows and Drive code have no edits. All 45 pre-existing protected files match `evidence/PROTECTED_FILES.json` exactly. Added modules have no import or call from production calculation code. Historical coverage remains 510 archived matches and 130 backtest fixtures / 260 observations.

A real non-publishing local pipeline run fetched/validated official data, verified 53 immutable Core CSVs and 24 red-card incidents, rebuilt the incumbent and executed the complete historical evaluation. Every value in the baseline/challenger `metrics` objects matched the verified artifact exactly. Recomputed values are not improvements:

| Metric | Incumbent before = after | Calibrated challenger before = after |
|---|---:|---:|
| Goals MAE | 0.9262050973395193 | 0.9353766425254275 |
| Goals RMSE | 1.1605379701818346 | 1.1678077750538993 |
| CS Brier | 0.19498005346838848 | 0.19570909157945154 |
| CS log loss | 0.5779802016218389 | 0.5788188983378484 |
| League-points Spearman | 0.33310570955821417 | 0.2863933592363911 |

Incumbent remains selected; no challenger promotion or predictive-superiority claim. `evidence/BASELINE.json` holds full original reports, including zero scored live fixtures in all four horizons. Availability/market/schedule inputs are inventoried, not presumed historically safe.

## Automated verification

- `python -m unittest discover -s fpl_fdr/tests -v`: 45 tests, 44 passed, 1 browser test explicitly skipped under the ordinary local command. This includes 13 new provenance/inventory tests.
- `python -m compileall -q fpl_fdr`: passed.
- `python -m pip check`: no broken requirements.
- Registry CLI and repository inventory CLI: passed, 18 sources / 110 inspected candidates / 25 duplicate payloads.
- New tests cover corruption, schema violations, duplicate identities, compressed duplicates, revision retention, idempotency, rejected permission/checksums, credential URLs, read-only SQLite, output overwrite prevention and canonical source identities. No network is used by the inventory CLI.
- Browser-enabled local test initially failed because the environment had no browser. Chrome was downloaded from Google's official host, but local execution is blocked by the environment's socket restrictions. No test or renderer was weakened to hide that failure. Existing GitHub PR CI runs the browser test on its normal Ubuntu/Python 3.11 runner.
- Non-publishing dry run initially reached asset generation and correctly rejected a missing approved template. The exact approved template was recovered from the verified production HTML and matched its configured SHA-256. Final rendering remains subject to the local browser restriction / real GitHub checks; no test outputs were published.

Local Python is 3.12; existing CI verifies Python 3.11. No dependencies or workflows were changed. Cursor Team Kit, Thermos, Agent Compatibility and Claude-BugHunter tools were not available; equivalent source/diff, compilation, dependency, regression and security-boundary checks were performed manually. No plugin execution is claimed.

## Scope and limitations

No new paid service, subscription, credential, provider quota call, production dataset expansion, private raw-data publication or source-repository write. Unknown licenses and historical availability remain explicit restrictions. Complete artifact metadata was queried across all pages; Telegram's advertised count differed from deduplicated page results during enumeration. This is recorded as an API pagination-consistency limitation, not a claim that inaccessible/expired artifact contents were inspected. Representative current Telegram output ZIP was checksum-verified and contained publishing state/rendered outputs rather than a reusable football warehouse.

The source inventory is a snapshot. Per-file last modification times absent from shallow history remain unproven/null. New historical labels and field-level as-of joins belong to subsequent stages. GitHub integration/run evidence is recorded in the pull request and final completion report.

## GitHub runner evidence

The existing FPL-FDR PR workflow [47448519504](https://github.com/mukundacity-glitch/FPL-VORTEX-YOUTUBE-POST/actions/runs/47448519504), implementation commit `39fb45f75c0bba47eb8d894abbb73d1075aab47a`, completed its `tests` job successfully, including Chromium installation, the browser-enabled unittest command and compileall. PR refresh/publishing was correctly skipped. This verifies image rendering on the normal Python 3.11 Ubuntu runner without publishing test outputs. Dependency/secret/configuration scans also passed; final-head checks and main production evidence are tracked in the PR.

Both non-publishing local pipeline runs reproduced the archived metrics exactly; the final attempt generated all 760 forecast rows and the Excel output before Chrome hit the environment socket restriction. No production rendering code was changed to accommodate the local environment.

## Fixed-input forecast comparison

Two real offline snapshot runs, using baseline `1b9b261` and candidate `4c9330e` with identical source snapshots/cutoffs, produced **all 760 forecast rows exactly equal after excluding only generated_at_utc**, the independent execution wall clock. No numerical tolerance or prediction field was excluded. The complete historical metric objects also matched exactly. See `evidence/FORECAST_COMPARISON.json` for the canonical row checksum. Both runs stopped at the local browser restriction; test publishing remained disabled. Final-code GitHub checks passed: [FDR 47448908306](https://github.com/mukundacity-glitch/FPL-VORTEX-YOUTUBE-POST/actions/runs/47448908306) and [CodeQL 47448902540](https://github.com/mukundacity-glitch/FPL-VORTEX-YOUTUBE-POST/actions/runs/47448902540), plus dependency/secret/configuration scans.

## Stage 2

See [STAGE_2_REPORT.md](STAGE_2_REPORT.md) for availability-time contracts, adversarial tests, immutable reference forecasts, fixed numerical tolerances, protected-file hashes and explicit historical-data limitations. Stage 1 evidence above remains unchanged as a record of its run.


## Stage 3

Stage 3 actual artifact metrics, live sample counts and original archive checks are recorded in STAGE_3_REPORT.md and evidence/STAGE_3_*.json. Local: 82 tests, 81 passed and one browser test skipped; compileall/pip check passed. Fixed-input 760 rows identical. Full local browser export blocked; real GitHub checks and production must be verified through the Stage 3 PR.
