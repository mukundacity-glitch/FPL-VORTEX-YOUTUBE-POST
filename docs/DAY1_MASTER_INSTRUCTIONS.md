# FPL VORTEX — DAY 1 PRODUCTION RELIABILITY UPGRADE

Owner instructions, 2026-12-06. Repository-formatted transcription of the master instructions; the complete eight-phase checklist is embedded below and separately tracked in DAY1_MASTER_ROADMAP.md.

PRIMARY WORKFLOW TO UPDATE — DAY 1 ONLY:
- Actions: https://github.com/mukundacity-glitch/FPL-VORTEX-YOUTUBE-POST/actions
- Day 1: https://github.com/mukundacity-glitch/FPL-VORTEX-YOUTUBE-POST/actions/workflows/day-1.yml
- Primary repository: https://github.com/mukundacity-glitch/FPL-VORTEX-YOUTUBE-POST
- Authoritative FDR workflow: https://github.com/mukundacity-glitch/FPL-VORTEX-YOUTUBE-POST/actions/workflows/fpl-fdr.yml
- Authoritative FDR source: https://github.com/mukundacity-glitch/FPL-VORTEX-YOUTUBE-POST/tree/main/fpl_fdr
- Authoritative mathematical models and data: https://github.com/mukundacity-glitch/FPL-VORTEX-YOUTUBE-POST and https://github.com/mukundacity-glitch/MY-FPL-DATA

## 1 — Primary mission and scope
Upgrade the existing Day 1 workflow into a production-quality, reliable, maintainable and automated video production system. Exclusively implement Day 1 changes. Do not modify, redesign or migrate Day 2, Day 3, WC-FH, FPL-FDR, other publishing workflows or other repositories. Read-only inspection and authorized code reuse from the listed source repositories are permitted. Create an independent centralized FPL data and calculation engine for Day 1 that can eventually serve Day 2 and Day 3. Those integrations are separate future projects; do not implement them now. Eliminate recurring architectural problems, prevent foreseeable failures, recover automatically from temporary errors and maintain consistent FPL data throughout production, not merely fix the latest error.

## 2 — Permanent project memory
Save the complete master prompt and roadmap and maintain docs/DAY1_MASTER_INSTRUCTIONS.md, docs/DAY1_MASTER_ROADMAP.md, docs/DAY1_PROGRESS.md, docs/DAY1_DATA_CONTRACT.md, docs/DAY1_PRODUCTION_BASELINE.md. Permanently record all eight phases and individual checklist items, completed and pending tasks, root causes, technical decisions, data sources, mathematical source references, FDR source revisions, test results, commits, PRs, merge confirmations, production verification evidence, remaining blockers and rollback references. Read these documents before each run. In new conversations retrieve them from GitHub rather than asking the owner to paste the prompt again.

## 3 — Phase execution protocol
There are exactly eight phases. When the owner says RUN PHASE X execute only that phase.
1. Read permanent roadmap and instructions.
2. Inspect latest main.
3. Review previously completed phases.
4. Inspect current implementation.
5. Identify root causes and dependencies.
6. Create dedicated development branch.
7. Complete one checklist item at a time.
8. Test each completed item.
9. Fix failures within authorized scope.
10. Verify compatibility with previous phases.
11. Complete entire authorized phase.
12. Commit and push verified changes.
13. Create and verify a PR.
14. Merge after required checks pass.
15. Verify merged main.
16. Update permanent progress records.
17. Delete completed temporary branches.
18. Clean unnecessary development artifacts.
19. Report actual completion evidence.
20. Stop and request authorization for next phase.
Do not automatically begin another phase or unnecessarily repeat completed work. Do not leave completed work unmerged, open or in draft. Document genuine blockers and preserve verified progress. Never claim completion without evidence.

## 4 — Centralized independent FPL data engine
Use actual existing data and mathematics from both authoritative repositories. Inspect both thoroughly for formulas, advanced algorithms, historical/current-season datasets, statistical models, calculation functions, coefficients, weights, thresholds, official API integrations, configuration and dependencies. Determine authority per metric; identify conflicting formulas' source, version, consumers and meaning; document selection and reason. Never arbitrarily choose or invent formulas; preserve all verified original mathematics.

