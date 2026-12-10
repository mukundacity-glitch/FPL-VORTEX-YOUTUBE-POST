# FPL VORTEX master broadcast design

## Brand and delivery

The [approved slide](tools/day1-broadcast/design-system/approved-reference.png)
sets the layout, purple lighting and metallic gold frame. Use the exact supplied
transparent VORTEX, Premier League and social banner images in
`tools/day1-broadcast/public/brand`. Preserve their colors and proportions.
Keep the title, day, scene, gameweek and season as editable data. The approved
social artwork provides all four handles. The renderer positions the artwork
through its transparent margins.

[The shared tokens](tools/day1-broadcast/design-system/tokens.json) define the
layout, fonts, typography scale, palettes, metric colors and motion guidance.
The 16:9 master is 7680×4320. Use the 1920×1080 coordinate grid and draw directly
at the target pixel size. The source logos and social artwork retain their
original raster resolution when placed on an 8K canvas.

## Theme selection

Only the analytical body background changes with the theme. Use Royal Vortex
as the default, then choose by subject.

| Theme | Primary | Secondary | Accent | Use |
| --- | --- | --- | --- | --- |
| Royal Vortex | #10051E | #390B60 | #D946EF | Signature default |
| Midnight Gold | #08090D | #282011 | #F4C542 | Captaincy and premium picks |
| Sapphire Elite | #050D20 | #102C59 | #38BDF8 | Mathematics and predictions |
| Emerald Arena | #031510 | #064332 | #34D399 | Transfers and fixtures |
| Crimson Inferno | #190509 | #480D1D | #FB7185 | Risk and sell decisions |
| Graphite Titanium | #090B10 | #282F3C | #BFC9D9 | Tables and comparisons |
| Deep Ocean | #03131C | #07394D | #22D3EE | Expected points and probability |
| Imperial Burgundy | #170711 | #42152E | #E9B86B | Wildcard and Free Hit |
| Electric Indigo | #090822 | #252066 | #818CF8 | Differentials and projections |
| Bronze Dynasty | #130D08 | #3D2715 | #FBBF77 | Gameweek reviews and highlights |

The suggested mix is 40% Royal Vortex, 15% Sapphire Elite, 10% each
Midnight Gold, Graphite Titanium and Emerald Arena, and 15% other themes.
Use the mix as editorial guidance.

## Typography and analytical graphics

Use Barlow Condensed Bold and ExtraBold for display text, Inter for body copy
and tabular numbers, and STIX Two Math for formulas. At 1080p, target a 52 px
title, 38 px player name, 30 px body text and table data, and 20 px source text.
Multiply by four for the 8K equivalents. Target 4.5:1 contrast for normal text
and 7:1 for essential analytical content.

Keep the central area restrained. Align numeric table columns and retain
source labels and established FDR colors. Distinguish observed results from
projections, and display missing data as missing. Use accurate axes and show
uncertainty where available. Pair semantic colors with words or numerical cues.

For math demonstrations, reveal the confirmed inputs, formula, substitution,
intermediate results and decision in order. Time data reveals with narration.
Keep the header and footer stable and prioritize the calculation over
decorative motion. Maintain the existing narration and publishing settings
when implementing graphics changes.

## Day 1 opening and inspection page

Scope: the Day 1 opening and its responsive inspection page. The existing
V6.0 player-card component and other days keep their established visual identity.

Audience: FPL managers reviewing a result before making the next decision.
The opening should identify the programme, set expectations and reach the
presenter’s actual review as soon as the spoken agenda finishes.

## Runtime tokens

`vortex/day1_brief.html` owns the CSS variables used by this opening:

| Token | Value | Purpose |
| --- | --- | --- |
| night | #100d20 | Midnight purple broadcast background |
| black | #07070d | Review background |
| panel | #191629 | Agenda surface |
| line | #343044 | Restrained separators |
| cyan | #70e0ee | Active agenda / navigation |
| white | #f6f5fa | Primary copy |
| muted | #bbb6cb | Secondary copy |
| green | #a7e9b8 | Positive signals only |
| amber | #f1c487 | Source status / caution |

Display: Arial Narrow / Liberation Sans Narrow, deliberately condensed programme
title. Body: Open Sans / Arial. Utility: monospace for Gameweeks and source stamps.
No remotely hosted font is required to render a valid episode.

## Composition and behaviour

One wide review card above four compact agenda cards ties the episode to its
central purpose. Cyan indicates the topic being spoken, not a prediction.
The source stamp remains distinct from the generation time. Each datum retains
its original endpoint timestamp; source-less fields cannot say verified.

Motion is deterministic, driven by measured Ryan word boundaries. The final
transition reveals the actual current review HTML at its first frame. The existing
renderer captures caption boundaries and transition frames as well as entrances.
No second opening video is prepended. Reduced motion disables interactive playback
and takes the viewer directly to the review. Keyboard users can activate agenda
buttons and reach the review; all statuses include text.

## Day 1 Scene 05 — Value Board

The shared frame surrounds a restrained pitch. Four position rows show the complete 2–5–5–3
squad. Each card has the official player portrait, club crest, common FPL name,
price and next-gameweek expected points where available. The budget and
projection totals sit inside the analytical body below the shared header.

`tools/day1-broadcast/ValueBoard.jsx` and `value-board.css` own the composition.
The same verified roster, price and projections feed the graphics and Ryan
narration. A short stagger introduces the four rows, with a steady border
highlight on the pick being discussed. Five-gameweek plans remain in the
episode data and inform the recommendations.
