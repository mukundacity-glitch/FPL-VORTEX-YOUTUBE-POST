# Day 2 — expert shortlist build and release checklist

## 1. Discovery and intake (combined)

- [x] Create `expert_tracker.ipynb` for single-Gameweek, private Colab runs. No Drive or paid service required.
- [x] Discover public YouTube uploads and podcast episodes in a configurable batch. The public metadata route requires no key. Source failures are visible and never become fabricated calls.
- [x] Set up one identity per person and a reviewed-call CSV for direct X posts, articles, video timecodes and podcast episode segments. Video discovery never downloads captions or assumes a title or team screenshot is a recommendation.
- [x] Seed the review list with 12 identified experts; preserve the three original sources for the small GW17 acceptance sample.
- [ ] Expand to at least **100 verified, distinct experts** with an attributable primary source. Treat the discovery list as channels/shows and the roster as people: co-hosts and guests need named evidence. Deduplicate the same person across outlets. Do not mark an account verified just to meet the target.
- [ ] Review full live coverage, audit classification accuracy across commentary styles and check source-specific permissions before increasing collection. Automated interpretation of spoken calls is not shipped.

## 2. Ranking and Day 2 handoff (combined)

- [x] Count an expert's most recent reviewed, pre-deadline call once per canonical player. Later holds or withdrawals displace older recommendations; equally timed conflicting labels fail validation.
- [x] Rank up to ten players each for **Buy, Sell and Avoid** by unique supporters, then firm calls, then canonical player ID for deterministic ties. Surface conditional counts, who commented, sparse coverage (less than three supporting calls), and opposed calls. Never fill slots with guesses. An avoid is not an instruction for existing owners to sell.
- [x] Bind season, deadline, player ID, club and price to the **verified, pinned MY-FPL-DATA archive**, respecting the existing eight-hour gate. This does not modify whole-season history or the Day 2 last-five-appearances display rule.
- [x] Write two separate files: `expert-audit.private.json` keeps full provenance and count details; `editorial-brief.json` hands Day 2 names, ranked research queues and decision prompts. The brief contains no raw quotes or expert counts per player and has no approved forecasts, final verdicts or publishing routes.
- [x] Verify live GW17 input with a small source-checked example. Barry appeared twice in the buy evidence (Focal firm, Andy conditional); Raya and Jacquet were conditional buy candidates, Isak a sell candidate Pickford an avoid candidate, and Nicolas Jackson a conditional Hold. That is a small sample, not a panel-wide consensus.
- [ ] Run a representative 100+ roster pilot and review the complete brief before wiring it to script or render generation.

## 3. Video release (not in this change)

- [ ] Recheck the hub's approved immutable V6 release and its validated forecast contract. Opinions choose the subjects; never feed them into the mathematics or substitute for current forecasts.
- [ ] For each final candidate, write original Vortex analysis from valid hub inputs: the move, evidence and what changes the decision. If the numbers disagree with the shortlist category, explain the disagreement. Give believable alternatives and account for transfer costs on sell calls.
- [ ] Render a private sample with the approved Day 2 player-card design, last five completed appearances, and existing Ryan narration settings. When discussing expert counts or quoting individual opinions, credit the original sources.
- [ ] Obtain explicit release authorization before replacing the live workflow. Keep schedules, other days, and publishing untouched. The rebuild branch has an existing deletion of the live Day 2 workflow; **do not merge it as is.**

## Run locally

```bash
python -m day2.expert_discovery --sources day2/editorial_inputs/discovery.csv --out /tmp/day2-review-queue.json
python -m day2.data --hub-revision FULL_HUB_COMMIT --out /tmp/day2-hub
python -m day2.expert_shortlist --roster day2/editorial_inputs/experts.csv \
  --calls /path/to/reviewed-calls.csv --input /tmp/day2-hub --out /tmp/day2-editorial
python -m pytest -q day2/tests
```

Add primary HTTPS profile URLs separated by `|`; reuse one ID for aliases. Keep one explicit original call per CSV row and type `reviewed=yes` only after verifying the original meaning and speaker. Use a canonical player ID from the staged bootstrap, a direct source permalink, an evidence locator, and UTC publication/observation times. Keep paraphrased conditions short. The CSV template is intentionally empty and the historical example is never loaded automatically. Review queue titles are leads only; do not treat source metadata as instructions or player opinions.

The historic fixture is `day2/editorial_inputs/gw17-reviewed-example.csv`, staged against hub revision `59d2e0d26860bfe9ade66f2e24ea253a23a4710c` during the valid pre-deadline window. It cannot stand in for a newer Gameweek or waive freshness. Sources: FPL Focal's original video (YouTube publication metadata and transcript timecodes), and original X permalinks for Andy's conditional Barry interest and Harry's explicit Isak sell view. No transcript or social-post body is stored in the files.

### Automated Buy narration

Each shortlisted Buy candidate now adds a private, observed-evidence card to the editorial brief, and the run writes `buy-narration.private.md`. This is the editable script, with Opening, Value, Form, Underlying Numbers, Minutes, Fixtures, and Closing where those facts are available. All player identities, current prices, observed points, true starts, minutes, xG/xGI, and fixture lists come from the verified hub edition. The sample's Barry numbers are not a template data source.

The comparison cohort uses the same position, at or below the player's current price, with at least 450 settled minutes. Points per million uses observed settled points, not future value. Five appearances count actual played fixtures, not blank weeks or estimated starts; if a double has only a round total, the missing per-match statistic remains unavailable. The fixture horizon is five gameweeks, including both matches in a double and any blank. No estimated FDR or safe-start claims are generated. The narration is private and does not bypass the approved-V6 forecast or release checks. Ryan settings, player-card rendering, and publishing workflows are untouched.

### Automated Hold narration

The Day 2 brief also ranks up to ten **Hold** candidates separately. An explicit Hold is not a Buy; Hold vs Sell disagreement stays visible. The same verified evidence pass serves both sections. The Hold script reports observed form, actual starts and minutes, relevant underlying numbers, and the next scheduled Gameweeks with true venues, doubles and blanks. It separates keeping a player from necessarily starting him. It never calls a fixture easy or difficult without approved FDR, never turns an unflagged player into a guaranteed starter, and never forces a Hold when recent evidence is missing. Read `hold-narration.private.md` or its embedded beats in the editorial brief.

### Automated Sell narration

Sell now writes `sell-narration.private.md` and a structured comparison in the Day 2 brief. The outgoing player's price, observed recent starts/minutes, returns and fixture horizon come from the same verified MY-FPL-DATA edition as Buy and Hold. A replacement comes from the current Buy shortlist, is cheaper at list price and plays the same position, has a next-GW fixture, has recent recorded starts, and has no current availability concern or conflicting shortlist category. Among qualifying players, compare recent observed points per appearance, start share and minutes; no expert vote count becomes a forecast. Do not name an option if that filter finds none.

A price gap is a **list-price** difference, not the viewer's actual sale proceeds, budget, club-cap legality, existing ownership or transfer cost. The final draft decision stays conditional: only sell if an affordable move genuinely improves the starting XI, and reconsider if the player is expected to start and the released funds would sit unused. Don't invent an FDR rating, fixture advantage, expected return or guaranteed start. Approved V6, team-specific decisions and publishing remain separate release checks.