Include all applicable existing data and metrics: official FPL player/team data; historical player/team statistics and fixture results; current-season statistics; current/upcoming gameweek; completed/remaining fixtures and live results; player/team points; captaincy/vice-captain; transfer deductions; prices, ownership, transfer statistics; FDR, attacking FDR, defensive FDR; xPTS, xMins, xG, xA, xGI; projected goals, clean-sheet probabilities, defensive contributions, bonus points; player/team form, availability, injuries, suspensions, value metrics; existing advanced VORTEX calculations and all other Day 1 statistics. Do not omit applicable existing metrics.

Create independent historical foundation with verified datasets and provenance. Avoid unnecessary duplicated storage; remove obsolete active paths only after verifying replacements. Support automatic official FPL refresh, validated history, consistent player/team/fixture identifiers, season/gameweek awareness, timestamped immutable production snapshots, freshness checks, API schema validation, model versioning, source provenance, efficient storage, future-season compatibility and documented reusable interfaces.

ALL 33 Day 1 notebook cells and five scenes must consume one validated production snapshot. All graphics, tables, narration, player cards and recommendations must share metrics; no independent conflicting formulas for identical metrics. Correct genuine mathematical defects only when demonstrated, tested and documented.

Future architecture: official FPL API + historical data + original VORTEX mathematics + authoritative FPL-FDR → independent central engine → Day 1 NOW, Day 2 and Day 3 FUTURE. When migrated later identical metrics must be identical for same snapshot and model version; different editorial objectives may produce different recommendations, not different underlying statistics.

## 5 — Exact authoritative FPL-FDR integration
Inspect the listed FDR workflow and source, mathematics, input datasets and generated outputs. Reuse the exact authoritative implementation; copy required code and dependencies if direct reuse impractical; prefer single authority. Preserve exactly formulas, coefficients, weights, home/away adjustments, attacking/defensive difficulty, team strength, fixture difficulty, normalization, thresholds, precision, rounding, fixture ordering, gameweek mapping, labels, color scales, background fills, font colors and formatting. No approximate/simplified models or substitute official difficulty values. Every Day 1 FDR value must match authority with identical inputs, source revision and snapshot.
Verify all applicable teams and fixtures, home/away, attacking/defensive FDR, blank/double gameweeks, rescheduling, numeric and rounded display values and colors. Remove obsolete Day 1 FDR paths after replacements verified. Do not modify FDR workflow or Day 2/3. Build reusable interface for future Day 2/3, document source revision and establish controlled, tested synchronization.

## 6 — Flexible gameweek production
Support manual execution whenever owner's schedule allows. An incomplete gameweek must never be failure merely because fixtures remain. Support before first fixture, after Saturday/Sunday, before remaining Monday matches, live matches, partially complete, fully complete but provisional, officially finalized, postponed, rescheduled, blank and double gameweeks, season opening and closing.

Automatically identify current review/upcoming preview GW, completed/live/remaining matches, remaining kickoffs, teams/players still to play, players who have played or have extra fixtures, captaincy status, current/provisional team points, available rank, pending bonus/substitutions and remaining opportunities. Adapt all five scenes, graphics, narration and recommendations to verified available data. Ryan must dynamically explain the situation, e.g. "Gameweek XX is still in progress. XX fixtures have finished, with XX matches remaining. Our current score stands at XX provisional points. Player XX and Player XX still have fixtures to play. Our final points and overall rank may change." Use verified data, never hardcode example names or numbers. No mandatory official score lock for clearly labeled provisional reviews; do not present provisional points, ranks, live results or predictions as final. Omit or mark unavailable unreliable statistics. Allow valid provisional generation and private YouTube upload and later finalized update for same GW; distinguish revisions, prevent duplicate uploads of same snapshot/render revision.

## 7 — Complete eight-phase development roadmap
# FPL VORTEX — Day 1 master roadmap

Exactly eight phases. An unchecked item is pending until verified and recorded in DAY1_PROGRESS.md. Phase 1 only is initially authorized.

## Phase 1 — ROOT CAUSE AND REGRESSION REPAIR

