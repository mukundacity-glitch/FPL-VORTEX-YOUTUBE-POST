# FPL-FDR model registry

| Model | Identity | Production status |
|---|---|---|
| Incumbent | AGENT `models/day3_fixture_forecast.py` commit `31e088378736a0f622eb51e7da6b3e2ab18ba55b`, SHA-256 `570481e1ec07d5c7c346b905fd58dac9d8f634db319c4bd000ef8a1fded11eef` | Preserved; selected in verified artifact. |
| Challenger | Existing `strength.py`, `probabilities.py`, calibration/backtest config, model version vortex-fdr-1.0.0 | Preserved; not promoted. |
| Paired forecast configuration | Fingerprint `ea5d930881c9f7e19ff5831a5a40fa4a9e560b761d9f0bdd9b6f51056b7eb2d0` in baseline artifact | 0 scored fixtures in each horizon; forward gate false. |

Stage 1 adds no mathematics, coefficients, tuning, ensemble, player decision model or promotion change. Model code is inventoried as bytes without executing untrusted candidates. Other repositories’ xPTS/lineup outputs remain research references, not substitutes for validation.
