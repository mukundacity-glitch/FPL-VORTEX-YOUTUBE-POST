## FDR deadline rollover and shared forecast repair (2 Jan 2027, prepared for review)
- Owner requested a dynamic rollover fix with no hardcoded gameweek. Run
  53189584641 used GW19 after its deadline; required GW20 was published at
  19:58:54 UTC, eleven minutes after the failure. No match-completion condition is needed for the
  forecast target: select the earliest future official deadline.
- New run 53235622969 accepted GW20 but later failed Next6 xPts and Chip Strategy
  because both invoked the original notebook's older embedded forecast engine,
  which rejects provider penalty outcome `save`. The source notebook is preserved.
- Branch codex/fdr-deadline-handoff adds a bounded thirty-minute publication
  wait, trusted read-only checkout refresh and live official context per attempt.
  Typed temporal failures retry; invalid input remains rejected. Existing
  schedules, secrets, permissions, publishers and Drive identities are unchanged.
- Production `generate --edition` binds those two report builders to the same
  canonical, verified forecast already used by the three analysis boards. Full
  canonical coverage/reconciliation gates remain. Report/chip math and layouts
  are retained; provenance labels now identify Vortex FPL Data accurately.
- Current local evidence: 33 XG tests including all three board renders pass;
  all 164 FDR tests pass, including all three Chromium browser checks. Boundary
  tests cover before/at/after deadline, unfinished current round and zero
  finished matches. Live source publication 3fe60a3 verified GW20, 435 ranked
  next-six players and 695 chip-pool players, with identical canonical digest
  bcad5d6e570527ca294ecbc19f0c3eb9c31ce2bd887238b4880569a76cffbd1f.
  Trusted checkout refresh and both actual 2160x3840 Next6/Chip renders pass;
  PNGs, captions and matching metadata digests were verified. A standalone
  harness initially expected run_all's status.json; standalone entry points do
  not emit it, so their actual image/caption/metadata contracts were checked
  directly. No dummy status was created. actionlint and compile/diff checks pass.
- Scoped manual correctness/security/compatibility review found no blocker.
  Cursor Team Kit, Thermos, Agent Compatibility and BugHunter were unavailable;
  no plugin-based review is claimed. PR #302 is the review/release record:
  https://github.com/mukundacity-glitch/FPL-VORTEX-YOUTUBE-POST/pull/302
  Its final-head GitHub checks and merge state are authoritative; do not claim
  this branch is deployed until the PR is merged and production is verified.
  No production run, Drive delivery or upstream workflow was triggered.

## WC/FH shared-check failure repair (29 Dec 2026, merged)
- Latest manual run 52301498433 stopped in Cell 6 before forecasts, rendering or
  uploads: AttributeError at smoke.py:72, contracts.py:43 and visuals.py:348.
  A recent hero-card filter required fdr.target_gw, although the existing shared
  card interface accepts canonical records without that optional property.
- Reproduced the exact error by executing prepared Cells 1–6. The runner now
  reads the optional property safely. Real optimizer models still supply and
  enforce target_gw; started, unscheduled, finished and pre-target filtering is
  unchanged. Original missing/invalid canonical-rating errors remain mandatory.
  No notebook, forecast math, selection, visual layout, workflow, credentials or
  Private upload contract changed. Paused card-window work remains untouched in
  the original fpl-youtube checkout.
- PR #294 merged as 0d8a763 after every final-head check passed, including all
  85 tests on production Python 3.12 and live forecasts (CI run 52421001854).
  Live CI generated 14,511 player-fixture rows and 420 team-fixture ratings.
  Actual prepared normalizers give identical values for the 691-player official
  roster and all 3,455 displayed fixture rows before/after the fix; historical
  statistic extensions are outside that focused comparison.
