# FPL-FDR model registry

| Model | Identity | Production status |
|---|---|---|
| Incumbent | AGENT `models/day3_fixture_forecast.py` commit `31e088378736a0f622eb51e7da6b3e2ab18ba55b`, SHA-256 `570481e1ec07d5c7c346b905fd58dac9d8f634db319c4bd000ef8a1fded11eef` | Preserved; selected in verified artifact. |
| Challenger | Existing `strength.py`, `probabilities.py`, calibration/backtest config, model version vortex-fdr-1.0.0 | Preserved; not promoted. |
| Paired forecast configuration | Fingerprint `ea5d930881c9f7e19ff5831a5a40fa4a9e560b761d9f0bdd9b6f51056b7eb2d0` in baseline artifact | 0 scored fixtures in each horizon; forward gate false. |

Stage 1 adds no mathematics, coefficients, tuning, ensemble, player decision model or promotion change. Model code is inventoried as bytes without executing untrusted candidates. Other repositories’ xPTS/lineup outputs remain research references, not substitutes for validation.

Stage 2 preserves both mathematical models and all selection thresholds. A hashed incumbent reference (130 fixtures / 520 values) is in `fpl_fdr/tests/fixtures/incumbent_reference.json`; its canonical reference SHA is `e8a25dc82fd0e24cdfcf4507a3a8e9ddacdf6ceacbc5398ce9f89f7e4d86ca45`. Two fresh local replay workspaces produced maximum absolute difference 0.0. Fixed verification tolerances are abs=1e-12, rel=1e-12. This is reproduction of reconstructed outputs, not certification of historical data availability.


## Stage 3

Stage 3 preserves the existing model fingerprint, incumbent URL/commit/SHA, coefficients, calibration and promotion thresholds. It strengthens admissible evidence and archive recovery. The incumbent remains selected; the challenger remains unpromoted. Artifact metrics reproduced exactly; 760 fixed-input output rows unchanged.

## Stage 4 research

Eight fixed variants and nested earlier-fold selection are isolated from production. Reconstructed development evaluation is recorded in `evidence/STAGE_4_DEVELOPMENT.json`. The candidate does not pass the existing 1% and positive lower confidence-bound requirements. No production model or fingerprint changed.
