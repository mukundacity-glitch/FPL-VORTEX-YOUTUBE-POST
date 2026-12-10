# Day 1: MY-FPL-DATA shared forecast cutover

Production Day 1 remains at the restored #314 baseline. This draft branch does not change workflows, publish, upload, or store private forecast data. It does not activate the draft edition for production.

The shared transport reads one explicit run of MY-FPL-DATA's approved live forecast workflow on main, verifies its immutable commit, artifact SHA-256, run attempt and inner receipt, and never forwards the GitHub credential to artifact storage. Use the same run ID and engine commit across consumers; do not independently calculate new editions for each episode. This transport is presentation-independent.

Day 1's preparation step reconciles the edition against the episode's official season, deadline, roster and remaining fixture schedule. It prepares the Brief and Value Board from the same edition. It passes through the canonical squad, XI, ordered bench, captain and vice-captain; the existing board can bypass its local optimizer on this path. The shared squad is generic, not the manager's squad.

Remaining before cutover: verify the runner credential can read private Actions artifacts, bind the prepared inputs into all active Day 1 notebook and render consumers in place of the local forecast model, account for unsupported personal decision data, and inspect a complete no-upload draft MP4. After Day 1 is verified, separately test Day 2, Day 3 and FPL-FDR against the same edition without sharing layouts or publishing code.

The Scene 05 renderer now accepts the prepared edition on its isolated validation path. The board records the edition checksum and producer revision and uses the shared weekly xPts, xMins, XI, captain, vice and bench without calling the local optimizer. The narrator labels the result as a model squad rather than a transfer plan for the viewer's own team. The production runner does not yet pass the argument; no production fallback policy was changed by this checkpoint.

An isolated replay of producer run 48466768697, reconciled against the official FPL roster and fixtures, built a board of 11 starters and four ordered substitutes with five projected gameweeks. This does not validate personalized recommendations or the full video.

The draft workflow now takes the recorded MY-FPL-DATA run ID and engine SHA.
It retrieves the verified archive before the renderer receives any inputs;
only this retrieval step can read FPL_DATA_READ_TOKEN. It compares the
edition to the official notebook snapshot, bypasses the old forecast blocks
while retaining their original presentation utilities and official-result
review, and supplies the same prepared edition to Scene 05. No personal
forward lineup or sale recommendation is manufactured from public past picks.
No new episode outputs or upload receipts are copied to Drive; the existing
private upload journal is retained for production deduplication.

The draft branch allows only render-only verification, not upload. Verify
that the GitHub credential has Actions read on the private master and run
the complete five-scene output check before any main-branch cutover. No
branch preview is uploaded to YouTube or retained as a public artifact.
