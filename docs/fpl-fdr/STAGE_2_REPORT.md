# Stage 2 — leakage prevention and incumbent reproducibility

Baseline: `cdb1c8d25bc4b4689893c9bc9c61a7a1941008f7` (Stage 1 merge, PR #130).
Scope: FPL-FDR only. Software implemented; original historical availability remains an explicit evidence limitation. No new model, tuning or predictive-superiority claim.

## Input contract

`fpl_fdr/feature_timing.json` registers fields and historical policies. `temporal.select_features` enforces its whitelist; `asof_rows` enforces `available_at_utc <= forecast cutoff`. Every timestamp must be timezone-aware. If source time is known, `source_as_of_utc <= fetched_at_utc <= available_at_utc`; unknown provider time stays null. A match date is not substituted for an availability timestamp. xP/ep_this cannot be selected as forecast features.

`training_rows` and `safe_match_frame` select the latest actually available version when timestamped records are supplied. Mixed/malformed metadata fails closed. Untagged legacy records remain explicitly uncertified reconstructed diagnostics. Source CSV `source_timestamp` (often the collection time) is not relabelled as an original historical availability date.

`membership_at` selects bitemporal player-team intervals at the requested information time. Corrections supersede old open-ended intervals; overlapping/invalid memberships fail. No present-day membership fallback exists.

## Historical replay isolation

`source.replay` now passes no real player identity, team, injury, price, minutes, news or role fields into historical rebuild. The pinned incumbent needs a status column to construct empty injury/suspension frames; a neutral exclusion marker supplies that schema without asserting historical fitness. All actual player fields are excluded.

Each fold rebuilds in a new empty temporary input directory, preventing live or cached team_context_raw.csv/team_news_overrides.csv from affecting past deadlines. The raw-data callback is restored even if rebuilding fails. Existing config's three-hour completion buffer is applied to incumbent history as well as the challenger; not-yet-complete fixtures have scores, stats and in-progress state redacted. This changes no golden reference predictions.

Strict replay is opt-in through `replay(..., strict=True, observed_inputs=Snapshots(...))`. It requires original bootstrap/fixture observations at the cutoff and timestamped match records. Missing historical evidence raises an error; current schedule revisions are never passed off as original schedules. The default existing historical report remains honestly labelled reconstructed, with `historical_timing.certified=false`.

## Permanent observed revisions

`Client.feed` retains source/fetch/availability metadata and SHA-256 references. Existing as_of_utc TTL behavior is preserved. Fresh payloads are observed at successful retrieval. Stale fallback retains the original times, never a refreshed clock. Old caches with no availability evidence are first observed now; they are not backdated to their old retrieval dates.

`Snapshots` writes immutable content-addressed payloads and observation receipts beneath the existing feed cache. The mutable latest view is updated only after the observation is preserved. Older fixture revisions, including changed kickoffs/gameweeks, remain accessible through `Snapshots.latest(name, cutoff)`. The prior cache version is observed before a new fetch so a migrated old version cannot supersede a newer one. Corrupted receipts/blobs block reuse.

Verified Core collection receipts gain observed completion timestamps and are retained separately in the existing cache. They document when the collection was verified, not when old xG was first published. Live forecast evidence includes these receipts and all feed observation times/checksums. Availability is checked against the actual recorded prediction time. Existing source-vintage as_of_utc stays unchanged; machine-readable forecasts add prediction_as_of_utc to remove ambiguity. Existing paired archive format/folders, identities and model fingerprints are preserved; no old forecast is deleted or relabelled.

The new cache observation history is included automatically in the existing Actions cache path. Full current bootstrap/fixtures and receipt metadata continue inside the existing permanent forecast-evidence archive. Broader backup/restore is Stage 3; new cache observation history is not claimed as a separate durable backup.

## Immutable incumbent reference

`fpl_fdr/tests/fixtures/incumbent_reference.json` contains 130 real reconstructed incumbent forecasts (13 gameweeks, 520 goal/CS values), the pinned model SHA and checksums of all input snapshot files. It contains expected outputs/identity metadata, not a new raw training warehouse. Original upstream rights remain recorded in DATA_LICENSES.md.

The reference was generated before editing the replay adapter. `reproducibility.freeze` refuses to overwrite an existing reference. `verify` checks all snapshot hashes, executes the actual checksum-pinned incumbent from those inputs, and compares identities, cutoffs and every prediction. Fixed tolerances are `abs=1e-12, rel=1e-12`; they are not learned or loosened after failure. A change beyond these tolerances blocks acceptance. This small tolerance accommodates floating-point evaluation differences; the observed clean-local-workspace difference is exactly zero.

```sh
python -m fpl_fdr.reproducibility verify \
  --snapshot /path/to/original-fixed-snapshot \
  --reference fpl_fdr/tests/fixtures/incumbent_reference.json \
  --cache /tmp/separate-clean-replay \
  --output /tmp/incumbent-verification.json
```

No source input/reference is overwritten. Two clean-module/cache runs reproduced all 520 values exactly; evidence is in STAGE_2_REFERENCE_A.json and STAGE_2_REFERENCE_B.json. A final run after the completion-time guard is separately recorded. Expected fixture count, identities, source hashes and schema are checked, not just aggregate metrics.

## Validation and unchanged behavior

- 67 local tests: 66 passed; the existing browser test is skipped locally unless explicitly enabled. No failures in the ordinary suite.
- Compilation and dependency checks pass. GitHub's unchanged CI runs the actual browser-enabled suite on Python 3.11; local Python is 3.12.
- 22 new adversarial tests cover late revisions, source/event-time confusion, equal-cutoff access, naive/missing/reversed timestamps, forbidden features, unregistered fields, membership corrections, missing historical observations, future/in-progress results, poisoned override files, restoration on error, stale cache migration, corruption and reference tampering/coverage changes.
- Real saved-snapshot and live non-publishing pipeline runs reached Excel/HTML/image generation. Local Chrome hits the same environment socket restriction as Stage 1; this is a limitation, not a successful full local export. Test outputs are not published. GitHub tests and the post-merge production run are authoritative for exports/delivery.
- The fixed-snapshot full pipeline preserves all 760 forecast rows exactly after excluding only generated_at_utc. Incumbent, challenger and rendering math are not retuned. Historical coverage stays 510 matches / 130 scored fixtures / 260 team observations.
- Renderer, CSS, JS, layout, fonts, logos, dimensions, Excel/Drive delivery, config, probability mathematics, availability coefficients, forward-promotion thresholds and every workflow remain byte-identical to the Stage 1 baseline. STAGE_2_PROTECTED_FILES.json records the hashes. The strength change is an availability filter, not a coefficient change.
- Cursor Team Kit/Thermos/Agent Compatibility/Claude-BugHunter are not available. Manual diff/security-boundary review, actual regression tests, compilation, dependency checks and real GitHub checks substitute; no unavailable plugin execution is claimed.

## Remaining evidence limitations

Original historical xG revision times, injury availability histories, season-long player memberships and old schedule revisions cannot be reconstructed from today's files. Stage 2 does not certify them. Strict mode rejects their use as certified features when evidence is missing; legacy backtests stay clearly marked reconstructed. New observed snapshots accumulate genuine evidence going forward. No missing historical forecasts or availability timestamps were invented. Statistical model promotion still requires the existing live paired gate.

No other repository was modified. No extra raw dataset, paid service, secret, publishing workflow or production schedule was introduced. The GitHub connector permits commits/PRs/merges but still exposes no branch-deletion operation; the browser is signed out. Merged-branch cleanup remains an access limitation, not grounds to change repository-wide settings or pause Stage 2 implementation. Stage 3 is not automatically started.

## GitHub integration evidence

[PR #131](https://github.com/mukundacity-glitch/FPL-VORTEX-YOUTUBE-POST/pull/131) is the authoritative completion record for required final-head checks, merge commit, production workflow/artifact, Drive delivery verification and branch cleanup. The same PR records any remaining historical-data limitations. No additional manual production dispatch is required.