- New test_notebook_smoke.py executes actual prepared Cells 1–6 in an isolated
  process with network/external commands blocked and checks all seven shared
  smoke results. It also checks exact positional ratings, real target filtering
  and invalid/missing rating rejection. All 85 WC/FH tests pass locally, all 18
  cells compile, and both independent scoped code reviews report no findings.
- Workflow syntax validation passes. Full actionlint reports the pre-existing
  SC2155 checkpoint export warning in unchanged wc-fh.yml; no suppression added.
  Compatibility scan/startup/validation/docs passes found no scoped blocker.
  No new video render/upload has been started by this repair.
- Additional main picker-only run 52421640775 (Both / Auto / Refresh player
  picker) is queued with zero jobs as of 29 Dec 01:09 UTC; do not claim it or a
  full video rerun succeeded. No other active run or environment approval blocks
  it. Ordinary cancellation says completed, force-cancel returns HTTP409/not yet
  queued, while CLI and connected provider still show queued. No cancellation
  succeeded and no duplicate run was created. This is an external dispatch
  limitation after successful code/CI verification; monitor its real status:
  https://github.com/mukundacity-glitch/FPL-VORTEX-YOUTUBE-POST/actions/runs/52421640775

## FDR-XG stale-source recovery (29 Dec 2026, delivered)
- Scheduled run 52397160302 attempt 1 rejected the 28 Dec 06:45 UTC forecast
  at 22:24 UTC because it exceeded the existing 12-hour analysis limit. Tests
  passed; assembly and presentation delivery were skipped. Drive cleanup was
  not the cause of this error. No forecast math, freshness threshold, workflow,
  schedule, credential, notebook or application code changed for this recovery.
- Upstream MY-FPL-DATA run 52399909936 published a valid GW18 forecast calculated
  28 Dec 22:33:35 UTC. Independent checks against live FPL reproduced the old
  edition rejection and accepted this fresh edition under unchanged guards.
- Reran only failed jobs. Attempt 2 succeeded, including all 19 reports, pack
  assembly and all 40 checksum-verified Drive files. Actual production artifact
  matches every Drive-readback checksum; PNGs, all caption contracts and the
  29-sheet workbook pass independent checks. Forecast SHA-256 matches the new
  source. Run: https://github.com/mukundacity-glitch/FPL-VORTEX-YOUTUBE-POST/actions/runs/52397160302/attempts/2
- Connector readback confirms exactly 40 uniquely named presentation files plus
  FORECAST-EVIDENCE in the original output root; no duplicates or annual folder.
  These 40 file IDs are new, rather than reused from run 52333433050. Earlier
  entries are absent from the live root, and a direct old-file lookup returns
  404; why they became unavailable is not established. Do not claim this attempt
  preserved previous file links. Existing exact-name replacement logic remains
  unchanged. Current FORECAST-EVIDENCE ID: 1boPN8O5Ks14sYQZLPCc3JFxPMBbPfFYD.
- Recovery is complete. If the 12-hour guard fails again, complete a fresh
  MY-FPL-DATA forecast before retrying FDR-XG; do not bypass freshness validation.

## Obsolete annual presentation cleanup (28 Dec 2026, completed)
- Owner asked whether all changes were pushed/merged, whether output files are
  replaced in place, and to delete the 2026 folder if unused. PRs #288–291 were
  verified merged, and production run 52333433050 completed successfully.
- Old 2026 folder contained only 18 legacy FDR presentation files: eight PNG/TXT
  pairs and old workbook/HTML. It contained no state.json, raw archives or assets.
  Moved the folder and its old files to recoverable Trash; nothing was purged.
- Live output root now contains exactly 40 current presentation files plus the
  required FORECAST-EVIDENCE folder. All 40 IDs/names/sizes/modification times
  are unchanged. State-2026-27.json is present under FORECAST-EVIDENCE/INTERNAL.
- Current combined workflow publishes stable root filenames and updates existing
  Drive IDs on each successful refresh. It does not create new dated presentation
  folders. Internal evidence/accuracy archives are separate and must be retained.
  The annual-folder reader is only a migration fallback and finds no state in the
  removed folder. No application code, workflow, schedule or credentials changed.

