# Day 1 data contract — v1 verified foundation

Phase 2 introduces a reusable data interface in vortex/day1_engine. Phase 3 adds flexible gameweek modes; Phase 4 migrates the 33-cell/five-scene consumers and verifies model and exact FDR parity. Existing production consumers remain in place until replacement validated.

## Official facts
snapshot.py validates unique positive integer official player/team/fixture/gameweek/position identifiers, team and event references, offset-aware timestamps, and finalized fixture scores. Keys are tuples (season, kind, official ID); stable official player/club codes remain in raw data and must not be assumed equivalent to season-local IDs. Unassigned fixture and double-GW rows retained. The season derives from official deadlines, as in fpl_fdr.pipeline.season_of. The canonical JSON includes schema version, season, observed_at, raw bootstrap, fixtures and explicitly selected live GW responses, each with exact endpoint, retrieval timestamp and SHA-256. Snapshot ID is SHA-256 of canonical content before ID insertion. Detached decoded views protect immutable serialized bytes; content-addressed storage refuses conflicting overwrite. Freshness policy checks each endpoint, default 30 minutes; refresh fetches each endpoint once and refuses missing/invalid requested live payloads. No claims of simultaneous server-side atomicity. No entry/picks/history data or cross-source atomic settlement contract yet.

Run non-publishing capture with python -m vortex.day1_engine /private/path --gameweek N. Output must be outside checkout. This uses existing official transport, not a fabricated fallback. No schedule changes.

## Historical inputs
MY-FPL-DATA independent_data archive is private. Its archive_reader and refresh_archive define the upstream schema; history.py verifies checksum, receipt, GW range, fixture identities/scores, goal chronology and team-state coverage for local historical replay. It must not be used as fresh live data. Actual archive and status must be supplied through approved private storage or read-only authorized checkout; do not commit to this public repository or public Actions artifacts. No cross-repository credentials copied. Existing live FPL-Core data checkout and private Drive sources preserved pending verified replacement. Provider attribution retained in original archive.

## Mathematics
models.py exposes the original 18 model cells and SHA-256 without executing video or substituting equations. Canonical source: 1_final_day1.py, current base ba6cb14f83068ae224ebd0cdc5b1d92acb90e458. MY-FPL-DATA run_original_model.py pins original Day 1 producer and uses those same 18 boundaries; its seed is historical-only and preserves research/release flags. Do not use seed as current forecast. Model outputs, coefficients and exact parity must be verified in Phase 4. Current market policy copied verbatim from original Day 3 selection function at ba6cb14f83068ae224ebd0cdc5b1d92acb90e458; no further Day 3 imports in Day 1 market desk. Future consumers may use the snapshot/model interface without Day 1 graphics dependencies.

Exact FDR authority: fpl_fdr at ba6cb14f83068ae224ebd0cdc5b1d92acb90e458; config, source, strength, probabilities, pipeline, render, Excel and data provenance jointly define numerical and presentation contracts. Legacy notebook FDR and value-board official-difficulty proxy are distinct; neither may replace authoritative FDR during Phase 4. No FDR workflow/source edits or parity claim.

## Remaining
Actual private cross-repository runner authorization/admission passed in trusted-main non-publishing run 47726772562, job 146326762657. Independent official snapshot capture and approved-media runtime passed real PR CI; model-export contract and historical import tested with offline fixtures. Centralize all data/metrics and consumers in Phase 4 without discarding verified existing models. No Day 2/3 integration.

### Private acquisition and media/runtime versioning
A maintainer can verify the pinned historical archive on a trusted computer using the read-only `DAY1_HISTORY_READ_TOKEN` injected securely into the environment. From the repository root, run the following in a private shell without shell tracing. It does not touch Drive, render video, or use YouTube.

```bash
(
    set -eu
    umask 077
    archive_dir="$(mktemp -d /tmp/day1-history.XXXXXXXX)"
    trap 'rm -rf -- "$archive_dir"' EXIT
    python -m vortex.day1_engine.history_import 828d288b4dc82c38b0dfabc2b10a125487b3f4a4 "$archive_dir"
)
```

The CLI reads only the two pinned archive files, rejects redirects, validates before storing by checksum, refuses public-checkout destinations, and does not print credentials or archive contents.

Approved audio and artwork source identities are locked, and the existing FFprobe and image checks remain. Direct Python pins plus verified historical constraints, exact Python/Node and npm lock are tested by the new non-publishing Day 1 runtime gate; FFmpeg/rclone security updates are retained within Ubuntu LTS and capabilities must pass.

The Day 1 Actions form has no verification or render-only options. The maintainer command above replaces the old credentialed archive check in Actions; it verifies archive access on that computer, not runner credentials, ongoing synchronization, or a live snapshot.

The Day 1 asset contract additionally pins the exact original Inter font and OFL license by Git blob identity in vortex/scene3_assets; Scene 3/4 embed identical bytes independently of Day 2. Retained cross-workflow tests are safety audits only, not production data imports.

The `forecast.load_model_export` interface consumes the canonical MY-FPL-DATA producer's three-file export plus receipt, verifying file SHA-256 and original manifest digest, source identities, season/GW/deadline, original model versions and release flags. It preserves all original metric values and nulls. `legacy_notebook_team_fdr` is intentionally named separately from authoritative FPL-FDR. The original model is not reimplemented or substituted; current-use requires a matching, pre-deadline fresh forecast, and original non-actionable flags remain non-actionable. Fixture tests verify this contract; actual current private model exports still require authorization and verification.

The engine transport requests canonical public API paths with existing production HTTP headers and bounded error handling; it does not append the legacy undocumented cache-busting query or substitute another provider after HTTP denial. A current-source verification failure is explicit, never a fabricated or historical fallback. The existing production notebook and preflight remain unchanged until later migration.

Verified engineering head 6bb984398d9b583a0f3fd845b864b337abb48797, merged 14300454694e7b7266478bd96d9ef65a663fe681. Real official snapshot and locked media validation PASS in Day 1 run 47724801094. Private source was independently validated through GW14; private runner access was verified by the trusted-main `verify_history_only` dispatch 47726772562 (job 146326762657); no production publishing or ongoing synchronization was performed. No full live model or publication approval.

Phase 3 checkpoint: vortex/day1_engine/adaptive.py consumes the immutable snapshot; distinguishes PRE_MATCH, LIVE, PARTIAL, PROVISIONAL, FINAL, blank and season boundaries; tracks fixture and club/player remaining identities without inferring participation. manager_points uses official multipliers and transfer deductions only, omits missing totals and exposes official rank only after score lock. revision_identity excludes receipt timestamps but is not yet bound to publication. All nine offline scenarios and actual official snapshot classification passed in non-publishing CI 47729739602. Production admission/render/audio/upload unchanged; not yet a complete Phase 3 integration.

Phase 3 active-season integration PR #141: verified observation of actual review picks, live points and official deductions; provisional rank withheld and observed score labeled in approved pitch/brief and contextual Ryan copy. Status-only Player Hero uses original layout when three reconciled profiles unavailable. Original final settlement gate retained; exact observed facts digest and render revision bind package to private upload tag/journal. Non-publishing CI 47732048755 passed real official entry observation and 311 test executions. Season opening/closing or fully blank upcoming GW requires an explicit no-review/no-preview renderer; no fake identities or forecast. Full live five-scene rendering and Ryan audio not certified by CI.
