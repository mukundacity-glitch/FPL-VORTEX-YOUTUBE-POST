# Stages 5 and 12 — isolated distribution and ensemble research

The production path is unchanged. This branch introduces independent and shared gamma-Poisson alternatives to the incumbent independent Poisson score matrix, with explicit bounded-tail checks, coherent joint summaries, earlier-fold-only ensemble weighting and clean-sheet calibration, and seeded score simulation. The shared gamma produces positive score covariance; marginal negative-binomial dispersion is not inferred from an unobserved goalkeeper or tactic feature.

The original 130-fixture reconstructed sample was independently evaluated with fixed dispersions 10 and 4. The incumbent had the lowest joint score log loss. Slightly better clean-sheet log loss alone does not qualify a candidate; see the aggregate Stage 5 evidence JSON. This is development, not independent validation. Full branch-run evaluation and calibrated simulation coverage remain open.

Stage 12 does not imply player-level correlated minutes or full-squad decision simulation. Those require separate evidence and are outside production scope.
