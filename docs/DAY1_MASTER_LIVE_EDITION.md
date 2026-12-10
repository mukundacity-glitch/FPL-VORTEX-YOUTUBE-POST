# Day 1: MY-FPL-DATA shared forecast cutover

Production Day 1 remains at the restored #314 baseline. This draft branch does not change workflows, publish, upload, or store private forecast data. It does not activate the draft edition for production.

The shared transport reads one explicit run of MY-FPL-DATA's approved live forecast workflow on main, verifies its immutable commit, artifact SHA-256, run attempt and inner receipt, and never forwards the GitHub credential to artifact storage. Use the same run ID and engine commit across consumers; do not independently calculate new editions for each episode. This transport is presentation-independent.

Day 1's preparation step reconciles the edition against the episode's official season, deadline, roster and remaining fixture schedule. It prepares the Brief and Value Board from the same edition. It passes through the canonical squad, XI, ordered bench, captain and vice-captain; the existing board can bypass its local optimizer on this path. The shared squad is generic, not the manager's squad.

Remaining before cutover: verify the runner credential can read private Actions artifacts, bind the prepared inputs into all active Day 1 notebook and render consumers in place of the local forecast model, account for unsupported personal decision data, and inspect a complete no-upload draft MP4. After Day 1 is verified, separately test Day 2, Day 3 and FPL-FDR against the same edition without sharing layouts or publishing code.
