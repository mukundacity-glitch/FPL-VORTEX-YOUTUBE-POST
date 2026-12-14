# Manual Studio — private script and manager input (stage 2.2)

New manual-only workflow, restricted to the isolated feat/vortex-manual-studio branch. It prepares input data only; it does not render video, synthesize narration, publish, upload artifacts, or touch the original Day 1 workflow.

The repository is public. Only paste text safe for public disclosure into dispatch fields. Never put an FPL Manager ID, private links, tokens, or personal details into these fields. The owner authorized the supplied public FPL entry reference as the Studio default. No manager-ID secret or weekly input is required. The default is visible in public source code; STUDIO_FPL_MANAGER_ID remains an optional secret override. For private scripts use STUDIO_PRIVATE_INTRO, STUDIO_PRIVATE_REVIEW and STUDIO_PRIVATE_FINAL secrets instead, leaving matching visible fields empty. Secret values take precedence. Only optional private script or manager-override secrets need owner configuration.

The review data is retrieved from the official FPL API, selects the latest available manager history before the next deadline, labels unverified history provisional, and only retains selected squad/player names, captain/vice flags, points and ranks. Do not expose manager IDs, team/manager names, entry URLs, raw responses or script contents in public outputs. Squad and rank can still permit indirect identification; review that before publishing. The renderer must have its own final image/text/narration privacy audit. No private artifact upload. Temporary manifest is deleted after preflight.

GitHub requires a workflow_dispatch definition on the default branch to enable the Run workflow button. The user has not authorized modifying main; this file is staged on the Studio branch only and cannot be dispatched yet. Do not merge the entire branch or modify existing workflow settings to enable it.

Nine focused tests with synthetic official API responses passed locally; workflow YAML and privacy assertions passed. No live FPL run or GitHub Actions run verified. The actual director, eight landscape renderers, audio timing, and private MP4 output remain pending.
