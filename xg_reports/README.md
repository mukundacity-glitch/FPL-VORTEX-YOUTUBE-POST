# Combined FDR, xG and DEFCON analytics

Actions → **FDR-XG -DEFCON-DATA** is the single production workflow. It retains the existing every-12-hours schedule and manual trigger. The old XG-DEFCON workflow is retired; its three GW_TARGETS boards, canonical MY-FPL-DATA consumer, observed club-xG intake and exact notebook smoke checks now run here. Existing forecast freshness, identity and coverage checks remain enforced. The original eight-report notebook is byte-for-byte unchanged, and both report routes retain the verified match-ledger completion.

The existing configured Drive output folder receives 19 numbered PNG/TXT pairs, one `FDR-XG -DEFCON-DATA.xlsx` and one `FDR-XG -DEFCON-DATA.html`. Numbers 1–8 are the original FDR boards, 9–16 are Team Stats, xG, DEFCON, Game State, Opponent Exploit, Ownership, Next6 xPts and Chip Strategy; 17–19 are Team Targets, Player Targets and Model Comparison. Original incumbent filenames remain stable. First introduction creates only missing files; subsequent runs update the same exact-name Drive IDs, with checksum readback. No dated presentation folders or filenames are created. Existing legacy Drive report folders are left intact; deleting the standalone workflow does not delete historical data.

The workbook preserves all existing FDR formulas, drawings and source worksheets, then adds the pack index and each report's complete exported data. That includes live market projections, full player comparison CSVs, original Game State percentages, exact Opponent Exploit displayed cells and its selection inputs, and forecast/observation evidence. The one-page HTML embeds every image and post for offline use, retains the existing interactive FDR controls, and provides 19 keyboard-accessible tab buttons and per-board sharing/download controls.

Each numbered TXT contains only its post followed by `Character count: N` on a separate line. The post has an uppercase GW heading, two-line hook/evidence, three ▸ advice lines, a follow CTA and exactly three hashtags. It is 277–280 Unicode characters and at most 280 X-weighted units; with three ▸ markers, standard Latin posts currently land at 277 characters / 280 weighted units. Copy/share in HTML excludes the count line. Editorial facts use the actual report data; forecasts and provisional observations remain identified. This workflow writes drafts to Drive and never publishes to X or YouTube.

All 19 reports and both complete documents are generated and locally validated before presentation uploads begin. Missing reports, edition disagreement or incomplete market coverage preserve the previous full presentation pack. Drive multi-file updates are not atomic: an upload failure can leave mixed files. The internal stable publication receipt is marked `uploading` first and `delivered` only after every file and the state have verified. Retry the same workflow to finish replacing those stable files. Internal forecast evidence/state remains managed separately by the existing archive logic.

Local validation (no Drive writes). Tests run independently; the final assembly example requires already-generated, current, matching `fdr-output` and `xg-output` directories:

```sh
python -m pip install -r fpl_fdr/requirements.txt -r xg_reports/requirements.txt
python -m playwright install chromium
FPL_FDR_TEST_BROWSER=1 python -m unittest discover -s fpl_fdr/tests -v
XG_RENDER_SMOKE=1 python -m unittest discover -s xg_reports/tests -v
python -m fpl_fdr.combined --fdr-output fdr-output --reports xg-output --output combined-output
```

Use `--publish` on the last command only for the existing authorised Drive destination and after full generation. Existing OAuth credentials and `FPL_DATA_READ_TOKEN` are reused; no new grant is introduced.

Opta: optional OPTA_FORECAST_URL must point to an authorised HTTPS JSON feed conforming to the example under xg_reports/opta. A season/GW JSON file in that directory is also accepted; an absent, stale, incomplete or invalid feed yields an explicitly unavailable comparison, never a substitute or a claim of accuracy. The dated GW16 snapshot is user-supplied and not independently verified; do not represent it as a direct licensed Opta feed. Missing draw/away splits are preserved as null; the graphic compares home-win probabilities only. Later GWs never reuse GW16. Observed match xG comes from the current MY-FPL-DATA club export only when season, freshness, settled fixture identity and coverage are verified; otherwise xG evidence is N/A. Match probabilities are fractions. Current forecast edition remains a private draft, not a production model promotion. Do not delete the Colab notebook or existing Drive caches until a complete manual production run and the complete 19-board Drive pack are verified. Do not delete other Drive assets or historical reports.

