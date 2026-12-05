# FPL-FDR source inventory — Stage 1

Baseline: `1b9b261d82fb012dfb4296efb0381f1eb66e3e88`. Date: 2026-12-04.

## Permanent source registry

`fpl_fdr/data_sources.json` documents 18 source families, including all 13 existing production input families: bootstrap/news, fixtures, player summaries, pinned incumbent, Core Git listing and CSV archive, ESPN red cards, optional markets, optional supplemental schedules, artwork, badges, Drive template and prior forecast state. Five research/documentation sources remain inactive. Every consumer and refresh policy is recorded. All new provider ingestion is disabled until permission evidence and explicit row schemas are supplied; the existing production collectors are unchanged.

`evidence/PRODUCTION_INPUTS.json` contains 102 actual dry-run input receipts, including 53 Core CSV files verified against their existing SHA-256 receipts and 49 official cached responses. The GitHub artifact separately establishes baseline evidence. Provenance connects rows to input files; this does not prove historical field-level availability (Stage 2).

## Account discovery

Authenticated repository search (all nine visible repositories) identified these seven relevant source repositories in addition to the target. Math-Concepts-Made-Easy was excluded as unrelated. Source checkouts/selected authenticated exports were read-only.

| Repository | Exact source commit | Candidate files inspected |
|---|---|---|
| mukundacity-glitch/FPL-SHORTS-1 | `000bf5810e179c8aa075ffae4a644bd4b208f7cc` | 9 |
| mukundacity-glitch/FPL-VORTEX-AGENT | `80e92e3e49ab8d459f25a61cf33e410a1e4745a9` | 19 |
| mukundacity-glitch/MY-FPL-DATA | `3f05e6c5ba82d83b423609b6a039b75c79816723` | 7 |
| mukundacity-glitch/Telegram-Bot | `369ff9e54f16a0ce71a0a80af1c6b28dcfca1ac1` | 51 |
| mukundacity-glitch/Vortex-Injury-Price-Discord | `78092ec27986c1e1b9d5aee61f99087d3000b691` | 0 |
| mukundacity-glitch/Vortexnews-bot-Xpost | `8a24038f55c67d02acc66f9417cb1b3739457dc6` | 24 |
| mukundacity-glitch/fpl-site | `e48e2c85476a0dd84486beb0869f388b3cd18a97` | 0 |

`evidence/REPOSITORY_INVENTORY.json` lists all 110 inspected candidate files with exact path, immutable URL, SHA-256, schemas, counts, coverage fields, duplicate status, point-in-time status, quality, permission restriction and approved reference destination. Editorial queues/outbox posts, dependency locks and synthetic tests are excluded explicitly. Shallow checkout timestamps establish a repository snapshot, not every file’s actual last-modification date; unproven timestamps remain null. No private raw payload, squad or credentials is committed to this public repository.

## Reuse decisions and exact references

| Source path | Decision / destination |
|---|---|
| FPL-VORTEX-AGENT `models/day3_fixture_forecast.py` at `31e088378736a0f622eb51e7da6b3e2ab18ba55b` | Preserve `fpl_fdr/config.json` URL + SHA `570481e1ec07d5c7c346b905fd58dac9d8f634db319c4bd000ef8a1fded11eef`; do not vendor another copy. |
| FPL-SHORTS-1 `tiktok/day1_video3/sources/owned_archive.json.gz` and `technical_archive.json.gz` | Immutable metadata references in REPOSITORY_INVENTORY; current-season official outcomes and detailed player match data; upstream rights unresolved. |
| MY-FPL-DATA `independent_data/archive/latest.json.gz`, `status.json`, `game_state.csv` | Verified compressed SHA matches upstream status `5b45599bbae65d7c9db5891d0244183595712f673b044555a84b5866af418cfe`; reference only. |
| MY-FPL-DATA `data/seed/manifest.json`, `fixtures_raw.json`, `player_gameweek_forecast.json`, `team_fdr.json` | Model and data schemas inventoried; forecast-package assertions are not independent pre-deadline validation. Preserve research-only flags. |
| Telegram-Bot `.fpl-reports/data/fpl_match_history.json`; Vortexnews-bot-Xpost `data/fpl_match_history.json` | Inspect schemas/hashes; news-derived histories are not a verified injury/lineup point-in-time warehouse. |
| Existing Core source receipts at baseline and current dry run | `evidence/PRODUCTION_INPUTS.json`; preserve original provider attribution, commit and hashes. |

No raw third-party data was added to production. Existing dependencies remain in place. 25 duplicate payloads were detected among the 110 inspected files; hashes/uncompressed hashes determine exact duplicates, not similar filenames. Canonical mapping metadata (20 teams, 677 players, 380 fixtures) is in `evidence/CANONICAL_IDENTITIES.json`.

