# PLAN 1B — VORTEX MANUAL STUDIO: Premium Broadcast Graphics and Motion

Status: design baseline recorded under user instruction; implementation and visual approval pending.
Plan 1A remains locked and unchanged. This plan concerns only new Manual Studio graphics and motion adapters, not redesign of any running production workflow.

## Brand and design system

- Stage the approved MY-FPL-DATA premium_4k tokens, fonts, theme and graphic_specs from one verified revision, locally at run start. Existing YouTube logos, header/footer, handles, intro/outro and licensed audio remain authoritative for Studio branding.
- 3840 x 2160, 16:9, 30 fps final; existing 854 x 480 / 10 fps draft for inexpensive review. Compose at the native 4K canvas, not upscaled 1080p. Canonical 160px safe margins, 12-column grid, 40px gutter; native display typography and tabular numbers. Use full-board compositions rather than nested decorative cards.
- Canonical palette: navy #070D1F to #0B1B3A, gold #F5C542, cyan #22D3EE, white #FFFFFF. Canonical FDR 1–5: #257D5A, #00FF86, #EBEBE4, #FF005A, #861D46 with corresponding token foregrounds. Do not alter existing production palettes; adapt Studio only.
- Use approved Bebas Neue / Barlow Condensed / Inter family roles from the canonical tokens. Preserve minimum sizes, legends, safe zones and contrast rules. Split dense data across beats rather than shrinking illegibly.
- Feature card: official player portrait, jersey-primary image-block background, subtle club watermark clipped to that block, original VORTEX logo top-right, dark data area below, large player name/price/position/ownership, exact FDR fill and verified metrics. Keep one consistent identity card across applicable scenes, not repeated decorative duplicates.

## Reusable scene catalog

Each template has stable ID, purpose, supported data fields, source requirements, layout variants, timeline, asset requirements, and missing-data rules.

| Template family | Content and motion |
| --- | --- |
| opening / agenda / chapter / outro | Original approved brand; title and topic reveals, concise chapters |
| player_hero / player_comparison | Portrait focus, club colors, xPts/xMins/xG/xA/DEFCON and price; matching metrics, bar reveal, readable final hold |
| match_review / player_history | Official scores, match events where available, recent actuals; score reveal, line charts |
| fdr_board / fixture_rotation | Attack/defence/overall ratings, opponent, H/A, GW, doubles/blanks; tile sequence and rotation highlight |
| team_projection / clean_sheet | Goals, conceded and model probabilities, distinguish market odds; ranked bars and annotated uncertainty |
| projection_curve / statistical_chart | Actual vs forecast, comparable horizons, axes and units; draw lines/bars and highlight narrated data |
| transfer_desk / transfer_swap / price_watch | Buy/hold/sell, in/out, cost changes and verified price baseline; directional motion, net gains and explicit labels |
| injury / suspension / availability | Verified status, source date and return-date uncertainty; restrained status changes |
| ownership / differential / captaincy | Explicit sample, ownership vs EO, xPts and uncertainty; reveal/rank motion |
| squad_pitch / value_board / manager_review | Existing WC/FH and Day 1 boards, legal lineup, bench, captain/vice, actual budget; positional reveals |
| chip_planner / wildcard / free_hit | Comparable horizons, costs, hits, expected gains; before/after squad transitions |
| math_explainer / simulation / model_accuracy | Full-board sequential equations, intermediate verified values, real distribution/validation evidence; no decorative fake calculations or invented simulations |
| news / tactical_board / editorial | Relevant approved diagrams or text-led full board; factual availability limits and clear opinion labels |
| thumbnail | Topic-specific approved branding, strong focal player/subject, readable at phone size, no false claims |

Prefer existing Day 1, Day 2, Day 3, WC-FH, FDR, XG-DEFCON components via adapters; notebook-only components require extraction into new Studio-only adapters without altering the originals. No promise that all templates are currently callable independently.

## Motion direction and narration binding

- Scene heading and script intent choose a compatible template; player/team resolution uses official IDs; select metrics only from validated Plan 1A data. A later scene director implements ranking and explicit overrides.
- Motion library: pop-up reveal, stat count-up ending at exact value, chart drawing, sequential fixture reveal, player comparison, transfer swap, pitch placement, timeline and equation steps, section transitions.
- Use actual Ryan word boundaries or measured audio timing, not estimated fixed slide length. One deterministic clock, no random wall-clock effects. Scene holds remain stable; visual data and audio refer to the same snapshot. Avoid gratuitous zooms, flashing, looping background distraction or subtitle-only slides.
- Choose visual pacing to match script; exact script narration or meaning-preserving correction remains a separate Studio requirement. No unwanted narration rewrite.
- Stage assets before rendering; official ID/code portraits and correct crests, no synthetic stand-ins; use approved local graphics, source hashes and controlled recovery. No upstream network during scene rendering.

## Acceptance gates

1. Compare against existing approved visuals and canonical tokens; verify font loading, exact colors, asset identity, safe margins, long names, missing data, extreme values, double/blank GWs and readable phone-scale previews.
2. Verify template bindings, no invented stats, units, forecast labels, equal comparison horizons and source provenance.
3. Render actual draft and native 4K frames for every supported template; inspect intro, transitions, stat reveals, dense layouts, and final holds. Test deterministic seek/rewind; no overlap, clipping, missing images or unintentionally frozen motion.
4. Measure output resolution/FPS, narration timing, decode, audio peaks/loudness and clip duration on real sample video. No production approval from mockups alone.
5. Keep all six existing workflows, existing files outside Studio, schedules, credentials, other repositories and Plan 1A untouched. No new charges or public publishing.

Implementation: design specification only at this commit. Template adapters, asset cache, scene director, animation timeline, tests, 4K previews and production verification remain pending. Release only after actual evidence and review.
