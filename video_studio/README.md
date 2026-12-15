# VORTEX MANUAL STUDIO

Manual-only, single saved master script. Open Actions → VORTEX MANUAL STUDIO → Run workflow on main. Blank script reuses the privately saved script; pasting a replacement updates it through the existing save token. Do not enter confidential text in a public-repository workflow dispatch.

## Current runtime
- Read canonical, verified MY-FPL-DATA forecasts and the matching observation export. No independent model. Missing or stale observed data is blocked, not zero-filled.
- Render the actual native player card with official roster-linked portraits and opponent crests; no generated or legacy player images.
- Draft: render the twelve supported section layouts in script order, synthesize Ryan speech with the recorded settings, measure actual audio, animate panel reveals, encode scene MP4s, and assemble/decode-check the complete 480p draft. The current timeline uses scene-duration budgets; arbitrary production directions and narration-specific panel boundaries remain subject to review.
- All unpublished media stays in the runner's temporary workspace and is removed. A completed draft is not a public artifact and is not uploaded automatically.
- Game state and positional vulnerability read the original model provider archive at the exact forecast provider commit; official fixture and score reconciliation, linked-shot coverage and source hashes are mandatory. The positional map shows observed shot locations, not fabricated movement.
- Final: native 3840×2160/30fps rendering and isolated private-only YouTube delivery are wired. Release requires complete verified report evidence and an independent review record bound to the exact scene plan, model and assets (`STUDIO_RELEASE_APPROVAL`). No approval is automatically fabricated. Existing save-token storage persists upload intent and prevents duplicate inserts. An unreviewed or incomplete video must not be delivered as final.
- Ryan uses the pinned WC/FH speech literal and approved pronunciation compatibility, with measured word timings. Actual listening, exact per-cue animation alignment and private notebook runtime parity still require review.
- Other workflows, posting schedules, credentials and repositories are unchanged.

## Tests
The manual workflow's pull-request job runs the input, routing, canonical forecast, report, asset, native-card and actual FFmpeg media tests. Synthetic fixtures exercise encoding without private scripts or network access. These tests do not establish live Ryan or YouTube parity.