## Original-source archive and old parent removal (28 Dec 2026, completed)
- Owner requested moving all remaining originals and deleting FPL_xG_Mix.
  The old empty parent is now in recoverable Trash. Its former instruction to
  keep the parent below is superseded by this completed archive step.
- All four original items (1.png, 2.png, _assets, independent math-source snapshot)
  are now in FPL VORTEX - Original Source Backup:
  https://drive.google.com/drive/folders/1__xWvcOO7pfqs1iU9MuTd2jd7fzLErQl
  IDs, sizes, modification times and PNG content hashes are unchanged. Original
  owner and non-discoverable anyone-with-link reader access is preserved through
  the new backup parent; no new recipients or write access were introduced.
- The d4cce5e Drive document is not used by the active workflow. Its 69 JSONL
  source records include all 50 embedded runtime files, with every Git blob hash
  matching, plus 19 historical studio baseline/test files. The executed notebook
  does not reference the Drive document ID. Retained only as a source/test backup.
- Readback confirms four items in the backup, the old folder absent from My Drive,
  and all 40 presentation files still present in FDR-XG -DEFCON-DATA. No workflow,
  schedule, forecast math, credentials or production output changed.

## Legacy Drive report cleanup (28 Dec 2026, completed)
- Owner explicitly requested safe removal of superseded FPL_xG_Mix reports.
  Moved 57 retired report/status files and their nine now-empty report folders
  to recoverable Google Drive Trash. Nothing was permanently deleted.
- Final live FPL_xG_Mix inventory contains only 1.png, 2.png, _assets and the
  separate VORTEX independent math-source snapshot. Keep this parent folder:
  these original assets/backups were not part of the numbered presentation pack.
- All 40 files in FDR-XG -DEFCON-DATA remain present with the same IDs, names,
  sizes and modification times. No code, workflow, schedule or credentials changed.
- Drive connector handled file trash; browser handled empty folders (connector
  rejects folder trash). UI confirmed nine folders moved to Trash; connector
  confirmed the four retained source items afterward. Cleanup is complete.

## Combined FDR/xG/DEFCON pack (28 Dec 2026, delivered)
- PR #288 merged as b5821eb after all final-head tests, security and CodeQL passed.
  FDR-XG -DEFCON-DATA is the only workflow for this pack; XG-DEFCON was removed.
  Existing 12-hour schedule/manual trigger, data checks, source notebook bytes,
  math, match-ledger completion and OAuth grants retained.
- Production 52333433050 completed successfully. Existing Drive folder:
  https://drive.google.com/drive/folders/1c_rjEIu6PPNquTLtcyVkXH-vuglDnXM_
  It now has 19 stable numbered PNG/TXT pairs, one complete workbook and one
  offline HTML page with 19 tabs. No X/YouTube publication is involved.
- Downloaded the actual production artifact and independently checked its
  delivered receipt: 40 unique files/IDs, all local bytes match the Drive-readback
  checksums, all 18 previously recorded presentation IDs reused in the same folder.
  All 19 posts have 277 Unicode characters/280 X-weighted units; separate count
  lines are excluded from HTML sharing. PNG verification and HTML inventory pass.
  Actual production workbook opens with 29 sheets. Local desktop/mobile Chromium
  exercised every tab/share caption with zero page errors; 80 original workbook
  worksheet/style/drawing/media parts remain byte-identical.
- Workbook includes complete FDR data, player CSVs, Game State percentages,
  Opponent Exploit displayed values/inputs and all three extra analyses. Opta is
  explicitly unavailable until a verified current feed exists; no substitution.
- Canonical consumer compatibility drops only documented unused scenario/odds
  sidecars after archive-wide duplicate/size/symlink guards. Unchanged canonical
  forecast/receipt/metric/provenance/freshness checks pass on real data. Original
  main consumer otherwise rejects its own scenario sidecar. No forecast fallback.
