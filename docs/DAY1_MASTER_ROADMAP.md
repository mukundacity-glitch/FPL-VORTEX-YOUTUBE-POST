# FPL VORTEX — Day 1 master roadmap

Exactly eight phases. An unchecked item is pending until verified and recorded in DAY1_PROGRESS.md. Phase 1 only is initially authorized.

## Phase 1 — ROOT CAUSE AND REGRESSION REPAIR

Engineering checklist verified with offline/CI evidence and merged in PR #138. Merged development branch deletion verified; the approved-media full live render remains unverified and is not implied by these tests. See DAY1_PROGRESS.md.

- [x] P1.01 Inspect the latest failed Day 1 GitHub Actions run.
- [x] P1.02 Review previous failed weekly production runs.
- [x] P1.03 Identify all unresolved recurring root causes.
- [x] P1.04 Fix outdated test_day1_asset_restore.py contracts.
- [x] P1.05 Fix the outdated hardcoded numbered asset checks.
- [x] P1.06 Replace brittle source-text assertions with functional asset-generation tests.
- [x] P1.07 Resolve outdated TEMPLATE_URLS assumptions.
- [x] P1.08 Validate the actual generated 1.png through 10.png assets, not merely their appearance in source code.
- [x] P1.09 Resolve presenter points reconciliation failures.
- [x] P1.10 Resolve review and preview gameweek mismatches.
- [x] P1.11 Resolve narration duration contract regressions.
- [x] P1.12 Resolve editorial validation regressions.
- [x] P1.13 Resolve applicable historical production errors that remain present in the current implementation.
- [x] P1.14 Preserve legitimate safety and quality checks.
- [x] P1.15 Add regression tests for every confirmed defect.
- [x] P1.16 Verify previously working Day 1 components.
- [x] P1.17 Remove superseded Day 1 bug-fix code where safe.

**Solution:** Correct actual underlying defects instead of disabling tests or applying temporary patches. Establish a verified baseline for subsequent phases. Do not redesign existing graphics or modify unrelated workflows.

## Phase 2 — INDEPENDENT ARCHITECTURE AND DATA FOUNDATION

Engineering foundation verified and merged in PR #139 (294 passing test executions, real official snapshot and approved-media runtime PASS). All 20 foundation checks verified, including P2.06 private historical archive access in trusted-main non-publishing run 47726772562 (job 146326762657). Merged development branch deletion verified; Phase 2 complete. Phase 4 handles full consumer integration and exact model/FDR parity. See DAY1_PROGRESS.md.

- [x] P2.01 Inventory all current Day 1 data dependencies.
- [x] P2.02 Inventory all current Day 1 mathematical models.
- [x] P2.03 Inspect both authoritative source repositories.
- [x] P2.04 Identify verified historical data sources.
- [x] P2.05 Create the independent centralized data engine.
- [x] P2.06 Establish the historical data foundation.
- [x] P2.07 Establish consistent player, team, fixture, season and gameweek identifiers.
- [x] P2.08 Establish versioned data contracts.
- [x] P2.09 Establish timestamped production snapshots.
- [x] P2.10 Establish consistent mathematical interfaces.
- [x] P2.11 Isolate Day 1 from unstable Day 2 and Day 3 dependencies.
- [x] P2.12 Establish versioned shared asset contracts.
- [x] P2.13 Secure approved graphics and media dependencies.
- [x] P2.14 Lock verified Python and Node.js dependencies.
- [x] P2.15 Lock compatible rendering dependencies.
- [x] P2.16 Pin external repository revisions where appropriate.
- [x] P2.17 Validate required graphics, audio and video assets.
- [x] P2.18 Remove obsolete dependencies where verified safe.
- [x] P2.19 Prepare future Day 2 and Day 3 compatibility.
- [x] P2.20 Do not migrate Day 2 or Day 3.

**Solution:** Create an independent, reusable foundation so changes to other workflows cannot unexpectedly break Day 1. Ensure all future workflows can consume the same data and calculation engine.

