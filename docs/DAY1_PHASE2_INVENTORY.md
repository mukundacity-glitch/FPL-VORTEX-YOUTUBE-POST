# Day 1 Phase 2 dependency and model inventory

Primary main ba6cb14f83068ae224ebd0cdc5b1d92acb90e458; MY-FPL-DATA revision 828d288b4dc82c38b0dfabc2b10a125487b3f4a4. Both repository trees inspected read-only. Primary public; secondary private. Do not transfer private data into public source.

| Area | Current source/consumer | Decision |
|---|---|---|
| Official API | notebook _vx_http_session/_vx_get_json, day1_preflight, day1_value_live, official_fpl, upload season identity | snapshot v1 additive; Phase 4 consumer migration; retain all existing routes until proven |
| Historical match/player evidence | notebook PHASE1/8/10_FPL_CORE_ROOT, lukegiuseppin/fpl data checkout, Drive MODEL_INPUTS / FIRST VIDEO | previous verified checkout de0427dd1cf0cae731eabd2b3c8579c83d789199; active upstream mutable for current data; separate immutable history admission needed |
| Historical archive | private MY-FPL-DATA independent_data/archive/latest.json.gz and status.json, refresh_archive, archive_reader, accuracy_core | local checksum/identity validation; no private files committed; pinned private runner admission verified in run 47726772562 |
| Original advanced models | 1_final_day1.py model blocks 0–13F (Phase 0–12); MY-FPL-DATA run_original_model.py, data/seed manifest and forecasts | retain original equations, model boundary API; historical seed not current; original model producer verification pending |
| Team strength, xG and CS | notebook phases 1–9, source match aggregates and odds/Elo benchmark, forecast snapshots | retain; Phase 4 numerical authority review |
| Player xPTS/xMins, DC, bonus, distributions | notebook phase 10, phase 11 squad decisions, phase 12 immutable forecast; MY-FPL-DATA original-model output | preserve model versions and release flags; no new formulas |
| FDR | fpl_fdr/config.json, pipeline.py, source.py, strength.py, probabilities.py, render.py, excel.py, data_manifest.py; notebook phase4 alternative and value_live official rating | exact FPL-FDR authoritative; no migration now |
| Market | vortex/day1_market_desk.py imported day3.transfer_desk.select_transfer_desk | frozen exact original function in day1_engine/market_policy.py, parity through retained fixtures |
| Editorial/scenes | day1_brief, player_hero, editorial, agenda, scene2/3/4, transfer_outlook, value_live/value_board, broadcast, media | retain and test; shared metrics migrate Phase 4 |
| Assets | Day 1 generator FPL-SHORTS-1, Creative Claw MP3s, logo restore, FPL official player/club CDN, scene3_assets | pin A/B artwork to da00456477983494bd7fcd64d927852bc23c4d86, preserve existing audio URLs and manifest; live bytes/render not verified |
| Runtime | requirements-day1.txt exact direct versions, tools/day1-broadcast/package-lock.json npm ci, Python 3.11, Node 22, Ubuntu, ffmpeg/rclone apt, Playwright Chromium | existing pins retained; exact transitive Python, runtime/FFmpeg versions and compatible rendering validation outstanding |
| Publication | day1_media, youtube_studio_package, youtube_private_upload, private Drive/YouTube OAuth, receipts | no changes; no private upload in Phase 2 |

This is an initial dependency inventory, not proof that every notebook model/input has been fully traced. Existing Phase 1 tests and new offline foundation tests must pass. No other repository or workflow changed. Private historical source access and real media/runner verification remain unresolved.

Additional evidence: pinned private archive bytes were read and verified independently against source receipt and reconciled historical fixtures/timelines without exposing contents. Runtime import still needs private read authorization. Historical production Python package versions and CPython/Node versions captured from successful run 46306984141 and applied to Day 1 only; new PR checks exercise exact dependency installation and actual approved media. Ubuntu LTS apt versions are capability-tested, not frozen to an old security patch.

## Detailed source and model dependency audit