- Verified: 164 FDR tests including Chromium, 18 XG tests including rendering all
  three boards, actionlint, dual Thermos reviews and real main production delivery.
  Drive batches remain non-atomic; internal receipt marks uploading then delivered
  only after all files verify. Retrying updates the same stable names and IDs.
- No implementation or delivery work remains. Unrelated worktrees were untouched.

## Day 2 forecast export reader repair (28 Dec 2026)
- Run52211393537 saved the owner script and matched15names, then rejected the
  old27Dec13:26archive. Owner refresh52211351848 had independently published
  verified metrics calculated28Dec02:42; the script checkout/reader omitted that
  path while automatic Day2 already preferred it.
- Script checkout now includes metrics_current; script_forecast uses the same
  preference and returns the validated view with its matching receipt. All Git
  provenance/hash/roster/coverage/finished-match guards remain; invalid metrics
  never fall back to the archive. No math, names, saving, rendering or upload change.
- Real proof at metrics publicationa38ef79 reproduces the old archive rejection
  and passes new reader plus actual binding for all15IDs across6weeks, without
  mocked source/provenance/data. Refresh52211351848 finished successfully.
- All190Day2 tests,9editorial tests,38focused tests,actionlint/diff and both
  Thermos reviews pass. Release PR final-head checks/merge state are authoritative.
  No video was dispatched. Owner can reuse saved script on the next main run.
- WC/FH remains paused, with uncommitted work preserved in the original worktree;
  this repair uses fpl-youtube-day2-repair on codex/day2-current-failure.

## Day 2 saved script and ownership preference (28 Dec 2026)
- Owner explicitly confirmed: paste a complete script once; blank reuses the last
  privately saved script; a new paste replaces it. Default mode is script; choose
  mode=automatic explicitly for the original automatic notebook pipeline.
- day2.saved_script stores DAY2_SAVED_SCRIPT through the existing Studio save
  token. Manual Studio's separate script stays untouched. No new credential or
  permission escalation; no public transcript artifact or committed script.
- Formatting and section-aware placeholders validate before replacement. New
  script saves before forecast/render work, so stale forecast errors do not lose
  it. Blank runs check secret-update/run-create metadata and reject stale queued
  snapshots. Plaintext staging is0600; workflow cleanup runs even after failures.
- Comparable name matches now take highest current official FPL ownership with
  no minimum/ratio gate. Exact names/initials, club restrictions and IDs still
  constrain identity; equal ownership uses spelling then stable ID order. Live
  Bruno proof chose the higher-owned current official identity, with no named
  player rules. Duplicate and finished-match forecast guards remain enforced.
- Verified:184Day2 tests,9editorial tests,32focused tests,actionlint/diff checks,
  Python3.11startup without site packages, and both final Thermos reviews pass.
  Compatibility scanner ran; no new startup/validation/docs blocker. Existing
  Studio production logs prove its token saved privately previously. New Day2
  secret writes/reuse await owner's first paste; no production run was dispatched.
- This branch's release PR and final-head GitHub checks are authoritative for
  merge status. Owner refreshes MY-FPL-DATA before video production as needed.

## Day 2 flexible player-name input (28 Dec 2026)
- Latest production run52202454830 matched all15names and then correctly stopped
  because the forecast predates the latest finished match. Run52200136241 also
  matched its names but repeated players across SELL/HOLD. Refresh MY-FPL-DATA
  before production; duplicates remain rejected. No production run dispatched.
- Script names now support accents/case/spacing, full names in either order,
  surnames, joined/dotted/multiple initials and club prefix/suffix labels. Lists
  accept commas, semicolons, pipes or newlines and case-insensitive BUY/SELL/HOLD.
- Exact names/initials/token evidence rank above fuzzy guesses. Raw spelling gaps
  remain intact before existing ownership tie-breaking. Explicit club constraints
  stay strict; unresolved ambiguity still lists candidates/IDs. Removed unsafe
  missing-comma guessing that split hyphenated full names with club labels.
