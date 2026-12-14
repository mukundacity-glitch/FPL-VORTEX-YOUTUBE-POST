# PLAN 1D — ANIMATION: Full-screen boards, player cards and narration-synchronized data

Status: user-directed animation requirements recorded; implementation, live bindings and rendered approval pending.
Depends on locked [Plan 1A](PLAN_1A.md), [Plan 1B](PLAN_1B.md), and [Plan 1C](PLAN_1C.md).
Scope: new Manual Studio only. This is the ANIMATION specification. Do not modify current production workflows, upstream repositories, existing root 1.png or previously approved plans.

## Full-screen composition

- Native 3840×2160, 16:9, 30 FPS; use the full available analytical content region inside the safe margins and Plan 1C branding/title/subtitle/footer zones. Do not interpret full screen as permission to hide branding or place text outside safe zones.
- A single dominant board, not a half-page chart with the other half unused. Player-led boards combine the identity block and a larger adjoining analytical board; chart-only, FDR, team, pitch, equation and simulation scenes use the entire content region. Adapt columns and row heights to content; avoid empty panels, duplicate cards, tiny text and decorative borders.
- Retain one-line heading and subheading, canonical fonts/size floors, contrast, exact FDR fill/foreground colors, approved Studio logo and season/social branding. Keep all data readable at actual output resolution and phone-scale preview. The illustrative layout is not approved production artwork.

## Universal player identity and position-specific data

- Every featured player card uses a verified official portrait keyed to the current season player ID/code and club identity. Stage the asset before rendering; no guessed portrait, synthetic person or silently reused wrong-club image. If required imagery is unavailable after approved recovery, block that dependent final scene rather than substitute.
- Only the portrait area has the current club's jersey-primary background. A recognizable, subdued club crest watermark stays clipped strictly inside this image block. An authentic club crest (or an approved, relevant national flag if requested and verified) appears at the top left of the image block; the exact new FPL VORTEX Studio logo appears at its top right. Do not tint the authentic separate crest; retain contrast without recoloring brand marks. No watermark bleed, portrait distortion or duplicate channel-name text. The lower card remains the dark theme.
- Large player name and compact EO%, price (£m) and position (GK/DEF/MID/FWD) labels beneath or alongside the portrait. EO is effective ownership, not selected_by_percent; use a verified, labelled cohort/time scope or display unavailable. Official ownership may separately be labelled OWN%. Do not substitute ownership for EO. Price is official now_cost in tenths of £m, formatted to one decimal.
- Select position-relevant statistics from the same staged official/canonical edition. All featured players have xPts and xMins where verified. GK: saves, CS%, xGA/team expected goals conceded, xPts/xMins; DEF: DEFCON, CS%, xGA/team expected goals conceded, xGI, xPts/xMins; MID: xG, xA, xGI, DEFCON, xPts/xMins; FWD: xG, xA, xGI, relevant DEFCON, xPts/xMins. This is a proposed metric-role mapping, not proof all fields exist. Distinguish observed totals/per-match/per-90 metrics from forecasts; show units and horizon. xGA is expected goals against, not xG+xA; xGI is goal involvement. DEFCON counts and expected points attributable to defensive contributions are distinct. Use exact available definitions, never calculate substitute model outputs or invent missing values.
- Choose metrics that support the script; do not cram all possible statistics into one frame. Prefer short labels and large tabular numeric values, with readable legend/context. Required values must be verified; null/unknown is not zero.

## Mandatory next-five fixture stack

Show five consecutive upcoming GAMEWEEKS starting from the officially determined target GW, capped at GW38. Do not invent post-season fixtures. Use the same ordered columns, dimensions and aligned row baselines across player/team views. Each tile has these rows (centered):

1. `GW 16` — automatically resolved official GW number (example only).
2. `TOT[H]` — opponent short name from official team ID and actual venue; `[A]` away.
3. `2` — selected canonical VORTEX FDR rating, numeric, large, exact approved semantic fill/foreground; do not silently substitute official FPL difficulty for VORTEX FDR. Label attack/defence/overall when the board uses a specific rating.
4. Player mode: `4.1` — verified player xPts for the corresponding fixture; use explicit scope label xPts on tile or shared row legend. Team mode: `1.2|23%` — projected team goals | clean-sheet probability, in this order, one decimal goal mean and whole percent as display rounding. Clearly label this row xG | CS% (projected team goals, not observed shot xG). Probability is a model estimate, not bookmaker odds. No player xPts shown as team league points.