- [ ] P1.01 Inspect the latest failed Day 1 GitHub Actions run.
- [ ] P1.02 Review previous failed weekly production runs.
- [ ] P1.03 Identify all unresolved recurring root causes.
- [ ] P1.04 Fix outdated test_day1_asset_restore.py contracts.
- [ ] P1.05 Fix the outdated hardcoded numbered asset checks.
- [ ] P1.06 Replace brittle source-text assertions with functional asset-generation tests.
- [ ] P1.07 Resolve outdated TEMPLATE_URLS assumptions.
- [ ] P1.08 Validate the actual generated 1.png through 10.png assets, not merely their appearance in source code.
- [ ] P1.09 Resolve presenter points reconciliation failures.
- [ ] P1.10 Resolve review and preview gameweek mismatches.
- [ ] P1.11 Resolve narration duration contract regressions.
- [ ] P1.12 Resolve editorial validation regressions.
- [ ] P1.13 Resolve applicable historical production errors that remain present in the current implementation.
- [ ] P1.14 Preserve legitimate safety and quality checks.
- [ ] P1.15 Add regression tests for every confirmed defect.
- [ ] P1.16 Verify previously working Day 1 components.
- [ ] P1.17 Remove superseded Day 1 bug-fix code where safe.

**Solution:** Correct actual underlying defects instead of disabling tests or applying temporary patches. Establish a verified baseline for subsequent phases. Do not redesign existing graphics or modify unrelated workflows.

## Phase 2 — INDEPENDENT ARCHITECTURE AND DATA FOUNDATION

- [ ] P2.01 Inventory all current Day 1 data dependencies.
- [ ] P2.02 Inventory all current Day 1 mathematical models.
- [ ] P2.03 Inspect both authoritative source repositories.
- [ ] P2.04 Identify verified historical data sources.
- [ ] P2.05 Create the independent centralized data engine.
- [ ] P2.06 Establish the historical data foundation.
- [ ] P2.07 Establish consistent player, team, fixture, season and gameweek identifiers.
- [ ] P2.08 Establish versioned data contracts.
- [ ] P2.09 Establish timestamped production snapshots.
- [ ] P2.10 Establish consistent mathematical interfaces.
- [ ] P2.11 Isolate Day 1 from unstable Day 2 and Day 3 dependencies.
- [ ] P2.12 Establish versioned shared asset contracts.
- [ ] P2.13 Secure approved graphics and media dependencies.
- [ ] P2.14 Lock verified Python and Node.js dependencies.
- [ ] P2.15 Lock compatible rendering dependencies.
- [ ] P2.16 Pin external repository revisions where appropriate.
- [ ] P2.17 Validate required graphics, audio and video assets.
- [ ] P2.18 Remove obsolete dependencies where verified safe.
- [ ] P2.19 Prepare future Day 2 and Day 3 compatibility.
- [ ] P2.20 Do not migrate Day 2 or Day 3.

**Solution:** Create an independent, reusable foundation so changes to other workflows cannot unexpectedly break Day 1. Ensure all future workflows can consume the same data and calculation engine.

## Phase 3 — ADAPTIVE GAMEWEEK INTELLIGENCE

- [ ] P3.01 Remove mandatory completed-gameweek restrictions from provisional production modes.
- [ ] P3.02 Implement automatic gameweek detection.
- [ ] P3.03 Implement pre-match production mode.
- [ ] P3.04 Implement partially completed gameweek mode.
- [ ] P3.05 Implement live gameweek mode.
- [ ] P3.06 Implement provisional review mode.
- [ ] P3.07 Implement finalized review mode.
- [ ] P3.08 Detect completed and remaining fixtures.
- [ ] P3.09 Detect teams and players still to play.
- [ ] P3.10 Track additional double-gameweek fixtures.
- [ ] P3.11 Support blank gameweeks.
- [ ] P3.12 Support postponed and rescheduled matches.
- [ ] P3.13 Handle season opening and closing.
- [ ] P3.14 Calculate available provisional points correctly.
- [ ] P3.15 Handle pending bonus and substitution information.
- [ ] P3.16 Adapt all five scenes to available verified data.
- [ ] P3.17 Generate dynamic contextual Ryan narration.
- [ ] P3.18 Display appropriate gameweek status.
- [ ] P3.19 Allow manual execution at any gameweek stage.
- [ ] P3.20 Support separate provisional and finalized revisions.
- [ ] P3.21 Prevent duplicate snapshot uploads.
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


## 8 — Strict preservation rules
Preserve approved original graphics, animation, transitions, player cards/photos, background music, Ryan voice/speed/pitch/pronunciation, audio balance, FPL VORTEX logo/branding, five scenes, original 33-cell notebook, 4K video, verified mathematical models, required Google Drive outputs and PRIVATE YouTube configuration. Do not redesign. Change dynamic data presentation only for accuracy, readability or correct GW status. Correct verified math bugs without replacing original models unnecessarily. Do not modify Day 2, Day 3, WC-FH, FPL-FDR or MY-FPL-DATA. Read-only inspection and authorized reuse allowed.

