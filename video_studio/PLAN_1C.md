# PLAN 1C — VORTEX MANUAL STUDIO: Elite Typography, Editorial Hierarchy and Data Visualization

Status: revised under user instruction (revision 3); single-line headings, structured content and Studio-only branding requirements locked; implementation and visual acceptance pending.
Depends on [Plan 1A](PLAN_1A.md) and [Plan 1B](PLAN_1B.md), which remain unchanged.
Scope: new Studio only. This plan supersedes the earlier provisional suggestion to label the scene director as Plan 1C; scene direction remains a later implementation stage.

## Canonical type system

Read and locally stage the same verified MY-FPL-DATA premium_4k/tokens.json, fonts.json and font files used by Plan 1B. Preserve font licenses (SIL OFL 1.1), verify Git blob identities against the font manifest and fail preflight on missing required fonts rather than silently substitute a visually incompatible face.

| Role | Preferred family / weight | Canonical minimum at 3840 x 2160 |
| --- | --- | --- |
| Main slide heading | Bebas Neue 400 | 220 px |
| Supporting headline | Barlow Condensed 600/700 | 80 px |
| Player name | Barlow Condensed 700 | 110 px |
| Hero metric / rank | Barlow Condensed 700 | 130 px |
| Verdict / action | Barlow Condensed 700 | 90 px |
| Body data and labels | Inter 600/700 | 56 px |
| Pitch player name | Barlow Condensed 700 | 72 px |
| FDR tile | Inter 700 or approved token family | 56 px |
| Legend, source, footer | Inter 400/500 | 48 px |

These are native-canvas minimums from the inspected canonical tokens; fit long copy by editing on-screen labels or splitting into separate beats rather than reducing text below the relevant minimum. Main headings and subheadings must never wrap; supporting body text may wrap within its assigned zone. Do not alter the exact narration to fit graphics. Font role choices are Studio design defaults; canonical token updates require compatibility review. Use tabular numerals, consistent units, decimal precision and aligned numeric columns. Explicitly test fallback glyph coverage (accents, currency, punctuation), kerning, line-height, long names and all weights. Do not distribute standalone font files through chat.

## Editorial and spatial hierarchy

One strong heading, one central question or analytical claim, one dominant visualization and a concise evidence-backed takeaway per beat. Use the approved 12-column grid, 160px safe margins and 40px gutters; align headers, charts, badges, source notes and footer to a consistent baseline. Retain the original brand logo, dark theme and exact FDR palette. Distinguish primary figures (white/cyan), emphasis (gold), positive/negative changes and neutral/missing states using labels and icons as well as color. No unnecessary panels, tiny disclaimers, multiple competing titles, stock illustrations in place of analytical work, or subtitle-only slides. No excessive all-caps body copy. Keep headings short and meaningful, preserve script intent, and keep full narration separate from short visual copy.

Use verified real player portraits and club crests from Plan 1A, preserving aspect ratios and identity. Make graphs and player cards legible in a phone-size 16:9 preview (320x180 and 640x360), on TV, and after video compression. Split dense tables into successive full-board beats if necessary. Keep actual data and its units visible while they are discussed.

## Mandatory single-row headings and structured screen content (revision 2)