Example numbers, opponent and GW above are formatting examples ONLY, not live predictions. Keep the actual unrounded source values for comparisons and animation endpoints. Each player/team fixture is joined by official player/club, fixture ID, GW and season; home/away and correct side must match. For double GWs show both fixtures with separately paired FDR and per-fixture values (or an explicitly labelled separate GW-total xPts, never duplicated on each fixture). For blank weeks use BLANK and no fictitious rating, with legitimate zero only if canonical coverage confirms it. For pending/unassigned fixtures label TBC, retain null. Near GW38 use the remaining real weeks and expand columns to fill available width. No mixing estimates across editions.

Canonical color tokens: 1 #257D5A / white; 2 #00FF86 / black; 3 #EBEBE4 / black; 4 #FF005A / white; 5 #861D46 / white. Use canonical FDR calculation output, not a color-inferred number; if overall ratings have fractions, preserve underlying value and use only approved category mapping. Main FDR number and xPts/goal-CS row must be large, with no shrink-to-fit below Plan 1C minima.

## Motion and synchronization

- A deterministic timeline driven by the actual rendered Ryan audio and measured word/phrase offsets; keep existing voice en-GB-RyanNeural and approved speech profile. Script exact mode preserves spoken wording; correction mode preserves meaning. Display abbreviations while expanding spoken terms in correction mode or when explicitly approved in exact mode. Do not read formatting markers or pipes literally unless the user requests it.
- Sequence: show identity as player is introduced; reveal price/EO/position when discussed; highlight relevant stats and animate to their verified final values; draw charts and highlight the specific point/series being discussed; reveal the five FDR tiles in the narration's order; leave stable readable final holds. No arbitrary time-driven scene changes independent of speech.
- Motion vocabulary: smooth portrait reveal, numerical count-up, bar growth from true zero baseline, actual/forecast line trace, FDR column reveal and targeted emphasis, transfer swap, pitch movement, full-board equation steps and chart transitions. Use transforms/opacity where appropriate, avoid flicker, excess motion, repeated animations and unrelated highlights. When no trustworthy speech alignment exists, hold rather than invent cue timings; block final if required sync is unresolved.
- Chart semantics and styles inherit Plan 1C (axes, units, equal comparison horizons, no misleading scaling). Football Charts consulted as design reference only; no new analytical source or model. Voiceover Script Writer checked an illustrative 38-word spoken passage with no flagged tokens, estimated 15s at 155 wpm (12–18s range); this is planning evidence, not generated audio or actual Ryan timing. No external voice provider, paid service or automatic narration rewrite introduced.

## Acceptance gates before any final render/upload

1. Verify exact asset identities, alpha, logo placement and clipping, current roster, EO cohort, price, position, metric scope, fixture joins, FDR source, actual/forecast distinction, and five-week coverage including double/blank/TBC/GW38.
2. Native 4K and draft rendered geometry: no half-screen wasted region, no unnecessary blank area, title/subtitle single line, complete visible large four-row fixture stacks, no overflow, collisions or cutoffs, responsive scaling and consistent alignment; inspect actual frames at phone-scale. Layout should use remaining space for fewer valid fixtures rather than invent data.
3. Verify final chart/number endpoints against unrounded canonical values, FDR exact color and readable contrast; confirm position-specific metrics never mislabel data.
4. Test deterministic seek/rewind, first/last frames, cue alignment, scene boundaries, stable holds, missing assets and ambiguous or absent metrics. Validate actual Ryan audio, complete decode, resolution/FPS, audio levels, no dropped/corrupted frames and visual timing. No quality claims from a static mockup or duration estimate.
5. No changes to the existing six workflows, their credentials/schedules, existing root branding or other repos. No public upload or new paid services.

Implementation status: specification only; player-card renderer, verified asset staging (including new Studio logo binary), fixture bindings, chart/motion adapters, actual voice timing and 4K tests remain pending. No production video created.
