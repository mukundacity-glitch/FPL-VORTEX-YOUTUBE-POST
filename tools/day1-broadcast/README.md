# FPL VORTEX Day 1 broadcast treatment

The Day 1 GitHub workflow installs the renderer, then runs the existing scene
pipeline. Assembly builds a new rail manifest from the freshly rendered clips,
the verified review and planning gameweeks, and the original channel logo.
The animation, narration and analytical panels come from the native scene
exports. A stale or provisional review blocks the premium master.

For local Studio playback, place the actual episode source exports in
`public/scene-1.mp4` through `public/scene-5.mp4` when all five are produced. Place a generated manifest
from the same episode in `public/scenes.json`. The Studio timeline uses 30 fps,
so a Studio-only manifest should use frame counts measured at 30 fps. The
production assembler calculates frame counts at its configured output fps.

Run `npm ci` and `npm run studio` and select **Day1Broadcast**. Use
`npx remotion render index.jsx Day1Broadcast FPL_VORTEX_Day1.mp4` for a local
export. **BroadcastRails** previews the shared framing. Geometry defaults are
presentation settings in `vortex/day1_broadcast.py`.

## Scene 05 — master-only Value Board

The independent forecast and squad optimizer have been deleted. The existing
pitch design, animation, image assets and Ryan narration remain. The renderer
requires an explicitly admitted FPL DATA edition via its Python integration
entry point. It uses the master squad, captain, vice, bench order, expected
points and minutes, and weekly decisions. It does not fetch or calculate a
second forecast. The standalone legacy command is disabled.

Standard Day 1 production is held until the live forecast release and full
render handoff are verified. The historical notebook remains for offline
renderer tests, not as an active workflow or prediction fallback.

The cleanup routine removes only the temporary
`tools/day1-broadcast/public/value-assets` cache between runs.
