# FPL VORTEX handover

Read this before any "fix Day 1" style request. Update it at the end of every task.

## Owner's rules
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

## vortex_hub: reusable content data (selection only)
- Forecasts come from MY-FPL-DATA; transfers, price, results and availability from the FPL API.
- Settings in vortex_hub/*.json and vortex_hub/content/. Run: python3 -m vortex_hub.run day2_bsh
- Output goes to ~/vortex-content, never into the repo. Never mention outside sources on screen.
- Verified offline with fake feeds only. Not yet run against the live FPL API.
- Not wired into any video or workflow.
- Open: far fewer than 100 outside opinions are collected; top managers are last Gameweek's moves.
- Next: owner approves names, then hero card animation, script, render.
- Each pick has a "why". Suspended players and keepers of clubs with no projected keeper go to a CHECK list.
- Open, fix in MY-FPL-DATA: GW17 forecast gives Kelleher (one-match ban) 0 minutes for GW17-24
  and Brentford no keeper at all.
- Full goal, state and next steps: docs/DAY2_HANDOVER.md (read it for any "update Day 2" request)
