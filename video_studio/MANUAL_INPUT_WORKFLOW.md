# Manual Studio — private script and manager input (stage 2.2)

New manual-only workflow, available on main or feat/vortex-manual-studio. It prepares input data only; it does not render video, synthesize narration, publish, upload artifacts, or touch the original Day 1 workflow.

The repository is public. Only paste text safe for public disclosure into dispatch fields. Never put an FPL Manager ID, private links, tokens, or personal details into these fields. The owner authorized the supplied public FPL entry reference as the Studio default. No manager-ID secret or weekly input is required. The default is visible in public source code; STUDIO_FPL_MANAGER_ID remains an optional secret override. Visible script fields are authoritative. Previous optional script-secret fallbacks are no longer read, so a blank field always skips that section. The optional manager-ID override remains supported.

The review data is retrieved from the official FPL API, selects the latest available manager history before the next deadline, labels unverified history provisional, and only retains selected squad/player names, captain/vice flags, points and ranks. Do not expose manager IDs, team/manager names, entry URLs, raw responses or script contents in public outputs. Squad and rank can still permit indirect identification; review that before publishing. The renderer must have its own final image/text/narration privacy audit. No private artifact upload. Temporary manifest is deleted after preflight.

After the owner's authorized merge, open Actions → VORTEX Manual Studio - Input Preparation → Run workflow, select main, and enter the twelve numbered commentary fields in video order:

- 01 - Intro & Hook
- 02 - Intro Brief / Why?
- 03 - My Gameweek Review
- 04 - Slide 1: Team Statistics
- 05 - Slide 2: Top xG Players
- 06 - Slide 3: DEFCON Monsters
- 07 - Slide 4: Game State Analysis
- 08 - Slide 5: Opponent Exploit Matrix
- 09 - Slide 6: Transfer Market & Ownership
- 10 - Slide 7: Top xPts - Next 6 Gameweeks
- 11 - Slide 8: Chip Strategy
- 12 - Final Thoughts

Every field is optional. Empty or whitespace-only sections are omitted from scripts, script_order, report_order and report_scripts; a skipped review has review=null and makes no manager-data requests. If every field is blank, preparation stops before any FPL request. Future rendering must consume only the active script_order/report_order without inserting skipped scenes, narration or placeholders. No automatic personal opinions are generated. Standard CTA/outro integration is planned separately. The automatic report mathematics are unchanged. No automatic publishing or scheduled runs are enabled. This is input preparation only; the script and manifest are not retained as an artifact. Full MP4 generation must not be claimed until renderer, audio and data integration are implemented and tested.

The input/privacy unit suite includes all twelve script fields, exact report mapping, blank-section omission, review-request skipping and identity rejection. No live FPL run or GitHub Actions run verified. The actual director, eight landscape renderers, audio timing, and private MP4 output remain pending.
