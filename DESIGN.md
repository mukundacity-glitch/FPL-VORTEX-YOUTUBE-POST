# FPL VORTEX — The Gameweek Brief

Scope: the Day 1 opening and its responsive inspection page. The existing
V6.0 player-card component and other days keep their established visual identity.

Audience: FPL managers reviewing a result before making the next decision.
The opening should identify the programme, set expectations and reach the
presenter’s actual review as soon as the spoken agenda finishes.

## Runtime tokens

`vortex/day1_brief.html` owns the CSS variables used by this opening:

| Token | Value | Purpose |
| --- | --- | --- |
| night | #09162a | Midnight navy broadcast background |
| black | #07070d | Review background |
| panel | #132a40 | Agenda surface |
| line | #39566a | Restrained separators |
| cyan | #91d9de | Active agenda / navigation |
| white | #f6f5fa | Primary copy |
| muted | #c1d5d8 | Secondary copy |
| green | #a7e9b8 | Positive signals only |
| amber | #f1c487 | Source status / caution |

The opening embeds Barlow Condensed for titles and numbers and Inter for
body text. Source stamps keep their monospace face. Use warm gold (#f4ce81)
for the active underline and the latest settled return. Negative returns
retain a minus sign and use rose even when they are the latest result.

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

## Day 1 episode presentation

The broadcast framing in `tools/day1-broadcast` uses a 1920×1080 design grid.
The 121 px header uses a navy centre, plum ends and a thin gold rule.
Keep both original logos and the full social footer artwork. The safe content
window begins at y=137 and ends at y=920. Frame the player and six-match
chart together. Keep the total visible while bars settle, then introduce the
best return. When no portrait is supplied, show the player's Gameweek points.

## Day 1 Scene 05 — Value Board

The supplied Value Board reference sets the 16:9 layout. Navy and plum rails
frame the deep green pitch. Four position rows show the complete 2–5–5–3
squad. Each card has the official player portrait, club crest, common FPL name,
price and next-gameweek expected points. The original channel logo sits at the
upper left, the gameweek and model budget sit in the centre, and social handles
run along the bottom.

`tools/day1-broadcast/ValueBoard.jsx` and `value-board.css` own the composition.
The same verified roster, price and projections feed the graphics and Ryan
narration. A short stagger introduces the four rows, with a steady border
highlight on the pick being discussed. Five-gameweek plans remain in the
episode data and inform the recommendations.
