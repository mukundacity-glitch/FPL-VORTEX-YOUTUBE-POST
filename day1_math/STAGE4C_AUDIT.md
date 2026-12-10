# Stage 4C checkpoint: independent analytical live forecast

Stage 4B historical normalization verified by user: 82 files; 679 players; 140 settled and 240 remaining fixtures; 910 team-side historical observations after excluding 65 red-card matches; 5,573 player match and role rows; 9,267 GW and DEFCON rows. The Stage 4B unit-test output was not supplied.

New local CLI calls Stage 4B fresh capture and the original local notebook-derived analytical forecast. No archived predictions, provider checkout, production workflow or renderer. A separate low_direct_prior challenger preserves the original calculations except direct team prior blending: 100% at zero eligible games, falling linearly to 5% after 10. This is NOT total historical influence: original opponent adjustments and league baselines retain indirect previous-season dependence. Original model and pinned source manifest remain untouched. Existing player features use current-season observations. No 45/25/25/5 recency buckets implemented; those remain research hypotheses.

Validate fixture identities, finite required metrics, probability/FDR bounds and weekly coverage. Unassigned or unscheduled fixtures remain pending, not zero predictions; confirmed blanks have zero. Analytical expectations only, no simulation/decision optimizer or accuracy claim. Seven new tests supplied, expected total 67. Runtime tests and real forecasts not executed in this environment. Stage 5 accuracy comparison required before any promotion.

Run:
```bash
python -B -m unittest discover -s day1_math/tests -v
python -B -m day1_math.stage4c --history-cache /tmp/day1-history --output /tmp/day1-forecasts --model original
python -B -m day1_math.stage4c --history-cache /tmp/day1-history --output /tmp/day1-forecasts --model low_direct_prior
```
Both runs are research only; separate fresh captures mean they are not a matched historical accuracy comparison.
