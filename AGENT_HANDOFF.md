# Agent handoff

## Rule for every AI agent, every task
1. Read this file and HANDOVER.md before starting.
2. Before the first change, record the task under Planned.
3. After every two work steps (edit, test, render, push), update this file
   BEFORE doing the next step. Also update it when stopping.
4. Each entry: date (UTC), agent, branch, files touched, what is verified, next action.
5. Never write secrets or tokens here. Never mark unverified work as done.
6. Follow AGENTS.md: work on a branch, open a pull request, do not touch
   production workflows, schedules or uploads without the owner's approval.

## Planned
- 2026-12-27 (UTC), Codex, codex/day2-portrait-layout: owner reviewed uploaded
  video and requires original hero-card structure retained, a larger left portrait,
  and a clearly visible right portrait/crest/name/five-GW FDR/xPts through every
  explanation. Uploaded forecast frame confirms existing panel is present but too
  small; inspect image bounds and strengthen native-size preview/integration checks.
  No new production run/upload: owner will run manually. Preserve schedules and voice.
- 2026-12-27 (UTC), Codex, branch codex/day2-broadcast-narration: owner authorised
  Day 2 fixture commentary, original branding, persistent player panels, natural names,
  repetition cleanup, PR/merge/branch cleanup and final Private upload. Latest successful
  run 52051366923 uses day2.script_video. Preserve automatic/manual triggers and schedules.
  Verified: inspected workflow, renderer, voice profile and prior run. Next: isolated fixes,
  real browser/audio checks, CI and Private delivery. Stitch authentication unavailable.
- Apply the new VORTEX graphics to the WC/FH video (wc_fh/).
- Later: Day 1, Day 2, Day 3 with the same style.

## In Progress
- 2026-12-27 (UTC), Codex, codex/day2-portrait-layout: 143 Day 2 tests and 2
  existing hero renderer regressions pass. Expanded browser suite: 98 layouts,
  including ordinary/double/blank weeks. Actual 15-player stills pass and the
  main hero was rendered through all 120 frames of its original chart animation
  with the enlarged left portrait. Both Thermos reviews found no material issue.
  Next: push PR/CI/merge/branch cleanup; owner performs the next production run.
- 2026-12-27 (UTC), Codex, codex/day2-portrait-layout: 10 focused tests pass,
  including native 4K pixel comparison proving only the hero photo slot changes.
  All 56 Chromium layouts pass with explicit portrait size/position, crest above,
  name and five-week strip below, footer clearance and left-only captions. Next:
  inspect real-player previews/encoded sample, broad regressions and review/PR.
- 2026-12-27 (UTC), Codex, codex/day2-portrait-layout: inspected actual Private
  upload at 2:08: right portrait panel exists but is undersized. Hero root cause:
  PIL thumbnail never upscales 500px portraits into its 1230x1150 slot. Added an
  opt-in fit of visible portrait bounds only; hero coordinates and other routes
  unchanged. Enlarged explanation panel/portrait and kept caption in left column.
  Next: native-pixel hero regression and encoded Buy/Hold/Sell preview verification.
- 2026-12-27 (UTC), Codex, codex/day2-delivery-receipt: delivery COMPLETE.
  Final/4K run 52069857089 succeeded; 99/99 scenes rendered, 17.9-minute media
  assembled/decoded, and YouTube Private/channel/title/run identity verified at
  09:54:53 UTC. Fixture narration 38.87s. User will run future scripts manually;
  no additional run started. Both implementation PRs #278/#279 merged and branches
  deleted. Next: merge this documentation receipt; no runtime changes.
- 2026-12-27 (UTC), Codex, codex/day2-delivery-receipt: footer follow-up #279
  merged as d5ee689dcda1c44e4d339c982af734f078d61c10 after all checks passed.
  Feature branch removed locally/remotely. Replacement final/4K workflow run
  52069857089 dispatched on main; rendering and Private readback still pending.
- 2026-12-27 (UTC), Codex, codex/day2-footer-visibility: focused 12 tests,
  actionlint and diff check pass; both Thermos follow-up reviews report no findings.
  Initial run 52068467324 confirmed cancelled before assembly/upload. Next: push
  footer follow-up, pass GitHub checks, merge and dispatch replacement final run.
- 2026-12-27 (UTC), Codex, codex/day2-footer-visibility: stopped run
  52068467324 before upload after inspecting the shared periodic popup: its lower
  placement would cover restored footer handles. Script-only assembly now schedules
  that duplicate banner beyond the programme; closing CTA and other routes unchanged.
  Updated README and Day 2 handover to distinguish pasted/final from blank/automatic.
  Next: focused regression, PR checks, merge and replacement final Private run.
