# VORTEX MANUAL STUDIO

Manual-only, single saved master script. Open Actions → VORTEX MANUAL STUDIO → Run workflow on main. Blank script reuses the privately saved script; pasting a replacement updates it through the existing save token. Do not enter confidential text in a public-repository workflow dispatch.

## Current runtime
- Read canonical, verified MY-FPL-DATA forecasts and the matching observation export. No independent model. Missing or stale observed data is blocked, not zero-filled.
- Render the actual native player card with official roster-linked portraits and opponent crests; no generated or legacy player images.
- Draft: render the twelve supported section layouts in script order, synthesize Ryan speech with the recorded settings, measure actual audio, animate panel reveals, encode scene MP4s, and assemble/decode-check the complete 480p draft. The current timeline uses scene-duration budgets; arbitrary production directions and narration-specific panel boundaries remain subject to review.
- All unpublished media stays in the runner's temporary workspace and is removed. A completed draft is not a public artifact and is not uploaded automatically.
- Final: deliberately blocked until complete current report evidence (including game state and opponent positional evidence), full requested scene layout/timing, script-stat reconciliation, kit visual review and exact WC/FH speech parity are verified. No incomplete video may be delivered as final.
- Other workflows, posting schedules, credentials and repositories are unchanged.

## Tests
The manual workflow's pull-request job runs the input, routing, canonical forecast, report, asset, native-card and actual FFmpeg media tests. Synthetic fixtures exercise encoding without private scripts or network access. These tests do not establish live Ryan or YouTube parity.