## Phase 3 — ADAPTIVE GAMEWEEK INTELLIGENCE

Owner authorized Phase 3. Adaptive engine PR #140 and active-season integration PR #141 merged; CI 47732048755 passed all five non-publishing jobs, 311 test executions (including repeats), real official entry observation and security. Checked items are implemented and tested to active-season contract scope, not a full 33-cell MP4 render. Season-boundary/entire blank preview, full five-scene/Ryan runtime and all-stage publishing validation remain outstanding; Phase 4 unauthorized.

- [x] P3.01 Remove mandatory completed-gameweek restrictions from provisional production modes.
- [x] P3.02 Implement automatic gameweek detection.
- [x] P3.03 Implement pre-match production mode.
- [x] P3.04 Implement partially completed gameweek mode.
- [x] P3.05 Implement live gameweek mode.
- [x] P3.06 Implement provisional review mode.
- [x] P3.07 Implement finalized review mode.
- [x] P3.08 Detect completed and remaining fixtures.
- [x] P3.09 Detect teams and players still to play.
- [x] P3.10 Track additional double-gameweek fixtures.
- [ ] P3.11 Support blank gameweeks.
- [x] P3.12 Support postponed and rescheduled matches.
- [ ] P3.13 Handle season opening and closing.
- [x] P3.14 Calculate available provisional points correctly.
- [x] P3.15 Handle pending bonus and substitution information.
- [ ] P3.16 Adapt all five scenes to available verified data.
- [x] P3.17 Generate dynamic contextual Ryan narration (real Ryan audio QA for live and blank review; run 47734519653).
- [x] P3.18 Display appropriate gameweek status.
- [ ] P3.19 Allow manual execution at any gameweek stage.
- [x] P3.20 Support separate provisional and finalized revisions.
- [x] P3.21 Prevent duplicate snapshot uploads.
- [ ] P3.22 Test all supported gameweek conditions.

**Solution:** An unfinished gameweek becomes a valid editorial mode. Day 1 must generate and privately upload an accurate video whenever manually triggered and sufficient verified information is available. The workflow must adapt to the owner's schedule.

## Phase 4 — DATA INTEGRITY AND EXACT FPL-FDR INTEGRATION

- [ ] P4.01 Integrate all Day 1 notebook cells with the independent centralized data engine.
- [ ] P4.02 Ensure all five scenes use one production snapshot.
- [ ] P4.03 Migrate verified original mathematical models.
- [ ] P4.04 Preserve verified formulas and coefficients.
- [ ] P4.05 Integrate applicable historical datasets.
- [ ] P4.06 Validate official FPL API responses.
- [ ] P4.07 Validate incoming data schemas.
- [ ] P4.08 Implement freshness and provenance checks.
- [ ] P4.09 Reconcile player points and team totals.
- [ ] P4.10 Reconcile captaincy and transfer deductions.
- [ ] P4.11 Handle provisional scoring correctly.
- [ ] P4.12 Validate xPTS.
- [ ] P4.13 Validate xMins.
- [ ] P4.14 Validate xG, xA and xGI.
- [ ] P4.15 Validate projected goals.
- [ ] P4.16 Validate clean-sheet probabilities.
- [ ] P4.17 Validate defensive contributions.
- [ ] P4.18 Validate all other existing VORTEX metrics.
- [ ] P4.19 Reuse the exact authoritative FPL-FDR code.
- [ ] P4.20 Match authoritative FPL-FDR numeric outputs.
- [ ] P4.21 Match authoritative FPL-FDR color scales.
- [ ] P4.22 Match FDR rounding and formatting.
- [ ] P4.23 Verify attacking and defensive FDR.
- [ ] P4.24 Verify home and away adjustments.
- [ ] P4.25 Verify all applicable teams and fixtures.
- [ ] P4.26 Perform historical mathematical backtesting.
- [ ] P4.27 Detect duplicated, corrupted or inconsistent data.
- [ ] P4.28 Remove conflicting legacy Day 1 calculations.
- [ ] P4.29 Remove obsolete Day 1 FDR paths.
- [ ] P4.30 Remove verified unnecessary duplicated datasets.
- [ ] P4.31 Document all authoritative calculation sources.