- Every main slide heading must occupy exactly one horizontal line, with no line breaks, wrapping, clipping, ellipsis, or horizontal compression. Use the approved display font at the canonical minimum (220px at native 4K). Respect the measured available width after logo, margins and Gameweek badge; these are separate reserved brand/header elements and must never overlap the title.
- Rewrite only the on-screen heading into a shorter, faithful phrase (target 3–6 words, at most 28 characters by default); preserve the user's original heading and narration in the source record. Character count is an editorial aid, not the acceptance test: measure actual glyph width with the loaded font. If it still cannot fit, split the topic into successive scenes with concise one-line headings; never silently shrink below the approved minimum.
- Place one distinct subheading immediately below the heading on its own line, at the canonical 80px minimum, preferably one concise phrase describing the metric, timeframe or comparison. Move any additional context into the content zone rather than stacking titles. Do not repeat the main heading in the subheading.
- Keep heading and subheading left-aligned to the same grid line on normal analytical boards. Preserve the canonical header, title, subtitle, content, action, disclaimer and footer zones. Use consistent vertical rhythm and clear separation; center titles only in approved opening/chapter/outro variants, still on one line.
- In the main content zone, use one dominant data graphic, player identity where relevant, large labelled numbers, short supporting text, and a concise evidence-backed insight. Select the chart form based on the script and data. Do not put narration paragraphs on screen; place short contextual text next to the related visual, with clear reading order and semantic color.
- A player-led analysis may use a left identity block and a larger right analytical board; a fixture matrix, pitch or mathematics explanation may use the full content width. Avoid forced card grids, repeated panels, excessive borders, visual noise and decorative graphics without information value.
- Use a consistent narrative hierarchy: heading (what), subheading (scope), graphic (evidence), context (why), takeaway (decision or insight), and unobtrusive source/time footer. Keep supporting context to a few short lines; split long content into successive full-board beats, not a smaller font or scrolling text. Use motion to direct attention to the current evidence while keeping headings stable during each beat.
- Football Charts reference review supports structured comparisons, form/goal timing, league position and probability displays; it remains design inspiration only. No external figures, model or new runtime dependency enter the locked Plan 1A data path.

### Additional acceptance gates

At native 3840×2160 and scaled draft output, measure loaded-font text geometry: heading must have a single rendered line and fit inside its zone, subheading must remain distinct and single-line, all text/graphics must stay inside assigned zones, and no glyph may clip or overlap. Test short/long titles, wide characters, accented names, currency, numbers, logos, GW badges and dense content. Verify that any editorial shortening preserves meaning and leaves exact narration unchanged. Capture and inspect complete frames plus 320×180 and 640×360 previews for clear hierarchy, legibility and visual appeal. Reject a scene or revise the visual layout when these checks fail. A passing character count alone is insufficient.

## Approved Studio-only brand header and social footer (revision 3)

- Use the exact user-uploaded transparent crowned lion and embedded metallic FPL VORTEX wordmark. Preserve the original PNG pixels, aspect ratio, color and alpha; do not redraw, crop the artwork, recolor, distort, upscale unnecessarily or add separate channel name text. The distinct filename is **FPL_VORTEX_STUDIO_LOGO.png**; intended repository path `video_studio/assets/FPL_VORTEX_STUDIO_LOGO.png`. Do not replace, rename or alter the existing root `1.png` used by Day 1.
- Exact approved upload: 2172 × 724 RGBA, 2,078,267 bytes, SHA-256 `bda4ae61281583668842afb1bc84060f7822a92eed257af283bb45871eda0393`, Git blob SHA-1 `996b460801bbd83492f7881b4a1bb8d60b72f42f`. Saved original in the user's Library folder FPL VORTEX Manual Studio. Binary transfer into the GitHub repository remains pending; do not use the older root asset as if it were this upload.
- Top left: only this logo. Render sharp and prominent, approximately 10–15% taller in visible artwork than the section heading where feasible; use object-fit contain, native proportions and no duplicate wordmark. Reserve adequate width and height. For new Studio layouts only, allow a taller header rail (proposed y=160–430 at 4K), heading y=450–700, subtitle y=715–805, content y=840–1690. These are initial design targets subject to measured glyph and image bounds; existing canonical safe margins, typography minimums, action and footer clearances remain mandatory. No changes to upstream tokens or current production slides. No overlaps or reduction below heading minimum.
- Top right: authentic official Premier League logo (verified approved asset or official brand source, staged locally), and directly beneath it a high-contrast season label in YYYY/YYYY form, e.g. 2026/2027. Resolve season from the validated official season context, never hardcode an example or current calendar year. Keep Gameweek indicator separate if used. No stylized counterfeit league logo.
- Footer: authentic platform marks beside verified handles only; no extra channel-name text. The canonical token file confirms YouTube @FPLVORTEX and X @FPLVORTEXM. Additional platforms require verified channel handles and original approved icon assets; no guessed handles, no generic substitutes. Source/as-of footer stays distinct and unobtrusive.
- On scaled views, preserve image proportions, visual hierarchy, one-line heading and subheading, footer legibility and safe zones. Inspect native 4K, 480p and phone-scale captures. Validate PNG hash and alpha, exact season, authentic logos and handles, image and glyph bounding boxes, no collisions, no duplicate brand text. Do not claim implementation or rendered approval until the Studio-only asset is actually present and tests run.

