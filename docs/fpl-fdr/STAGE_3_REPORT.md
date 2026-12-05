# Stage 3 — Historical database and permanent forward validation

Status: **IMPLEMENTED — AWAITING LIVE EVIDENCE** for the evidence/recovery software; **PARTIAL** for the whole stage because additional historical imports remain blocked by unresolved upstream permissions. No predictive superiority is claimed.

Baseline: main `7cdad0aebc7532c0f7dc7fdfc8f49399486da39a` (Stage 2, PR #131). Stage 3 branch: `fpl-fdr/stage-3-history`. The Stage 3 PR is authoritative for checks, merge SHA, branch cleanup and subsequent production results.

## Implemented

- Append-first SQLite history in `.fdr-cache/history/history.sqlite3`. Original snapshot payloads and provider receipts remain immutable; content hashes deduplicate match labels while retaining their source observations and revisions. Transactions prevent partial run ingestion. Database schema version and integrity are checked.
- Paginated read-only discovery of existing `FORECAST-EVIDENCE/{season}` files. Missing local snapshots are restored from Drive, MD5/SHA-256 verified and retained under their original filenames. No original Drive file is updated or removed by recovery. The derived database can be rebuilt from the original snapshots and receipt sidecars.
- Only original server-persisted, unmodified, pre-deadline snapshots provide live-scoring evidence. Pairs must agree with the original embedded fixture/deadline/team identities, model fingerprint and calculated horizon. Unverified state indexes are preserved but cannot supply promotion evidence.
- Checks for finite/coherent probabilities, required prediction fields, valid final scores, duplicate fixture/horizon observations and changed fixture identities. `forward_validation.json` now discloses counts and fixture-level unscored reasons; original promotion thresholds and forecast fingerprint remain unchanged.
- Every new permanent run snapshot also retains the historical backtest predictions and report. This makes future metric reproduction independent of the 30-day Actions artifact expiry. Existing older snapshots are not rewritten to add missing fields.
- `history_report.json` and `historical_validation.json` provide machine-readable integrity/coverage and independently recalculated metrics. Existing output filenames, graphics and delivery paths remain unchanged.

## Actual evidence

All nine Drive originals were downloaded through the authenticated connector and independently checked. [Archive inventory](evidence/STAGE_3_ARCHIVES.json) records exact original names, provider IDs/timestamps, hashes and cache destinations. There are 2,250 original paired observations, 90 latest eligible fixture/horizon entries, and 1,440 observations beyond the supported 56-day horizon retained as diagnostics. Current entries: 10 at 0–2d, 0 at 2–7d, 50 at 7–28d and 30 at 28–56d. The missing weekly bin is a real timing limitation, not filled retrospectively.

All four horizons currently have **zero completed scored live fixtures**. Future outcomes and sufficient distinct gameweeks remain necessary. Earlier claims that no permanent forward archive exists are obsolete; claims of proven forward superiority remain unsupported. See [actual forward report](evidence/STAGE_3_FORWARD.json).

[Artifact 15903163846](https://github.com/mukundacity-glitch/FPL-VORTEX-YOUTUBE-POST/actions/runs/47454736677) was checked against GitHub's ZIP SHA-256 `28db7ab64fc1c20186f445392c70c16ffe1b4fb0c2d2b8084ed6c0cad1f612c1`. All incumbent and calibrated challenger metrics reproduced **exactly** from its stored predictions: 130 fixtures, 260 observations, 13 gameweeks. See [metric evidence](evidence/STAGE_3_METRICS.json).

| Metric | Incumbent | Calibrated challenger |
|---|---:|---:|
| Goals MAE | 0.9262050973 | 0.9353766425 |
| Goals RMSE | 1.1605379702 | 1.1678077751 |
| CS Brier | 0.1949800535 | 0.1957090916 |
| CS log loss | 0.5779802016 | 0.5788188983 |
| Expected league points rank correlation | 0.3331057096 | 0.2863933592 |

Stage 3 adds no model coefficients or predictive mathematics. The incumbent remains selected and the challenger remains unpromoted. Fixed-input Stage 2 versus Stage 3 forecasts have **760 exactly identical rows**, excluding generation time. See [comparison](evidence/STAGE_3_FORECAST_COMPARISON.json).

## Historical coverage and licensing

Before and after: **510 match outcomes**, comprising 380 in 2025/26 and 130 in 2026/27, from August 15, 2025 through December 3, 2026. Permanent retention/indexing expanded; historical season coverage did not. No new raw source data was committed or publicly redistributed. Original runtime input retention does not grant additional upstream rights.

The Stage 1 read-only inventory of all seven accessible FPL-related repositories was reused: FPL-VORTEX-AGENT, FPL-SHORTS-1, MY-FPL-DATA, Telegram-Bot, Vortex-Injury-Price-Discord, Vortexnews-bot-Xpost and fpl-site. Exact paths, source commits, licence restrictions, schemas and duplicate identities remain in [the inventory](evidence/REPOSITORY_INVENTORY.json). No source repository was changed. The incumbent dependency remains pinned to its existing immutable commit and checksum. No permissible, verified additional complete historical season or player-label import has been established; registry ingestion permissions remain denied. FPL-derived labels are not converted into historical features, and xP/ep_this are not imported.

## Verification and boundaries

Local tests cover idempotency, deduplication, out-of-order recovery, loss of the derived database, missing cache recovery, corrupted archives/receipts/databases, transactional failure, future labels, all four horizon boundaries, invalid probabilities, final-score checks, duplicates and paginated Drive reads. Compilation and dependency checks are required before commit. Actual GitHub checks must pass before merge.

The local non-publishing pipeline reproduced all 760 rows and generated Excel/HTML, but this environment cannot launch the browser renderer. Full image export must be verified by actual GitHub CI and production; it is not claimed as locally passed. No dry-run output was published.

All 17 protected model/rendering/workflow files were compared byte-for-byte to the baseline; [hash evidence](evidence/STAGE_3_PROTECTED_FILES.json). Drive read/recovery methods were added, while the existing upload/publish implementation, folders and filenames were preserved. Cursor review plugins were unavailable; direct source, security, regression and scope review was performed instead.

Remaining: upstream rights for expanded history, genuine future live outcomes, sufficient weekly/near-deadline samples and gameweeks, eventual independent statistical validation. Stage 4 is not started automatically.