## Capability and missing-field matrix

| Requested data | Available evidence | Remaining limitation |
|---|---|---|
| PL results, team xG/xGA, red cards | Core two-season input receipts; official results reconciliation | Event revisions and historical availability not established by row dates. |
| Championship / promoted clubs | Other sources may expose cohorts; football-data.org free coverage lists Championship | No verified multi-season Championship training dataset imported. |
| Player history, goals, assists, minutes, saves, DC, BPS | Owned snapshots: bootstrap, live GW data and technical player batches through GW13 | Active-season observations; not a complete multi-season warehouse or pre-deadline feature set. |
| xMins/xStarts/xPTS and strength models | AGENT model; MY-FPL-DATA seed forecasts and manifest; other repo model receipts | Existing research outputs do not prove calibration or superiority; scope is FDR only. |
| Injuries, availability, transfers | Current official statuses and news histories | No verified complete historical recovery/lineup/substitution availability-time archive. |
| Bookmaker probabilities | Existing odds integration | Latest production artifact has 0 market fixtures, key unavailable; historical free snapshots not available. |
| Clean sheets and team scoring | Baseline/challenger forecast artifact | Player exposure and FPL-point validation pending later stages. |
| All competitions | Optional schedule hook; football-data.org free competition list | No configured supplemental feed; cups/Europa/Conference coverage not assumed. |
| Pre-deadline forecasts / backtests | 250 paired new forecasts in baseline run; 130 replayed fixtures | Zero scored paired-live fixtures; no missing live forecasts reconstructed. |

## Historical coverage and quality

Production history remains 510 matches: 380 prior-season and 130 current-season fixtures, with zero missing team xG in the baseline report. Backtest remains 130 fixtures / 260 team observations / GW1–13. The dry run reproduced all baseline and challenger metric values exactly. No new historical seasons were ingested in Stage 1; historical label expansion is Stage 3.

Data-quality checks include file corruption, compressed-payload hashes, row schemas, primary keys, probabilities, negative values, timezone-aware observations, credential-free registry URLs, stable identity mapping and duplicate detection. CSV fields remain strings unless an explicit typed ingestion contract is supplied. A schema inventory does not validate football truth or infer rights. Unknown licenses, missing availability timestamps and missing fields are limitations, never filled with invented values.

## Canonical keys

Team/player UIDs use stable FPL `code`, while season-local IDs remain explicit mapping columns. Fixture UID is `fpl:PL:{season}:{fixture_id}`; postponements keep identity. Cross-provider mappings require reviewed entries; names are never fuzzy-joined. Player team/position mappings are observations at a snapshot. `valid_from`/`valid_to` remain null until evidenced, preventing a current squad from being treated as season-long membership.

## Repeating the inventory and incremental ingestion

```sh
python -m fpl_fdr.data_manifest --output /tmp/fdr-source-audit.json
python -m fpl_fdr.inventory --checkouts /path/to/read-only-checkouts --output /tmp/fdr-repository-inventory.json
python -m unittest discover -s fpl_fdr/tests -v
```

Selected authenticated exports may carry `.provenance.json` with repository, immutable commit and snapshot timestamp. Inventory exports schema metadata only. For a separately permitted local row file, a registered source needs `usage.ingest_allowed=true`, permission evidence and an explicit `schema.required` contract before:

```sh
python -m fpl_fdr.data_manifest --registry /path/to/approved-registry.json --input /path/to/rows.json --source approved_source --sha256 EXPECTED_64_HEX --observed-at TIME_WITH_ZONE --store /path/to/append-only-store --output /tmp/receipt.json
```

Blobs are content-addressed; SQLite receipts are append-only through this API. Re-reading identical bytes/observation is idempotent; changed bytes or new observation times create new evidence. Existing blob corruption blocks acceptance. No retention/deletion or production hook is introduced. These commands cannot publish, select models or spend an API quota.

## Stage 2 observation timestamps

The existing sources and source rights are unchanged. Feed observations now preserve source/fetch/availability time and payload/receipt hashes; source time is null when unknown. Fixture revisions are append-only in the existing cache. Existing live forecast-evidence archives carry the new receipts. Legacy historical files are not retroactively stamped as pre-deadline-safe. See STAGE_2_REPORT.md and `fpl_fdr/feature_timing.json`.


## Stage 3

Stage 3 reuses the seven-repository inventory and existing production snapshots. Nine exact original Drive paths, provider receipts and hashes are in evidence/STAGE_3_ARCHIVES.json. Destinations are cache-only evidence-archive/ and history/history.sqlite3. No additional upstream collection or raw public dataset import was enabled.