## Graphical representation registry

| Analysis | Preferred chart | Rules |
| --- | --- | --- |
| Player comparison | horizontal paired bars / dot plot | same metric, units and horizon; zero baseline for bars |
| xPts/xMins and recent form | time-series chart | actual vs projected line styles; no interpolation over missing observations |
| FDR and fixture rotation | ordered heatmap | canonical 1-5 fills; numeric labels, H/A, GW; doubles and blanks explicit |
| Goals, conceded, clean-sheet probabilities | ranked bars / grouped bars | probabilities on consistent 0-100% scale; label model not market odds |
| Transfer flow and price movement | diverging bars, annotated price history | separate inflow/outflow; verified price baseline, timestamp, units |
| Captaincy, ownership and EO | ranked bars / comparison dot plot | distinguish actual selection vs projected exposure, sample and cohort |
| Match/team review | scoreboard, small multiples, form timeline | score/status, GW and observation window |
| Squad and chip strategies | pitch map, transfer waterfall, multi-GW timeline | legal lineups, budget, hits, net gains on comparable horizons |
| Distribution and simulation | histogram, percentile interval, fan chart | use real canonical draws/quantiles only; show uncertainty, assumptions and sample count |
| Model accuracy | forecast-vs-actual scatter, calibration curve, error trend | completed matches only, out-of-sample cutoff, metrics and sample count |
| Mathematics | full-board step-by-step equation | meaningful stages, units and exact intermediate values from approved model |
| League analysis | table, rank progression, finishing-position matrix | only if corresponding approved data exists; no team league xPTS conflated with FPL player xPts |

Charts must accurately represent values and uncertainty; distinguish observed vs forecast; annotate material context and missing values. Avoid 3D distortions, truncated bar baselines, misleading dual axes, unlabelled units, fake trend lines, invented statistics, or animation that changes mathematical meaning. Motion uses Plan 1B's deterministic clock and actual narration cues. Every final state must remain readable and stable.

## Football Charts review — reference only

The Football Charts connector was invoked at the user's request. Its published capabilities (football-charts.com) include team expected league points, form, results, team xG where covered, goal timing, calibrated Dixon-Coles probabilities, season Monte Carlo finishing-position distributions and public forecast calibration. It does not expose player-level FPL data, injury/transfer information, or bookmaker odds through this connector. Its analytical model differs from VORTEX.

Use these chart *concepts* as design inspiration only: league rank versus expectation, goal timing distributions, season finish probability matrices and calibration/reliability plots. Implement only when the relevant official FPL or verified MY-FPL-DATA fields exist. No Football Charts statistics, predictions, API calls or dependencies in the Studio production data path, no paid key, no substitution of its model, and no change to Plan 1A unless explicitly authorized. Attribution for the capability review: Data by football-charts.com.

## Acceptance

- Exact font identity, role, size, fallback coverage, contrast and semantic color checks against canonical tokens; verify actual rendered glyph bounding boxes, wrapping, safe margins, table alignment and legibility. Validate every chart's data/units/scales against the staged edition.
- Inspect actual 4K frame captures, 480p draft and phone-scale views of each graphic family, including transitions, long text, extreme values, missing data and dense charts. Verify actual frame timing and final holds. No claim of elite quality from spec or mockup alone.
- Preserve existing Day 1/2/3, WC-FH, FPL-FDR, XG-DEFCON workflows and all upstream repositories. No new costs or publication.

Implementation status: typography and chart representation requirements only. Font staging, visual components, rendering adapters, scene director, test executions and visual approval are still pending.
