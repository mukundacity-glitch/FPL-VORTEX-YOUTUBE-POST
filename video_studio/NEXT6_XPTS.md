# Slide 7 — NEXT6_XPTS

Eight-report order: Team Statistics, xG, DEFCON, Game State, Opponent Exploit, Ownership, NEXT6_XPTS, Chip Strategy. This adds a standalone callable data adapter and layout contract, not a finished video scene or an activated workflow.

Run from the repository root after staging an independent current forecast:
`python -m video_studio.next6_xpts --snapshot PATH --output next6-xpts.json`

Read only the verified local snapshot and original copied VORTEX forecast. Dynamic next six GWs capped at 38. If a fixture is unresolved, use only the common verified prefix, label the actual horizon and never present unknown data as zero. Rank all players by unrounded total xPts, equivalent to AVG over the same horizon. Ties by total xMins then ID. All ranks retained; first 12 for landscape. Each row carries official portrait lookup identity (player and club codes), name, club, position, price, status, AVG xPts, total xMins and per-GW fixture slots. Each fixture stacks opponent[H/A], position-specific FDR and xPts; double/multiple fixtures retain individual values; confirmed blanks zero only. The renderer must use actual player portraits, locked Studio header/footer and readable 3840x2160 layout. No photo generation or renderer implemented here.

FDR uses the original FPL-FDR decimal half-down display rounding and exact approved-template bands: green #47df81 through 2.6, cyan #61d9f1 through 3.5, grey #d8dee9 through 4.0, red #da265c above. This avoids the integer rounding and alternate five-color palette currently used by the notebook's new Slide 7. User explicitly requested not to edit the notebook or its permissions this turn; leave that difference documented, not silently changed. No live values copied from the example.

Validation: 9 focused synthetic tests and 8 existing snapshot/storyboard regression tests passed locally. Exact tested module and test Git blobs verified. Live forecast execution, actual portrait asset staging, landscape rendering and final eight-scene video integration remain unverified or pending. Existing workflows, other reports, root assets, MY-FPL-DATA and notebook unchanged.
