# PLAN 1C — VORTEX MANUAL STUDIO: Elite Typography, Editorial Hierarchy and Data Visualization

Status: requirements recorded under user instruction; implementation and visual acceptance pending.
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

These are native-canvas minimums from the inspected canonical tokens; fit long copy by editing on-screen labels, wrapping or splitting into separate beats rather than reducing text below the relevant minimum. Do not alter the exact narration to fit graphics. Font role choices are Studio design defaults; canonical token updates require compatibility review. Use tabular numerals, consistent units, decimal precision and aligned numeric columns. Explicitly test fallback glyph coverage (accents, currency, punctuation), kerning, line-height, long names and all weights. Do not distribute standalone font files through chat.

## Editorial and spatial hierarchy

One strong heading, one central question or analytical claim, one dominant visualization and a concise evidence-backed takeaway per beat. Use the approved 12-column grid, 160px safe margins and 40px gutters; align headers, charts, badges, source notes and footer to a consistent baseline. Retain the original brand logo, dark theme and exact FDR palette. Distinguish primary figures (white/cyan), emphasis (gold), positive/negative changes and neutral/missing states using labels and icons as well as color. No unnecessary panels, tiny disclaimers, multiple competing titles, stock illustrations in place of analytical work, or subtitle-only slides. No excessive all-caps body copy. Keep headings short and meaningful, preserve script intent, and keep full narration separate from short visual copy.

Use verified real player portraits and club crests from Plan 1A, preserving aspect ratios and identity. Make graphs and player cards legible in a phone-size 16:9 preview (320x180 and 640x360), on TV, and after video compression. Split dense tables into successive full-board beats if necessary. Keep actual data and its units visible while they are discussed.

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
