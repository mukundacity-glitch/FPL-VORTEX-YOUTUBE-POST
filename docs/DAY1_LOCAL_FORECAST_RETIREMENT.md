# Day 1 local forecast retirement

The standard manual Day 1 workflow no longer clones an independent FPL Core source, executes the original mixed calculation/rendering notebook, or invokes the local Value Board optimizer. After master refresh and official readiness, it validates the master observations, graphics, fonts and voice, then performs a fail-closed master release check.

The existing boundary route is a facts-only, no-upload render for season opening/closing or blank schedules; it does not calculate player predictions. Other days, the master repository, and publishing scripts have not been changed.

The mixed source `1_final_day1.py` remains temporarily for renderer extraction and offline regression tests. Its old mathematics is no longer invoked by the standard production workflow. The former workflow is preserved as an inert text fixture strictly for historical contract regression, not as an Actions workflow. Do not use either legacy calculation path in the replacement renderer.

Production is intentionally not ready until the new FPL DATA payload is admitted and all Day 1 renderers consume it, with a complete render and private upload verified. No model fallback or release flag override is introduced. The existing private-upload and media QA contracts remain reference requirements for the replacement pipeline.

The old standalone Value Board forecasting, optimizer, local squad-selection and pick configuration files are deleted. The preserved renderer now requires a master edition argument, with no local model import or fallback. Display aggregation and reconciliation of supplied master numbers are not independent prediction or optimization.
