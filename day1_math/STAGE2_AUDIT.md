# Stage 2 source acquisition and architecture findings

- Source revision: 5a268e9962afeadc0bf49a54e315df16848d2bec. Nineteen additional Python modules, two settings files and five upstream regression suites added. The original source blobs are tracked in SOURCE_MANIFEST.json. No production import or workflow changed.
- The Day 3 player pipeline requires a pinned DAY3 notebook with SHA-256 177d14c0a7058be21955552c5c9d0fc161b7e72486b2121eecb2d39f7a9b4380; the WC/FH adapters require a pinned WC_FH notebook at legacy_benchmarks/v1/notebooks/WC_FH_source.ipynb with SHA-256 d4f52f1987e6c80b9983b5a951886075d484cddb6f6ef49ae73af1f784507ae9. These notebooks are not copied in this checkpoint; they must be reviewed and made local or their verified pure kernels extracted. Do not bypass the hash checks. Some replay-only paths still have additional dependencies (for example day3_news_context.verify_prepared_inputs uses benchmark.fdr_cycle). The local package is not a complete production dependency closure.
- The Wildcard adapter already includes a variable horizon of up to ten GWs. This is not a live transfer planner, and the local solve is not tested yet.
- FDR already exists in this repository under fpl_fdr/. Audit and call that local implementation instead of installing a second external FDR package. Official FDR is not equivalent to model FDR.
- The copied season_rules.yaml explicitly describes a partial rules registry; it does not verify the complete BPS table. Audit scoring and rules before release.
- Prepared role, shot/penalty, availability and settled historical observations are still required. Do not treat an archived forecast as current input. No live API, historic backtest, end-to-end renderer, or production activation was performed at this checkpoint.

Run from repository root: python -m unittest discover -s day1_math/tests -v