- 2026-12-27 (UTC), Codex, codex/day2-delivery-receipt: PR #278 merged as
  2e3fdc43d306250895d7633134beef561c85a054 after every GitHub check passed.
  Feature branch removed locally/remotely. Final script workflow run 52068467324
  dispatched with render_profile=final, original last-run selections and revised
  narration. Next: verify completed 4K assembly and Private YouTube API readback.
- 2026-12-27 (UTC), Codex, codex/day2-broadcast-narration: final validation PASS:
  141 Day 2 tests, 9 editorial tests, 56 Chromium layouts and actionlint. Thermos
  correctness/quality reviews resolved; added canonical ampersand club-name regression.
  Real 4K panels and original full-size footer inspected. Next: push draft PR, require
  green GitHub checks, merge, delete feature branch and run final Private delivery.
- 2026-12-27 (UTC), Codex, codex/day2-broadcast-narration: live master + official
  observations verified GW18; all 15 actual player panels and both FDR boards pass
  native 4K. Ryan fixture commentary measured 38.784s. Restored footer's visible
  artwork bounds (near-transparent padding had shrunk handles). Added readback of
  Private/channel/title/run identity with existing uploader verifier. 139 Day 2 tests
  passed before final upload regression was added; focused 12 tests pass. CI-only
  expert check now validates live roster and proves insufficient panel blocks release;
  all other failures propagate. Next: complete CI, merge and final Private run using
  recovered prior selections and newly varied nine-section narration.
- 2026-12-27 (UTC), Codex, codex/day2-broadcast-narration: 136 Day 2 tests and 9
  editorial tests pass with resolved macOS TMPDIR; 56 real Chromium layouts pass at
  draft/final scales. Refreshed read-only master checkout for live preflight.
  Thermos review caught canonical club-name double expansion; fixed with idempotency
  regression. Compact fixture fallback now retains reasons. Next: live images/audio,
  final review and CI. Existing runtime triggers, schedules and credentials unchanged.
- 2026-12-27 (UTC), Codex, codex/day2-broadcast-narration: added script-only spoken
  identities, five-GW schedule ranking, original branding rails and persistent portrait/
  crest/FDR/xPts panel. Integrated renderer and measured 40s fixture narration gate.
  Verified: original parser/name-matching tests pass (3). Next: regression/browser/audio
  validation and review before PR. Automatic renderer and schedule files untouched.
- 2026-12-27 (UTC), Claude, branch fix/day2-script-roster: pasted-script video should stop on a
  player-list change only if it touches a picked player, and follow the Day 2 any-age rule. Done, 131 tests run (1 skipped), offline render rehearsal ok.
  Next: pull request, checks, owner approves merge.
- 2026-12-27 (UTC), Claude, branch fix/day2-name-matching: owner asked the pasted-script name reader
  to resolve misspellings, last names and initials itself (day2/script_video.py). Code and tests done; 130 Day 2 tests run, 1 skipped.
  Next: pull request, checks, owner approves merge.
- 2026-12-23, Claude (chat): standalone WC/FH style sample with channel logo,
  rendered outside the repo. Not connected to wc_fh/.
- Branch wcfh-new-graphics was NOT created: GitHub returned 403 for the chat connector.

- 2026-12-23 (UTC), Claude, branch docs/agent-handoff: added this file and the HANDOVER.md
  line. The logo sample from the earlier chat is not in the repo. No code or workflow changed.
- 2026-12-23 (UTC), Claude: opened PR #274. Read the latest WC_FH_source.ipynb backup on Drive
  (dated 20 Dec; not confirmed to be the notebook the failed runs used). Cell 14 ValueError cause
  NOT found; the workflow hides the message. Next: owner approves a diagnostic change that reports
  the failing line number only. Nothing rendered, triggered or uploaded.
- 2026-12-23 (UTC), Claude: owner approved "merge fix and proceed". PR #274 merged. Branch
  fix/wcfh-safe-line-diagnostic reports file:line of a failed cell (no message text). 81 wc_fh tests
  pass locally. Next: merge after checks, run WC-FH (Both/Auto), fix the reported line.
- Style target: owner sent a reference video (another creator's). Use its layout ideas only, with
  VORTEX branding and data.

## Remaining
- Get the owner's approval of the WC/FH style.
- Get the Wildcard / Free Hit squad (or latest selection_*.json from Drive).
- Integrate into the wc_fh renderer on a branch, run tests, check a full render.
- Voice narration, music and timing with the new scenes.
- WC-FH runs 50819271399 and 50701777713 (21 Dec) failed: "Cell 14 ValueError". Fix before the next render.
