# Manual Studio — private script and manager input (stage 2.2)

New manual-only workflow, available on main or feat/vortex-manual-studio. It prepares input data only; it does not render video, synthesize narration, publish, upload artifacts, or touch the original Day 1 workflow.

The repository is public. Only paste text safe for public disclosure into dispatch fields. Never put an FPL Manager ID, private links, tokens, or personal details into these fields. The owner authorized the supplied public FPL entry reference as the Studio default. No manager-ID secret or weekly input is required. The default is visible in public source code; STUDIO_FPL_MANAGER_ID remains an optional secret override. For private scripts use STUDIO_PRIVATE_INTRO, STUDIO_PRIVATE_REVIEW and STUDIO_PRIVATE_FINAL secrets instead, leaving matching visible fields empty. Secret values take precedence. Only optional private script or manager-override secrets need owner configuration.

The review data is retrieved from the official FPL API, selects the latest available manager history before the next deadline, labels unverified history provisional, and only retains selected squad/player names, captain/vice flags, points and ranks. Do not expose manager IDs, team/manager names, entry URLs, raw responses or script contents in public outputs. Squad and rank can still permit indirect identification; review that before publishing. The renderer must have its own final image/text/narration privacy audit. No private artifact upload. Temporary manifest is deleted after preflight.

After the owner's authorized merge, open Actions → VORTEX Manual Studio - Input Preparation → Run workflow, select main, and enter the eleven numbered commentary fields in video order:

- 01 - Intro & Hook
- 02 - My Gameweek Review
- 03 - Slide 1: Team Statistics
- 04 - Slide 2: Top xG Players
- 05 - Slide 3: DEFCON Monsters
- 06 - Slide 4: Game State Analysis
- 07 - Slide 5: Opponent Exploit Matrix
- 08 - Slide 6: Transfer Market & Ownership
- 09 - Slide 7: Top xPts - Next 6 Gameweeks
- 10 - Slide 8: Chip Strategy
- 11 - Final Thoughts

The intro is required at preparation time. Other fields may be blank while developing the script. The eight analytical commentary fields are manual, mapped explicitly to their corresponding report identifiers. Blank fields remain blank; no automatic personal opinions are generated. Standard CTA/outro integration is planned separately. The automatic report mathematics are unchanged. No automatic publishing or scheduled runs are enabled. This is input preparation only; the script and manifest are not retained as an artifact. Full MP4 generation must not be claimed until renderer, audio and data integration are implemented and tested.

The input/privacy unit suite includes all eleven script fields, exact report mapping, blank fields and identity rejection. No live FPL run or GitHub Actions run verified. The actual director, eight landscape renderers, audio timing, and private MP4 output remain pending.
