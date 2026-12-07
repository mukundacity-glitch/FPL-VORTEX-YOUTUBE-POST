# Day 1 data contract — v1 foundation candidate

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
Private archive admission, full historical foundation and dependency isolation/lock verification pending. Centralize all data/metrics and consumers in Phase 4 without discarding verified existing models. No Day 2/3 integration.
