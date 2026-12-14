# VORTEX MANUAL STUDIO — development only

Studio contains the independent data layer and a manual-only script input preparation workflow. It does not yet render video or upload to YouTube. Existing production workflows and upstream projects remain unchanged.

Open Actions → VORTEX Manual Studio - Input Preparation → Run workflow on main. See MANUAL_INPUT_WORKFLOW.md for privacy and current limitations.

## Source contract

- Forecast-dependent scenes: recalculate the copied original VORTEX model locally from fresh official FPL inputs and the existing raw match provider. Verify local engine provenance, receipt, official roster/schedule, selected model, forecast hash and freshness. No MY-FPL-DATA runtime checkout or published forecast export. See PLAN_1G_INDEPENDENT_MATH.md. Never silently substitute stale forecasts.
- Historical-only scenes: use official checked, settled Gameweek data;
  no master forecast checkout required.
- Atomically stage one local snapshot with per-file hashes. Rendering
  adapters must read this snapshot, not individually fetch data.
- A cross-run cache is not implemented in this change. A future cached
  forecast must pass the same live validation before use.
- Asset recovery is a separate gate: approved local branding/fonts/music,
  official ID/code-based portraits and club crests, verified local cache,
  bounded retry, no incorrect player/logo substitution. Do not publish
  final media with missing required assets.
- This repository is public: do not log scripts, upload private script
  artifacts, or store unpublished video files here.

Next stages: script parsing and correction, explicit scene registry, verified
asset staging, adapters for existing graphics, measured Ryan speech timing,
draft and final rendering, independent private upload and deduplication.
Do not merge or treat this as production-ready before end-to-end tests.

Offline test command from repository root:
`python -m unittest video_studio.test_snapshot -v`