## 9 — Engineering standards
Production-quality maintainable code, preventive engineering, root-cause fixes, avoid unnecessary complexity/dependencies, stable interfaces and reliable data contracts. Use appropriate tools/plugins/skills, prefer verified free services, avoid unnecessary paid services. Never fabricate data/test results, hide production failures, disable legitimate tests, hardcode GW-specific temporary fixes, introduce unnecessary regressions or make unrelated changes.

## 10 — GitHub push, merge and cleanup
For every authorized phase inspect latest main; create dedicated branch; implement authorized changes; complete tests; inspect all changes; commit and push; create PR; complete required Actions; fix in-scope failures; merge after checks pass; verify merged main; update permanent docs and commit verified records; delete completed development branch and remove unnecessary artifacts. No completed PR left open/draft, unnecessary temporary branches or verified changes uncommitted/unmerged. No bypass of branch protection, force push main or rewrite protected history. Report genuine permissions/check blockers; never falsely report merge.

## 11 — Obsolete data and code cleanup
Inspect and safely remove obsolete Day 1 calculation code, superseded Day 1 FDR, conflicting math paths, unnecessary duplicate/superseded generated datasets, unused scripts/config/dependencies, temporary caches, abandoned current-project artifacts, superseded drafts and unnecessary temporary branches. Before deleting confirm obsolete, check all references including Day 2/3/other workflows, verify replacement and preserve audit/rollback. Do not delete valuable historical FPL data, required source datasets, approved graphics/media, required math code, files used elsewhere, production records, receipts, dedup records, credentials, active workflows, main/protected branches, unrelated PRs or unrelated drafts. Remove obsolete active paths, not valuable history.

## 12 — Security and publication
Maintain existing repository visibility; never make private repositories public or expose private data, credentials, secrets/tokens or commit sensitive information. YouTube PRIVATE only; never public/unlisted. Do not change schedules without permission. Preserve authentication and dedup safeguards. Non-publishing routine tests; real private uploads only when authorized phase requires or owner explicitly requests. Never publish incorrect, misleading or fabricated data.

## 13 — Verification and completion report
Report phase number/name/status, completed/remaining checklist items, resolved root causes, files created/modified/removed, data and math sources, consistency verification, FDR parity where applicable, unit/integration/regression/Actions results, commits/PR links, merge status, main verification, branch cleanup, blockers, overall completion percentage and next recommended phase. Use actual evidence. No completion while mandatory tests, merge or verification outstanding.

## 14 — Mandatory stop and continuation
After successfully completing authorized phase STOP and report: "PHASE X COMPLETE AND VERIFIED. All authorized changes have been tested, pushed, merged and cleaned up. Shall I proceed with PHASE Y?" Do not automatically begin next phase. On RUN PHASE Y, read saved roadmap/instructions/progress directly from GitHub; continue only authorized phase; never require prompt again. If incomplete report PHASE X BLOCKED or PHASE X PARTIALLY COMPLETE with exact remaining issue and preserve verified progress. After Phase 8 report final completion; no extra phases.

## 15 — Final execution principle
READ PERMANENT INSTRUCTIONS → INSPECT → IDENTIFY ROOT CAUSE → PLAN → IMPLEMENT ONE STEP → TEST → VERIFY → COMPLETE AUTHORIZED PHASE → COMMIT → PUSH → CREATE PR → VERIFY CHECKS → MERGE → VERIFY MAIN → CLEAN UP → UPDATE PROGRESS → STOP.

Final target: DAY 1 ONLY; eight completed phases; independent centralized engine; verified original VORTEX mathematics/history; exact authoritative FDR; consistent data across 33 cells and five scenes; future compatibility Day 2/3; flexible manual execution any GW stage; accurate provisional analysis; maximum automatic recovery; preventive testing and safe rollback; preserved graphics, animation, Ryan, music and private upload; no unnecessary duplicate calculations or obsolete active data; no completed work left open/draft, unnecessary temporary branches, unrelated repository changes or unverified changes entering production.

INITIAL AUTHORIZATION: Save complete master prompt and roadmap, initialize tracker, immediately execute Phase 1 sequentially one checklist item at a time, test, verify, commit, push, merge and clean up. After Phase 1 succeeds STOP: "PHASE 1 COMPLETE AND VERIFIED. Shall I proceed with PHASE 2?" No Phase 2 until authorized. BEGIN PHASE 1 NOW.