- Validation:21focused reader/expert tests,9editorial tests, actionlint and live
  expert proof (38experts/30identities) pass. Live691-player roster accepts all15
  logged spellings plus75format variants. Both Thermos reviews pass after fixes.
  All172Day2 tests pass with a canonical TMPDIR on Mac. PR283 is the release
  record; its final-head GitHub checks and merge state are authoritative.
- Existing PR283 also contains the documented heading correction and live expert
  caption repair needed for its CI. Workflows/schedules/rendering/upload unchanged.

## Day 2 live expert reader compatibility (27 Dec 2026)
- PR #283 also exposed an independent live-source CI failure. CrowdFPL now exposes
  expert/firm/conditional counts in row text instead of the former aria-labels.
  The old extractor returned zero rows despite35 reported experts.
- Collector now supports both explicit formats, waits for loaded/expanded rows,
  rejects contradictory captions and preserves identity, freshness, support sums
  and all30-candidate release requirements. Live proof:35 experts and30 distinct
  current identities. Existing Linux ownership layout checks passed before that
  source error; local Mac fallback-font fixture clips names and is not claimed green.
- A saved complete script from the previous successful video was recovered privately
  and checked on current main and candidate readers. It preserves5/5/5 selections
  and plans99scenes against saved episode data. No current failed input is inferred
  from it; changed selections/narration still require the owner's actual paste.

## Day 2 script input failure (27 Dec 2026)
- Production run52180846674 failed in parse() before data loading, speech,
  graphics or upload. Log: nine section headings were not recognised in order.
- Confirmed contract mismatch: workflow input describes ##1 through ##9 without
  mandatory punctuation, but the reader required a full stop after each number.
  Reader now accepts bare/dotted/parenthesised numbers while retaining all nine
  ordered sections, player versions and allowed tags. Errors show detected
  heading numbers only; no submitted narration is written to public diagnostics.
- Exact failed paste is not exposed by GitHub run logs, API or UI. Owner has been
  asked to supply it; this contract correction is not an exact reproduction of
  that unavailable input. Do not promise a rerun is valid until its text is checked.
- Six reader regressions and both reviews pass. No workflow, rendering, data,
  schedule or publishing changes. Owner controls production; no rerun dispatched.

## Day 2 timing refinements (27 Dec 2026, implementation verified)
- xPts bar labels and script hero average now have exactly one decimal; full-precision canonical values
  and bar geometry remain unchanged. Existing player layouts and fonts retained.
- A single right-to-left logo sweep marks major chapter changes only. The nine
  script sections coalesce into intro, buys, sells, holds and closing, with four
  bridges. Title/player sub-sections within those chapters have no extra bridge.
- Full-video clocks: social footer every 120 seconds; separate thumbs-up/bell every 150 seconds;
  mouse-click subscribe every 240 seconds. No forced early cues in short previews. Cues move later only to
  clear chapter windows or another icon cue in the same reserved lane.
- New original Sound tap/bell effects align to icon actions. Full-page owner logo
  closes with THANK YOU FOR WATCHING beneath. Old combined CTA is removed.
- No workflow, schedule, voice transport, automatic route or publishing change.
  Owner runs production manually; no run/upload dispatched. All 157 Day 2 tests and
  98 browser layouts pass. Both Thermos reviews report no material findings; real
  FFmpeg integration tests and one-decimal source-preservation tests pass. Native
  and full-clock timing proof fully decoded:263.2seconds, with footer120/240s,
  thumb/bell150s and subscribe240s, followed by one sweep and thank-you ending.
  PR #282 is the release record; its checks and merge state give the current
  delivery status. Production is owner-run; no dispatch or upload from this task.

