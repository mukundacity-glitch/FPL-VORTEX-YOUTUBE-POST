# PLAN 1A — VORTEX MANUAL STUDIO: Data and Reliability Foundation

**Status: requirements locked by user approval; implementation incomplete.**
Baseline: 775870227ab07616d9e8ea95256a0ffafd9688b9.
Governing details: [DATA_CONTRACT.md](DATA_CONTRACT.md).

## Locked requirements

- Two primary analytical sources only: official FPL API for observations and MY-FPL-DATA for canonical mathematics, predictions, decision and simulation outputs. No competing model or unapproved third-party data sources.
- Official data coverage: player and team identities, live and settled statistics, fixtures/results, historical records, prices and verified changes, FPL transfer market, confirmed roster changes, injury/availability, suspension information, and publicly available own/other-manager records.
- Canonical coverage: FDR, projected goals/conceded, clean-sheet probabilities, xMins, xPts, xG/xA/xGI, DEFCON, future predictions, decision support, existing simulations and backtest/evaluation evidence where verified and available.
- Download and validate one coherent local edition before rendering. No cross-repository calls during scene rendering. Retain provenance, hashes, timestamps, season/GW, player and fixture IDs. Historical-only scenes must not depend on future forecasts.
- Distinguish actuals, predictions, research outputs and bookmaker odds. Never invent statistics or unavailable information, infer hidden manager squads, or silently reuse stale data. Price changes require a verified same-season baseline.
- Stage approved graphics, fonts, music, player portraits and club crests locally with identity checks, bounded retries and verified cache/recovery. No wrong-player substitution. Media hosts are asset sources, not analytical providers.
- Keep all existing production workflows, settings, schedules, credentials and upstream repositories untouched. New work restricted to the isolated Studio branch. No new paid services or automatic public publishing.
- Product context: one future workflow named VORTEX MANUAL STUDIO, three independent optional video slots, script/slide headings, meaning-preserving correction or exact narration, automatic scene selection and approved Ryan voice. These are downstream implementation requirements, not delivered by Plan 1A.

## Acceptance gates

1. Validate official and canonical live inputs, settlement, freshness, lineage and model identity; verify prices/manager records and required source fields.
2. Exercise stale/missing inputs, changed fixtures/rosters, missing media, retries and cache integrity. Test actual and historical-only paths.
3. Confirm deterministic local data handoff, no upstream writes, no private material in public logs/artifacts, and no changes to existing workflows.
4. Run regression and live read-only smoke tests on the exact candidate commit; report failures and gaps. Do not claim verified or ready until evidence exists.

## Current implementation state

Snapshot foundation, source contract, public observation adapters and ten initial test cases committed. Persistent asset/price cache, full canonical simulation/decision integration, workflow wiring, tests and production renders remain pending or unverified. Plan lock is not a merge, deployment, or test pass. Any substantive change to these requirements needs explicit user approval.
