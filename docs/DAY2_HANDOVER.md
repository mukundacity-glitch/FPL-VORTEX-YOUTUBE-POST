# FPL VORTEX Day 2: handover (written 22 Dec 2026)

If the owner says "update Day 2", start here. Read this, then the repo's HANDOVER.md, AGENTS.md and CLAUDE.md.

## Goal
Replace the Day 2 video with a premium Buy / Sell / Hold video.

- Repo: mukundacity-glitch/FPL-VORTEX-YOUTUBE-POST (public)
- Length: 10 to 13 minutes, about 1,400 to 1,950 words, Ryan voice
- Lists: 10 Buys, 10 Sells, 10 Avoids, plus Hold callouts. Never pad a weak list.
- Each player: at least 5 data-backed checks, one player at a time
- Card: the Day 1 "Numbers Behind the Points" hero card (vortex/day1_player_hero.py and .css,
  timing events in 1_final_day1.py), keeping layout, badges and stat slots, with animation timed to Ryan
- Script: strong hook, intro, mid-video CTA, outro. Explain and argue each call using the latest FPL data.
- Trust goal: help managers decide, so they follow the channel
- Reuse: no hardcoded players or Gameweeks; future content should reuse the same code

## Data rules (owner's decisions)
- All forecasts come from the owner's data hub, mukundacity-glitch/MY-FPL-DATA
  (exports/topic3_current/). XG-DEFCON is a workflow inside the video repo, not a separate data repo.
- Only transfers, price, results and availability come from the FPL API, pulled on the day.
  Do not use exports/player_statistics for these: it was out of date (10 Dec, GW15).
- Never show or say how players were researched. It is presented as Vortex's decision.
- Count real outside opinions honestly and privately; count top managers separately.
  Never claim "100 experts" unless that is true.

## Owner's working style
- Answer questions one by one, then teach one step at a time and wait for the Terminal output.
- Do not push or merge without the owner's approval.

## Where we are
| Item | State |
|---|---|
| GitHub main | 0669732. Contains none of the Day 2 work |
| Code | Branch day2-hub (this branch), not merged |
| Owner's Mac clone | ~/FPL-VORTEX-YOUTUBE-POST (untracked debug files: never `git add .`) |
| Work folder on the Mac | ~/vortex-day2, local branch day2-hub, nothing applied yet |
| Obsolete | day2.patch, day2-v2.patch, vortex-hub.patch. Do not apply |
| Desktop folder | A different, older git repo. Do not apply anything there |

## What the current code does
- vortex_hub/: data.py (hub forecast + FPL API), select.py (content types), voices.py (private calls),
  run.py, settings.json, metrics.json, content/day2_bsh.json, content/top_xg.json
- Refuses a forecast that fails its checksum or is for another deadline
- Buy / Sell / Hold / Avoid from forecast rank; outside calls only nudge
- Writes to ~/vortex-content, never into the repo

Verified: 4 offline tests pass on Python 3.13, on top of 0669732.
The top xG ranking was checked with the real hub forecast and stand-in FPL data.
NOT verified: any run against the live FPL API, Python 3.14 on the Mac, real player lists.

## Next steps, in order
1. Get the code:
   cd ~/vortex-day2 && git fetch origin && git merge --ff-only origin/day2-hub && python3 -m unittest tests.test_vortex_hub
2. Run live: python3 -m vortex_hub.run top_xg   then   python3 -m vortex_hub.run day2_bsh
3. Owner approves the player names (adjust cut-offs in content/day2_bsh.json if needed)
4. Build the hero card and animation for one Buy, one Sell, one Avoid and one Hold; owner reviews
5. Write the script from the live picks; generate Ryan audio; check real length is 10 to 13 minutes
6. Render a full draft behind a separate manual workflow; uploads stay Private
7. After approval, connect to .github/workflows/day-2.yml, push, open a pull request, merge

## Planned running order
Hook 0:00, intro 0:25, Buys 1:00, Sells 4:08, mid CTA 7:16, Avoids 7:36, Holds 10:44,
recap 11:24, outro 11:54 to 12:19. About 18 seconds and 45 words per player.

## Open issues
- Far fewer than 100 opinions: one article feed, YouTube titles/descriptions only if
  YOUTUBE_API_KEY is set, and X / CrowdFPL / podcasts only through --manual CSV (voice,player,action)
- Top managers' moves are from the last locked Gameweek
- Cut-offs for the lists were chosen by the previous agent, not the owner
- DEFCON and set pieces were removed for the forecast-only direction; clean sheets kept for
  GK and DEF. The owner did not explicitly confirm either point
- Forecast club names are short ("Man City"); narration must use full club names
- Price lines appear only when FPL's price data is fresh and the next change is within 26 hours
- Common-word surnames can be misread from article text
- From earlier notes, recheck: the old Day 2 slides are in encrypted day2/profile.enc, and its
  release check expects the old board
- GW17 deadline: 26 Dec 2026, 11:00 UTC. The hub forecast must match the upcoming deadline