## Day 2 owner presentation refinements (27 Dec 2026, delivered)
- Enlarged hero portrait within the approved structure, with bigger card fonts.
  Explanation slides keep a large right portrait, side crest, name and five-week
  coloured FDR/xPts strip. The current owner logo is repository 1.png.
- Reference-inspired evidence boards use existing verified data. Actual Ryan word
  timings drive stat and club highlights. Position labels stay horizontal at the
  top; the main HTML title is slightly smaller, with other content sizes retained.
- Social branding appears briefly in four sections. A thumbs-up/click-subscribe
  reminder appears every 150 seconds in a separate reserved lower-right lane.
  Both disappear after their short animation; the continuous footer is removed.
- An animated current-logo welcome replaces opening.mp4, followed by the supplied
  hook. Two-second logo transitions use an original Sound football instrumental;
  reminders use a quiet Sound click/whoosh. The original outro is retained.
- PR #280 merged as 384e04b after all GitHub checks passed. Feature and earlier
  delivery-receipt branches are removed locally/remotely. Verified locally:
  155 Day 2 tests, 98 browser layouts, 105 real-player 4K explanation boards,
  two shared hero regressions and nine editorial tests. A 70.57-second 4K/30fps
  preview with actual Ryan was rendered and fully decoded; review fixes passed.
- Ready on main with the pasted script and render_profile=final. The owner runs
  production manually. No production run or upload was dispatched by this task.
  Shared defaults, automatic route, workflows, schedules and Private safeguards
  remain unchanged. No implementation work remains open.

# FPL VORTEX handover

Read this before any "fix Day 1" style request. Update it at the end of every task.

## Day 2 portrait sizing correction (27 Dec 2026)
- Owner reviewed the delivered 17.9-minute Private video and wants the existing
  hero layout retained, only its left portrait larger, and a prominent right-side
  portrait/crest/name/five-week FDR/xPts panel throughout player explanations.
- Actual uploaded forecast frame at 2:08 confirms the previous right panel exists
  but the portrait is too small. Hero root cause: Pillow thumbnail never upscales
  a 500px photograph into its 1230x1150 slot.
- Script-only `fill_portrait=True` fits visible portrait bounds into that same slot.
  The shared default remains False; pixel regression confirms every element outside
  the photo slot is unchanged. Explanation panels now use 600x780 safe space with
  larger portraits, explicit double-week fitting and left-column captions.
- Local verification: 143 Day 2 tests, 2 existing hero renderer regressions, 15 real
  player 4K stills, 98 Chromium layouts and a silent native 4K, 30fps, 120-frame
  animated hero preview. Portrait remains enlarged through the original animation.
  PR/merge still pending. Owner will perform the production run; do not dispatch.

## Day 2 script presentation and narration (27 Dec 2026)
- Branch codex/day2-broadcast-narration: script route restores original 1.png / 2.png
  header logos and full 3.png footer on every HTML/player-card slide. Player analysis
  retains the checked portrait/crest, readable natural name, five-GW coloured FDR and
  per-fixture xPts. Blank/double weeks are explicit; every rendered HTML slide checks bounds.
- Five-week attacking schedules rank five targets and three avoids from verified
  canonical fixtures. Ryan audio is measured and must fit 40s, including scene holds;
  compact fallback retains reasons. Current live preflight: GW18, 38.784s.
- Roster-derived first name + web surname expands initials; full club aliases are
  idempotent. Stock phrasing varies without changing values or recommendations.
- Added API readback for script uploads: Private visibility, channel, title and run
  identity must match; subscriber notifications disabled. Existing automatic upload,
  schedules, triggers, secrets and channel destination are unchanged.
- PR checks add 56 Chromium layouts across draft/final and all decision groups.
  CI expert-collector proof uses the live official roster instead of an expired
  historical archive; low expert count is tested as a rejected release. Production
  expert thresholds and forecast freshness gates are unchanged.