Protected notebook blob c9071482f7e87865dd7b61512b34fcdf3b8f891d (identical to the MY-FPL-DATA canonical model producer). All 33 notebook cells remain unchanged. Workflow and runtime call paths: official bootstrap and fixtures, entry identity/history, entry event picks, event live, player element summaries, optional sampled elite manager data; official player and club media; optional Odds API benchmark; verified AllAboutFPL editorial and official evidence; Google Drive restores for FIRST VIDEO, MODEL_INPUTS, DECISION_ENGINE, RAW_DATA, MODEL_HISTORY, elements, FPL_VORTEX_DATA/03_ELITE_MANAGERS, 04_MASTER, 05_MODEL_HISTORY, 06_SNAPSHOTS, 07_LOGS; FPL-Core external checkout with season-local source data; original Creative Claw media and Ryan/Edge TTS; Playwright Chromium, FFmpeg, rclone, npm Remotion renderer; Drive/YouTube credentials and private receipts. Production calls the original notebook, vortex.day1_live_editorial, day1_value_render, day1_media, youtube_studio_package, day1_preflight, youtube_private_upload and day1_upload_status. These input routes are not replaced before Phase 4 migration and parity checks.

| Original model blocks | Model/source |
|---|---|
| 0, 1, 2, 3 | production controls, clean-room/provenance, official snapshot/review/live/recent player facts |
| 5, 6 | Phase 1 FPL-Core canonical match aggregate and red-card context, recency/shrinkage, baseline team strength/goal expectations |
| 7, 7A | Phase 2 strength blending and news overrides, Phase 3 component goal lambdas and uncertainty |
| 8, 9 | VORTEX-V1-PHASE4-BASELINE-POISSON and VORTEX-V1-PHASE4-POISSON-CS-FDR; score probability, WDL, clean sheets, attacking/defensive FDR |
| 12 | VORTEX-V1-PHASE5-MARKET-BENCHMARK, de-vig market probabilities and archived odds; optional ODDS_API_KEY |
| 13 | VORTEX-V1-PHASE6-DIXON-COLES, calibrated score matrix and held-out validation |
| 13A | VORTEX-V1-PHASE7-VALIDATION, frozen pre-deadline forecast history, metrics, FDR bands, confidence and calibration |
| 13B | VORTEX-V1-PHASE8-EXTERNAL-BENCHMARK, FPL-Core ClubElo and market benchmark |
| 13C | VORTEX-V1.1-PHASE9-ROLLING-OOS-CALIBRATION, chronological validation and gated market/Elo blend |
| 13D | VORTEX-V2.2-PLAYER-XPTS-HARDENED-DISTRIBUTION, FPL-Core player evidence, minutes/availability/set-piece/penalty roles, xPTS distributions, DC and other scoring components |
| 13E | VORTEX-V3.1-FPL-DECISION-ENGINE-DISTRIBUTION-AWARE, current squad, effective ownership, legal XI, transfer/chip and MILP decisions |
| 13F | VORTEX-V1-PHASE12-CONTINUOUS-IMPROVEMENT, immutable forecast package, original release gating and archived model registry |
| Day 1 helpers | Market selection policy, Value Board live heuristics and MILP selection, Hero scoring, scene3/4 projections and display logic; preserve their distinct semantics until Phase 4 authority reconciliation |
| Exact FDR | fpl_fdr model version vortex-fdr-1.0.0; pinned incumbent, strength fit, score matrix, forward calibration, availability, odds, history, schedule, normalise, render and Excel. Source, configs, coefficients and colors remain unchanged |

Remaining known live dependencies: current-season Core checkout is intentionally dynamic and revision-logged, not frozen to stale data; private Drive inputs and optional benchmark sources retained. The Day 1 market policy is independent. Scene 3 and 4 embed the exact same original Inter font from dedicated Day 1 assets (font and license copied by Git blob identity, not redrawn). Cross-workflow safety tests still inspect Day 2/3 publishing contracts, but production does not execute their code or use their assets. Exact all-metric output parity and consumer migration remain Phase 4, not claimed now. Private runner archive authentication remains unverified.

## Verification
PR #139 merged at 14300454694e7b7266478bd96d9ef65a663fe681. Final CI 47724801094 verified 294 passing test executions including model/source interface, original fonts, official live snapshot and real approved media. Private historical source through GW14 independently verified (140 fixtures), upstream refresh workflow passed. Private Day 1 runner credential and pinned archive validation passed in trusted-main run 47726772562, job 146326762657; actual private files not published. No full model/FDR parity or 33-cell live render claim.
