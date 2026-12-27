# FPL VORTEX handover

Read this before any "fix Day 1" style request. Update it at the end of every task.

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