- Verified locally: live master/official observations, 15 real 4K player panels, two
  fixture boards, 141 Day 2 tests, 9 editorial tests, 56 Chromium layouts and actionlint.
  Independent Thermos reviews resolved. PR #278 merged after all GitHub checks passed;
  feature branch deleted. Initial final run 52068467324 was stopped before upload after finding that
  the shared periodic CTA banner would cover footer handles. A script-only follow-up
  preserves the closing CTA and moves the duplicate banner beyond the programme.
  Footer follow-up #279 merged after all checks; feature branch deleted.
  Replacement final/4K run 52069857089 completed successfully: 99/99 scenes,
  17.9-minute decoded programme, uploaded and verified Private by YouTube API at
  09:54:53 UTC. Channel, title and run identity match. Fixture narration: 38.87s.
  User will run subsequent scripts manually; no additional run started.

## Owner's rules
- Follow AGENT_HANDOFF.md on every task.
- No hard-coded names or numbers. Everything comes from live data.
- Do not break production, workflows, schedules, secrets or uploads. Ask first.
- Work on a branch, open a pull request, merge only when checks pass.
- Fix in small steps. Give simple copy-and-paste Terminal commands (Mac, zsh).

## Done (22 Dec 2026, PR #266, merged)
- New "Numbers Behind the Points" player card with bars timed to Ryan:
  vortex/day1_player_hero.py and .css, events in 1_final_day1.py
- Data-driven intro lines and blank-next-game lines:
  vortex/day1_intro_feature.py, vortex/day1_brief.py
- Tests: tests/test_day1_intro_lines.py

## Not yet verified
- No rendered video of these changes has been reviewed. Check intro, three cards, graph timing.

## Open items
- "Missed games because of a fitness doubt" uses today's status as a past reason.
  Suggested: "he is currently listed as a doubt".
- Other player cards still use the old layout.
- Owner supplied a conversational script sample for all five scenes. Not applied; confirm first.
- Goalkeeper "hold watch" uses expected goal involvements. Saves and clean sheets would fit better.

## Where things are
- Workflow: .github/workflows/day-1.yml (video job runs from main)
- Generated scripts and captions: owner's Google Drive, FPL_VORTEX folder

## Day 2 data freshness (22 Dec 2026, owner approved, on top of PR #271)
- No age limit on MY-FPL-DATA. It is accepted when every finished match is in and the forecast was
  calculated after the last one (day2/freshness.json: match_settle_minutes).
- Price, transfers in/out and injury news come from the FPL API pulled during the run.
- Players whose availability worsened after the forecast are withheld from Buy and Hold.
- Verified: 125 Day 2 tests and 9 editorial tests locally; hub gates rehearsed with real hub data
  (FPL API stood in by hub values). Not verified: a full run or video.
- Open: the external expert panel still has its own 8-hour limit (day2/expert_panel.py) and can
  stop a run. The Kelleher forecast error still needs a fix in MY-FPL-DATA.

## Day 2 pasted-script names (26 Dec 2026, branch fix/day2-name-matching)
- day2/script_video.py now resolves misspellings, last names and initial + last name. Between equally
  close names it takes the player at least 1% owned and 3x the next, and prints the choice in the log.
  Otherwise it still stops and lists IDs. No player names are hard-coded.
- Verified: local Day 2 tests (130 run, 1 skipped) with invented ownership figures.
- Not verified: live FPL ownership, or a full video run. Check the log's "took ..." lines.

## Day 2 pasted-script forecast gate (26 Dec 2026, branch fix/day2-script-roster)
- day2/script_video.py now uses day2.master.canonical_view (any age once finished matches are in,
  not Day 1's 12-hour limit). A player-list change stops it only if it touches a picked player;
  changed players are left out. Automatic Day 2 stays strict.
- day2/master.py: 60-minute probability check now allows float rounding (1e-12), as Day 1 does.
- Verified: 131 Day 2 tests (1 skipped); offline rehearsal with the real saved forecast to a finished
  480p file. FPL API lists, voice, browser slides and images were stand-ins; no upload.
