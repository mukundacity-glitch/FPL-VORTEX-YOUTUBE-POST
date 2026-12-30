# VORTEX FDR research and revised design — 4 December 2026

## Findings from the supplied references

These are qualitative critiques of the supplied images, not tests of their creator's model.

| Point | Assessment | VORTEX response |
|---|---|---|
| 1 Low contrast | Valid in the greyed-out favourable-run sheet and grey cup labels. De-emphasis has gone too far. | Bright text on dark cells; measured contrast pairs. |
| 2 Green-only | Not inherently wrong: the simple sheet deliberately highlights favourable runs. It is incomplete as an all-difficulty view. | Keep a complete numerical 1–5 scale. Do not infer a neutral rating from absent green. |
| 3 Missing FDR number | Useful improvement, although not mandatory for a ticker. Exact probability matters more than ordinal precision. | Opponent/venue and numeric FDR; probabilities in rolling view. |
| 4 Case-only venue | Valid accessibility and scanning weakness. | Explicit [H]/[A]; consistent uppercase club codes. |
| 5 Ambiguous dark cells | Valid. Cup participation, blank, unknown date and missing data are different states. | BLANK stripes; TBC unassigned; named competition annotations; unknown marked ?. |
| 6 No context/legend | Partly wrong: the recovery reference has dates, current marker and a recovery legend. Several other sheets lack context. | Shared title, range, timestamp, coverage and footer legend on every export. |
| 7 Too small | Valid for a full 38-week table viewed on a phone. 16:9 alone cannot solve information density. | Native 3840×2160 season master plus four readable 1920×1080 season panels; rolling/schedule images 1920×1080, club pagination when needed. No font shrinking. |
| 8 Red/green | Valid when colour alone carries meaning. Red itself is not prohibited. | Hard red/white, numeric labels, explicit text states and outlines; no green-versus-red dependency. |
| 9 Played/upcoming | Valid. Current/deadline and live/unfinished are not equivalent. | Current unfinished GW outline; past dotted edge, actual FT score separate from pre-GW forecast. |
| 10 Avg/sorting/logos | Avg and sorting improve comparison; logos are useful scan aids, not proof of quality. | Season Avg uses remaining fixtures; fixture count makes blanks/doubles visible. Club badges + names; missing badge falls back to name. |
| 11 Numeric rest | Valid, but kickoff gaps are not recovery time and PL-only gaps overstate rest around cup matches. | Fractional kickoff-to-kickoff days with explicit coverage; <3d congestion flag, not a rotation probability. |
| 12 Doubles/blanks | Valid. | Stacked fixtures with each projection and CS probability, Σ goals; explicit blank/TBC. |
| 13 Design family | Valid goal, subjective critique. | One logo/header/footer/palette/type system across all three views. |

## Public research

- Official FPL ticker: https://fantasy.premierleague.com/fixtures/fdr — establishes club/GW grid, venue and five-band key.
- Official FDR explanation: https://www.premierleague.com/news/68553 — incorporates home/away form; no evidence justifying treating it as a calibrated goal probability.
- Fantasy Football Scout ticker: https://www.fantasyfootballscout.co.uk/fpl/ticker/ — offers difficulty, clean sheets, projected goals, sorting, rotation and editable horizons. We use these functional ideas, not its visual assets or layout details.
- FFS Season Ticker guide: https://www.fantasyfootballscout.co.uk/how-to-use-the-season-ticker-feature-in-members-area — attack/defence and sorting are established planning patterns. Case-only venue is an existing convention we improve with explicit text.
- WCAG colour: https://www.w3.org/WAI/WCAG22/Understanding/use-of-color — meaning must survive without hue.
- WCAG contrast: https://www.w3.org/WAI/WCAG21/Understanding/contrast-minimum — 4.5:1 normal text, 3:1 large text; raster output still needs visual downsample review.
- X's own 16:9 example: https://blog.x.com/en/business/x-expands-aspect-ratio-support-for-ad-creatives-replacement — lists 1920×1080 for ads. This supports a conventional canvas, not a guarantee of organic-post legibility, ranking or engagement.
- Official 2026/27 transfer rules: https://www.premierleague.com/en/news/4680722/fpl-is-live-pick-your-202627-squad-now — up to five banked free transfers. The eight-week view is a planning horizon, not a season-invariant rules engine.

Additional gaps: per-fixture versus per-GW denominators; doubles overweighting simple averages; blanks disappearing from averages; an odds retrieval time being mislabelled as bookmaker update time; mixing actual outcomes into historical forecasts; league points confused with FPL player points; future fixture certainty; injuries applied indefinitely; club rest confused with international duty; false precision in far-future forecasts; stale inputs that look fresh; ordinal scales drifting across seasons; screenshots hiding keyboard/touch interaction; publish failures leaving mixed-generation files.

## Assumptions and questions

