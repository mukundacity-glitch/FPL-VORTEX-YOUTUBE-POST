# Day 1 Phase 2 dependency and model inventory (initial)

Primary main ba6cb14f83068ae224ebd0cdc5b1d92acb90e458; MY-FPL-DATA revision 828d288b4dc82c38b0dfabc2b10a125487b3f4a4. Both repository trees inspected read-only. Primary public; secondary private. Do not transfer private data into public source.

| Area | Current source/consumer | Decision |
|---|---|---|
| Official API | notebook _vx_http_session/_vx_get_json, day1_preflight, day1_value_live, official_fpl, upload season identity | snapshot v1 additive; Phase 4 consumer migration; retain all existing routes until proven |
| Historical match/player evidence | notebook PHASE1/8/10_FPL_CORE_ROOT, lukegiuseppin/fpl data checkout, Drive MODEL_INPUTS / FIRST VIDEO | previous verified checkout de0427dd1cf0cae731eabd2b3c8579c83d789199; active upstream mutable for current data; separate immutable history admission needed |
| Historical archive | private MY-FPL-DATA independent_data/archive/latest.json.gz and status.json, refresh_archive, archive_reader, accuracy_core | local checksum/identity validation; no private files committed; actual admission pending |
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