Opponent exploit history is validated separately from the live FPL period. If the shot/appearance provider has not processed the newest completed/provisional round, the runner retries with exactly one earlier round, using the original strict archive validator. The matrix heading and metadata identify its actual verified history cutoff; the current next-gameweek fixture target is retained. The metadata records requested and verified rounds, deferred fixture IDs and the reason. Older incomplete, corrupt or insufficiently linked histories still fail closed; no thresholds, ranking formulae or other reports are changed. The next run automatically tries the latest round again.

Canonical download compatibility: the upstream workflow also exports optional `scenarios.json` and `validated_snapshot.json` sidecars, which these reports do not consume. `python -m xg_reports.current_edition` removes only those exact unused entries before calling the canonical extractor. All original archive-wide duplicate, size and symlink checks apply first, including to sidecars. Unknown paths still reach the unchanged extractor and are rejected. Forecast/receipt bytes, metric manifest coverage/checksums, run provenance and freshness validation are unchanged. No forecast fallback or forced freshness is introduced.

## Current verified metrics-only edition (30 Dec 2026)

Production run 52791752098 downloaded the prior GW18 full decision artifact;
the official next deadline was GW19. The GW19 metrics-only publication was
already available, even though the separate generic decision job had failed.
The editorial boards need canonical team/player metric tables, not wildcard,
lineup or transfer decision products. The existing read-only checkout now also
includes `exports/metrics_current` and sufficient Git history to authenticate
its publication. The report adapter first verifies the exact compressed
edition using the established master Git provenance, receipt checksum, schema,
scope, official roster and fixtures, twelve-hour freshness and upcoming
deadline gates; it stages unchanged JSON and receipt bytes and calls the exact
downstream loader. A full artifact can still be used only if independently
verified for the current official deadline. No stale retained edition can
reach the renderer. Never copy or regenerate forecasts locally.

Live read-only verification: official GW19 deadline 2027-01-01 18:30 UTC;
metrics publication 14dfd1c2739ab45bccd82c1bfac00640f9f5dc09, run 52696103923,
digest 94aa918ada6f47d3db2260521bdb884c080dccac142b54740c89efa096e73f73.
Validated all 13,840 player-fixture and 13,840 player-gameweek rows, 692
player horizons, 200 team fixtures; the actual report selector returned all
20 upcoming club sides and 166 eligible player candidates. No change to
MY-FPL-DATA, calculations, graphics, schedules, publishers or Drive identity.

## Deadline rollover and shared forecast inputs (2 Jan 2027)

The forecast target is the official event with the earliest deadline strictly
after the current UTC time. It advances at the deadline even if the previous
round is unfinished or no match has finished; no gameweek number is configured.
The producer publishes forecasts separately from this report workflow. If its
edition still targets the previous round or exceeds the twelve-hour freshness
limit, `current_edition` now waits up to thirty minutes, refreshing the trusted
read-only FPL Data checkout every minute and reloading official FPL context on
each attempt. `--wait-seconds 0` retains immediate failure. An exhausted wait
still fails; no retained forecast is passed to rendering. Invalid hashes,
provenance and other validation failures remain errors. The existing schedules,
permissions, secret and delivery destination are unchanged.

When `generate --edition` runs, Next6 xPts and Chip Strategy now consume that
same verified Vortex FPL Data edition as the three analysis boards. The adapter
keeps original forecast/receipt bytes, checks the live deadline, roster and
fixtures, and reconciles full-season fixture and weekly totals before exposing
inputs to the original notebook report calculations. It does not run the older
embedded forecast engine or change the notebook archive, rankings, chip-planning
math or layouts. Source labels and metadata identify the actual canonical
edition. The standalone `notebook` command retains its existing behavior.