1. Update the existing FPL-FDR implementation, not other video/publishing workflows.
2. The opening instruction overrides the later example: FPL-FDR/2026, FPL-FDR/2027, calendar year in America/New_York; direct files overwritten by stable names.
3. Only three presentation sheets. Excel also retains Fixture data, Calendar and Backtest as audit tabs; these support traceability, not extra image products.
4. Rolling starts at the first officially unfinished GW, includes a live GW, truncates at season end, and is empty when every event is finished.
5. Full-season ranking uses unfinished fixtures. Past ratings remain reconstructed pre-GW predictions; actual scores come only from official finished fixtures.
6. Overall retains the mean of integer attack/defence bands, so half-steps are possible on the 1–5 scale. Do not round probabilities to make a prettier label.
7. A complete all-competition provider has not been identified. Supplemental fixtures, breaks and coverage need a maintained feed through FPL_FDR_SCHEDULE_URL. Current output states PL-only instead of inventing cup games.
8. Championship matches are not automatically part of a Premier League club's league schedule. A verified external event can annotate a relevant club; we do not add unrelated Championship games to every club's row.
9. International annotations apply only to mapped affected clubs. They do not reset an entire club's rest or establish player return/travel risk without player-level data.
10. No automatic X posting. No target-rank guarantee.

## Design spec

Typography: Arial/sans-serif, tabular numerals, 18px primary table text, 16px headings, 13–14px annotations. One type system; no adaptive shrinking. Contrast tested on normal text, hard cells, metadata and event labels. Logo artwork remains existing approved VORTEX and EPL assets.

Palette: midnight #100d20, panel #191629, black fixture #000000, text #f6f5fa, hard red #ab173d with white, cyan #70e0ee, violet #a64dff. Gradients are controls only; table values remain flat and high contrast. Cyan/amber top edges have direction explained in the tooltip/legend. Competition fills: Europe #342262; FA Cup #14394d; League Cup #42331a; Championship #29374a; international #243e38; break #33313d. A competition fill never represents FDR.

- Season: all official events (currently 38); one fixture cell per week; opponent[venue] over FDR, FT score below for played fixtures. One remaining Avg FDR column with fixture count. 3840×2160 16:9 master for zoom/download; 1920×1080 10-GW panels retain the same body font and provide practical X companions. The full-season master is not claimed readable at phone feed width.
- Rolling: next eight unfinished/event GWs, 1920×1080; sticky 200px club column, grouped FDR/Proj Goals/CS Odds columns; end columns Avg FDR, total goals, average per-fixture CS. 84px minimum fixture label, 53px numeric columns. Source bookmaker timestamp shown only if actually used; otherwise odds unavailable/model-only.
- Schedule: same eight GWs, one block per GW containing opponent/venue/FDR, UTC match time, numerical interval, coverage and verified competition annotations. Auto club pagination if rows overflow. No fake cup slots or inferred international breaks from long PL gaps.
- HTML: VORTEX overall / attack / defence / official toggles; club filter; metric sorting; horizontally scrollable table, sticky club names, keyboard focus and tap dialog. Static HTML progressively enhances, so there is no upstream browser loading state; generator failures preserve last published output. Empty season/filter states are explicit. Reduced motion respected.

## Backtest interpretation

The initial all-completed-fixture reconstructed replay (130 fixtures, GW1–13) is retained in INITIAL_BACKTEST.json/md. Every live refresh reruns the same rolling-origin evaluation using currently completed official fixtures. Actual archived pre-deadline predictions are scored separately from reconstructions. Current result: calibrated candidate is not demonstrated better, so baseline retained. No numerical claim of improvement.

The report includes MAE/RMSE, CS Brier/log loss, reliability bins/curve, home/away residual means, attack/defence correlations with goals and league points, expected-v-actual league points Spearman, and paired GW-block bootstrap intervals. FPL player-points scored/conceded cannot be substituted with league points: a historical player-level points aggregation joined by fixture is still required. Historical odds/news/lineups are unavailable for an odds/availability before-after experiment. Source xG may be revised retrospectively, another limitation of replay.

A less-than-three-day flag is schedule information, not a fitted goal penalty. Do not add a congestion coefficient without timestamped all-competition history and out-of-sample validation. The current evidence does not support an aggressive manager-change reset, a press-conference scraper or a rank claim.

## Complete Analytics interactive refresh — 30 Dec 2026

Owner-supplied transparent 600×200 FPL VORTEX lion logo (SHA-256
`0d11f13e3f3c08aa967897d673dabaf5abf45e2fca19e9f75775f407d674464e`).
The shared offline HTML header uses the approved emerald/cyan/plum colour
family and compact brand taglines. All nineteen report tabs remain available;
wide displays present one row of labelled buttons, portrait displays use a
one-row accessible report selector with previous/next controls. The full FDR
table defaults to the first unfinished gameweek and six displayed weeks, with
independent inclusive From/To selectors; all historic and future data stays
in the document and the existing **remaining-fixture average** is unchanged.
Dense selections reflow into per-club cards rather than introducing horizontal
or nested vertical scrolling. The entire document remains naturally scrollable
where the content cannot fit a small physical display without unreadable type.

Legend sits beside controls, model notes below the table, and compact social
handles below notes. Standard, market and swing table headers have keyboard-
accessible grey direction indicators; fixture swing HTML hides past weeks and
shows the existing verified club badges next to ranked transfer targets.
Image-only report tabs retain their original approved PNGs, captions and
sharing; no fabricated interactive metrics are extracted from raster images.

Scope is presentation only. Canonical model, fixture ratings, ranking and
probability maths, official data joins, original fixed-aspect PNG capturers,
Excel, file inventory, Drive replacement, credentials and every workflow
remain unchanged. Local representative 20-club/38-GW browser tests checked
all nineteen tabs at 1440×900 and 390×844, four FDR modes, range selection,
sorting, long windows, blank/double fixtures and no horizontal overflow.