**Solution:** Create one consistent mathematical and data source throughout the complete Day 1 notebook. Every shared metric must use the same authoritative calculation and production snapshot. FDR must match the existing FPL-FDR implementation, not a newly invented alternative.

## Phase 5 — AUTOMATIC RECOVERY AND FAULT TOLERANCE

- [ ] P5.01 Implement bounded automatic retries.
- [ ] P5.02 Implement exponential backoff.
- [ ] P5.03 Respect valid API Retry-After instructions.
- [ ] P5.04 Handle HTTP 429 errors.
- [ ] P5.05 Handle temporary HTTP 5xx errors.
- [ ] P5.06 Handle network interruptions.
- [ ] P5.07 Handle temporary FPL API outages.
- [ ] P5.08 Validate recovered data before use.
- [ ] P5.09 Implement approved media recovery.
- [ ] P5.10 Recover missing or corrupted graphics.
- [ ] P5.11 Recover temporary Ryan narration failures.
- [ ] P5.12 Recover interrupted rendering.
- [ ] P5.13 Implement scene-level production checkpoints.
- [ ] P5.14 Verify checkpoints before resuming.
- [ ] P5.15 Recover temporary Google Drive failures.
- [ ] P5.16 Recover temporary YouTube service failures.
- [ ] P5.17 Automatically refresh supported credentials.
- [ ] P5.18 Implement safe resumable YouTube uploads.
- [ ] P5.19 Preserve upload receipts and deduplication.
- [ ] P5.20 Prevent duplicate uploads.
- [ ] P5.21 Prevent infinite retry loops.
- [ ] P5.22 Prevent unnecessary full-pipeline restarts.
- [ ] P5.23 Classify recoverable and unrecoverable failures.
- [ ] P5.24 Request manual intervention only when unavoidable.

**Solution:** Automatically recover from temporary failures while preserving correct data, approved graphics, narration quality and publication safety. Never substitute fabricated or misleading current data.

## Phase 6 — PREVENTIVE TESTING AND CI/CD PROTECTION

- [ ] P6.01 Establish mandatory Day 1 regression tests.
- [ ] P6.02 Establish integration tests.
- [ ] P6.03 Establish historical gameweek tests.
- [ ] P6.04 Test pre-match gameweek conditions.
- [ ] P6.05 Test partially completed gameweeks.
- [ ] P6.06 Test live gameweeks.
- [ ] P6.07 Test provisional and finalized gameweeks.
- [ ] P6.08 Test blank and double gameweeks.
- [ ] P6.09 Test postponed and rescheduled fixtures.
- [ ] P6.10 Test season transitions.
- [ ] P6.11 Test missing and invalid API responses.
- [ ] P6.12 Simulate API outages.
- [ ] P6.13 Simulate API rate limits.
- [ ] P6.14 Simulate network interruptions.
- [ ] P6.15 Simulate corrupted media.
- [ ] P6.16 Simulate narration failures.
- [ ] P6.17 Simulate expired credentials.
- [ ] P6.18 Simulate interrupted uploads.
- [ ] P6.19 Test all 33 notebook cells.
- [ ] P6.20 Test all five video scenes.
- [ ] P6.21 Verify centralized data consistency.
- [ ] P6.22 Verify mathematical output parity.
- [ ] P6.23 Verify exact FDR numerical parity.
- [ ] P6.24 Verify exact FDR color parity.
- [ ] P6.25 Verify graphics layout and text positioning.
- [ ] P6.26 Verify animation integrity.
- [ ] P6.27 Verify narration synchronization.
- [ ] P6.28 Test shared dependency compatibility.
- [ ] P6.29 Add appropriate required CI checks.
- [ ] P6.30 Prevent unverified changes from entering main.
- [ ] P6.31 Prevent unexpected dependency regressions.
- [ ] P6.32 Verify other workflows remain unaffected.

