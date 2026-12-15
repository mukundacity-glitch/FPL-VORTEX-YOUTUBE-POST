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

Every field is optional. Empty or whitespace-only sections are omitted from scripts, script_order and scene_routes. The box determines playback order, not the report displayed. A report is requested only by a nonempty scene's resolved data sources. Manager review is fetched only if a nonempty scene requests MANAGER_REVIEW, even if that scene is outside the review box. If every field is blank, preparation stops before any FPL request. Future rendering must consume scene_routes in active script_order without inserting skipped scenes, narration or placeholders. report_order is the deduplicated data dependency order, not the playback order. report_scripts is a compatibility lookup to the first referencing scene; report_script_sections and scene_routes retain all occurrences. No automatic personal opinions are generated. Standard CTA/outro integration is planned separately. The automatic report mathematics are unchanged. No automatic publishing or scheduled runs are enabled. This is input preparation only; the script and manifest are not retained as an artifact. Full MP4 generation must not be claimed until renderer, audio and data integration are implemented and tested.

The input/privacy unit suite includes all twelve script fields, exact report mapping, blank-section omission, review-request skipping and identity rejection. No live FPL run or GitHub Actions run verified. The actual director, eight landscape renderers, audio timing, and private MP4 output remain pending.

## Script-driven data selection

Recognized topic phrases override the named input box. Multiple report topics are recorded in first-mention order without rewriting or moving the user's script. If no specific topic is recognized, the named report box is an explicitly labelled fallback; generic intro/final text stays editorial. This is deterministic phrase matching, not full semantic understanding. Official roster full names, exact-case web names and initial-plus-surname matches provide player-card IDs; ambiguous names are recorded rather than guessed. Actual graphic data must be looked up from the verified snapshot using these source and player IDs, never inferred from figures in the script or screenshot. The renderer must flag unsupported or ambiguous instructions and numerical discrepancies rather than alter the narration. No script organization is authorized.

Player-card visual reference: use the supplied Jackson card hierarchy (identity and club-colored portrait block, ownership and labelled per-90 stats, upcoming six-GW fixture rows with opponent, venue and per-fixture xPts) as a layout reference only. Adapt to native 4K with locked VORTEX brand/logo/FDR palette. Use official portraits, position-relevant observed metrics, verified cohort ownership only when available, actual forecast values, DGW/BGW/TBC handling and narration-bound stat pop/reveal animation. Do not copy reference data. The player_card_style field is renderer metadata only; graphic and timing implementation remain pending.

Local validation: 25 unit tests (18 input/privacy and 7 routing), including misplaced reports, manager review, exact player matching, ambiguity, multi-source ordering and blank sections. Live report generation, rendering and instruction parsing are not implemented by this routing patch.

## Render profile and script instructions

The first workflow input selects draft (854x480 at 10 FPS, nominal 16:9) or final (native 3840x2160 at 30 FPS, exact 16:9). Draft is the default. The profile travels in the private scene manifest. This is a rendering contract, not a claim that native graphics have been rendered. The media packager already has matching output profiles.

Each script input accepts plain narration, or standalone [SCRIPT], [ANIMATION], [NARRATION], [TIMING], [TRANSITION], [GRAPHICS] headings. Narration supports Voice: Ryan, Rate: +7%, Pitch: +0Hz, Volume: +0% overrides. Unspecified settings use the locked opening enhanced or standard profile; no alternate voice. The original spoken words and playback order are preserved. Directives are not spoken, unknown headings or invalid numeric settings fail. Free-form visual/timing directions and unsupported narration properties are stored as unresolved, not silently executed or discarded. The router sees only the narration, not control instructions. Empty boxes still skip. Six new isolated parser/profile tests passed locally; end-to-end workflow integration and native scene renderer still require verification. This workflow remains input preparation only.
