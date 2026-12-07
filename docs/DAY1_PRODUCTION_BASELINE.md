# Day 1 production baseline

Status: NOT APPROVED. Initial main: cadfa87600bff1cf1292d19e14a3b10415c0e39e. Latest observed production failure: [47688810350](https://github.com/mukundacity-glitch/FPL-VORTEX-YOUTUBE-POST/actions/runs/47688810350), asset recovery tests failed before production. Historical success [46306984141](https://github.com/mukundacity-glitch/FPL-VORTEX-YOUTUBE-POST/actions/runs/46306984141) is a candidate only; do not claim current last-known-good without checking revisions and outputs. Historical incident detail: day1-gameweek-incident-2026-11-23.md.

Preserve 33 cells, five scenes, original graphics/animation/Ryan/music/branding, 4K, Drive, private YouTube and dedup. Record exact dependency and source SHAs, test counts, CI run links, private upload receipt evidence (no credentials), and rollback commit after verification. Roll back code, never stale GW data. No real upload during routine Phase 1 tests.

## Phase 1 regression baseline
- Verified CI code revision: 4ed36d695ce8c57f916501dcf5d643ee513d0abe; merged main 65d72204fd7fbb19c9f25d2897d8bd9a3bf53119, PR #138. Day 1 PR CI 47719413628 passed 250 test executions (includes repeats); main CI 47719800513 passed. See progress for exact scope and evidence.
- Historical live production candidate 7cc4566a7794ff7a2e3b2110f113cfac2699a51c, run 46306984141, verified log reached 33/33 and PRIVATE 4K upload: PASS; predates the 30 November media change and is not current production certification.
- Current approved media generator source provenance 403ce9b0186a854d6104c836cc913511ff039d40. CI fixture PNG verification passed; real approved-source audio/video generation and full production have not been run on merged revision. No current production approval, FDR parity or independent engine claim. Rollback via reviewed revert of PR #138 if necessary, not old data.

## Phase 2 engineering baseline
- PR #139 merged 14300454694e7b7266478bd96d9ef65a663fe681; reviewed head 6bb984398d9b583a0f3fd845b864b337abb48797. Day 1 CI 47724801094: all five non-publishing jobs passed, 294 test executions (includes repetitions), CodeQL and security passed. Actual approved media/FFprobe, logo and original font bytes, locked runtime/browser and actual official snapshot readback passed. No actual video production or upload attempted; historical source runner access to private MY-FPL-DATA not yet verified. Phase 2 not closed. Do not claim production approval or exact FDR parity; Phase 8 remains end-to-end approval.