**Solution:** Detect foreseeable failures before they reach weekly production. Tests must validate actual functionality rather than brittle implementation assumptions. Do not disable legitimate tests to achieve a pass.

## Phase 7 — PRODUCTION MONITORING AND ROLLBACK

- [ ] P7.01 Implement automated production health checks.
- [ ] P7.02 Check official API availability.
- [ ] P7.03 Check required data availability.
- [ ] P7.04 Check data freshness.
- [ ] P7.05 Check mathematical model integrity.
- [ ] P7.06 Check required media assets.
- [ ] P7.07 Check authentication configuration.
- [ ] P7.08 Detect failures before expensive rendering.
- [ ] P7.09 Establish a last-known-good production baseline.
- [ ] P7.10 Record verified source and dependency revisions.
- [ ] P7.11 Implement safe regression rollback.
- [ ] P7.12 Preserve verified output artifacts.
- [ ] P7.13 Preserve upload receipts.
- [ ] P7.14 Implement detailed execution diagnostics.
- [ ] P7.15 Identify failed notebook cells and scenes.
- [ ] P7.16 Record exact failure causes.
- [ ] P7.17 Record automatic recovery attempts.
- [ ] P7.18 Classify error severity.
- [ ] P7.19 Maintain production outcome records.
- [ ] P7.20 Prevent rollback from using outdated gameweek data.
- [ ] P7.21 Preserve manual execution flexibility.

**Solution:** Detect production problems early, recover automatically where safe and restore verified code when a genuine software regression occurs. Rollback code, not current gameweek facts.

## Phase 8 — FINAL PRODUCTION VERIFICATION AND DEPLOYMENT

- [ ] P8.01 Run all relevant unit tests.
- [ ] P8.02 Run all integration tests.
- [ ] P8.03 Run all regression tests.
- [ ] P8.04 Run all failure-simulation tests.
- [ ] P8.05 Run historical completed-gameweek tests.
- [ ] P8.06 Run historical incomplete-gameweek tests.
- [ ] P8.07 Verify current official FPL data.
- [ ] P8.08 Verify historical data integrity.
- [ ] P8.09 Verify mathematical calculations.
- [ ] P8.10 Verify exact authoritative FDR parity.
- [ ] P8.11 Verify centralized data consistency.
- [ ] P8.12 Verify all 33 notebook cells.
- [ ] P8.13 Execute the complete production pipeline.
- [ ] P8.14 Verify all five scenes.
- [ ] P8.15 Verify original graphics.
- [ ] P8.16 Verify original animations.
- [ ] P8.17 Verify player cards and photos.
- [ ] P8.18 Verify text positioning.
- [ ] P8.19 Verify Ryan narration and pronunciation.
- [ ] P8.20 Verify narration synchronization.
- [ ] P8.21 Verify original background music.
- [ ] P8.22 Verify audio balance.
- [ ] P8.23 Verify final 4K video resolution.
- [ ] P8.24 Verify video integrity.
- [ ] P8.25 Verify Google Drive storage.
- [ ] P8.26 Verify private YouTube upload.
- [ ] P8.27 Verify upload receipts.
- [ ] P8.28 Verify duplicate prevention.
- [ ] P8.29 Verify provisional-to-final update support.
- [ ] P8.30 Verify Day 2 and Day 3 remain unchanged.
- [ ] P8.31 Verify other workflows remain unaffected.
- [ ] P8.32 Safely remove remaining obsolete Day 1 code.
- [ ] P8.33 Safely remove unnecessary duplicate data.
- [ ] P8.34 Clean completed temporary branches.
- [ ] P8.35 Push all verified changes.
- [ ] P8.36 Complete and merge required pull requests.
- [ ] P8.37 Verify the final main branch.
- [ ] P8.38 Update permanent project documentation.
- [ ] P8.39 Record the final production baseline.
- [ ] P8.40 Confirm completion of all eight phases with evidence.

**Solution:** Approve the project only after successful end-to-end production verification. Passing individual unit tests alone is insufficient.
