# Stage 3 — Locked forecast hero card

Approved design requirements for the rebuild.

- Forecast scenes only: true 3840×2160, premium original FPL Vortex graphics, left player hero card (38% of content width), right forecast bars and concise large analytical text (62%). Original logo top right; preserve original footer and brand assets.
- Reuse existing player card and forecast bar renderer where available; use canonical MY-FPL-DATA fonts, design tokens and FDR palette. No copied third-party graphics.
- Player card: portrait, name, club, position, price, next five gameweeks of FDR with opponent, H/A and canonical difficulty colors. Resolve target GW dynamically; show blanks explicitly and both fixtures in doubles without extending the five-GW window.
- Forecast panel: expected points, expected minutes, start probability, haul probability, numeric values with units and explicit horizon; use metric-specific scales, no misleading cross-unit comparisons. Show concise evidence-backed verdict. Animate in sync with narration. Large readable text, no clipping.
- All statistical inputs, fixtures, player data and forecasts exclusively from MY-FPL-DATA hub and approved Vortex Math V6; no direct external data source in the forecast card, no fabricated values, no stale fallback. Preserve provenance, checksum, completeness and eight-hour freshness gate; fail closed if required inputs are absent. Do not change hub or math implementation.
- Work only on day2-rebuild; do not merge or modify production workflows, schedules, secrets, publishing, Day 1 or Day 3. Verify actual 4K frames and data bindings before release.

Keep the approved player-card animation and script style. For final narration retain the original repository Ryan voice, delivery settings, and voice-first mix. Do not use the private sample voice as a fallback. Forecast and production integration still require validation and release authorization.

## Historical charts and asset requirements

- Show up to the last five completed appearances per player in historical charts. Count each played fixture in a Double Gameweek separately; skip blanks and zero-minute fixtures. Never split a weekly xG or DEFCON total across matches by guessing. Keep the full eligible, time-valid MY-FPL-DATA history intact for approved V6 calculations; the five-match limit only affects presentation. Distinguish observed values from historical model estimates; never present retrospective estimates as pre-deadline forecasts.
- Separate future next-GW and next-five-GW projections and FDR tables from historical charts. Derive horizons dynamically; handle blanks and doubles.
- Reuse the user's XG FPL chart designs and animation components once the exact repository is identified; all numerical inputs remain exclusively from MY-FPL-DATA. No external forecast provider.
- Use original player portraits and team crests matched by canonical player/team IDs on player cards and relevant charts; preserve aspect ratios and use approved assets. Missing assets must not be replaced with an incorrect identity.
- Animate historical bars chronologically and highlight relevant values in sync with narration; animate future projections separately. Validate readability and actual rendered frames.
