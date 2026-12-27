# Agent handoff

## Rule for every AI agent, every task
1. Read this file and HANDOVER.md before starting.
2. Before the first change, record the task under Planned.
3. After every two work steps (edit, test, render, push), update this file
   BEFORE doing the next step. Also update it when stopping.
4. Each entry: date (UTC), agent, branch, files touched, what is verified, next action.
5. Never write secrets or tokens here. Never mark unverified work as done.
6. Follow AGENTS.md: work on a branch, open a pull request, do not touch
   production workflows, schedules or uploads without the owner's approval.

## Planned
- Apply the new VORTEX graphics to the WC/FH video (wc_fh/).
- Later: Day 1, Day 2, Day 3 with the same style.

## In Progress
- 2026-12-27 (UTC), Claude, branch fix/day2-script-roster: pasted-script video should stop on a
  player-list change only if it touches a picked player, and follow the Day 2 any-age rule. Done, 131 tests run (1 skipped), offline render rehearsal ok.
  Next: pull request, checks, owner approves merge.
- 2026-12-27 (UTC), Claude, branch fix/day2-name-matching: owner asked the pasted-script name reader
  to resolve misspellings, last names and initials itself (day2/script_video.py). Code and tests done; 130 Day 2 tests run, 1 skipped.
  Next: pull request, checks, owner approves merge.
- 2026-12-23, Claude (chat): standalone WC/FH style sample with channel logo,
  rendered outside the repo. Not connected to wc_fh/.
- Branch wcfh-new-graphics was NOT created: GitHub returned 403 for the chat connector.

- 2026-12-23 (UTC), Claude, branch docs/agent-handoff: added this file and the HANDOVER.md
  line. The logo sample from the earlier chat is not in the repo. No code or workflow changed.
- 2026-12-23 (UTC), Claude: opened PR #274. Read the latest WC_FH_source.ipynb backup on Drive
  (dated 20 Dec; not confirmed to be the notebook the failed runs used). Cell 14 ValueError cause
  NOT found; the workflow hides the message. Next: owner approves a diagnostic change that reports
  the failing line number only. Nothing rendered, triggered or uploaded.
- 2026-12-23 (UTC), Claude: owner approved "merge fix and proceed". PR #274 merged. Branch
  fix/wcfh-safe-line-diagnostic reports file:line of a failed cell (no message text). 81 wc_fh tests
  pass locally. Next: merge after checks, run WC-FH (Both/Auto), fix the reported line.
- Style target: owner sent a reference video (another creator's). Use its layout ideas only, with
  VORTEX branding and data.

## Remaining
- Get the owner's approval of the WC/FH style.
- Get the Wildcard / Free Hit squad (or latest selection_*.json from Drive).
- Integrate into the wc_fh renderer on a branch, run tests, check a full render.
- Voice narration, music and timing with the new scenes.
- WC-FH runs 50819271399 and 50701777713 (21 Dec) failed: "Cell 14 ValueError". Fix before the next render.
