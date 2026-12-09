# Day 1 → MY-FPL-DATA: migration review

**Status: shadow input adapter only. No change to rendering or production.**

## Baseline and rollback

- Day 1 production baseline at audit: `6082b5b1fcca2cec26c879b3fbb69d451f075f7c`; no workflow, schedule, notebook, media, or credential change is part of this patch.
- [December 7 manual production](https://github.com/mukundacity-glitch/FPL-VORTEX-YOUTUBE-POST/actions/runs/47798967339) passed the five-scene rendering, private upload and Drive receipt steps at `5b2da17`. This is historical evidence, not verification of a new release on the audit baseline.
- [Draft universal renderer PR #160](https://github.com/mukundacity-glitch/FPL-VORTEX-YOUTUBE-POST/pull/160) also modifies Day 2, Day 3 and WC-FH paths. It is not a dependency of this patch.
- The existing production path remains the rollback point. Reverting this isolated change removes only the review commands, docs and tests. No live data rollback or destructive cleanup is required.

## Run boundary

| Area | Current Day 1 authority | Master adoption |
| --- | --- | --- |
| Official observations | FPL readiness, official entry picks and settlements, FPL-Core and archived history | The adapter admits player/club snapshots from one master Git commit. Entry picks, live provisional points and rank still require the original official manager observation. |
| Projections, scoring and optimization | Pinned 18 model cells within the 33-cell show; VORTEX forecasts, exact FDR source and Scene 5 optimizer remain distinct | The consumer catalog does not expose a production forecast bundle. Do not substitute research FDR, historical seeds, reopened results, or the observed stats in this adapter for forecasts. |
| Scenes and editorial | Day 1 Python, Chromium, React/Remotion rails and live Value Board; scene scripts and music timing stay local | Pinned native 4K tokens and WC-FH Ryan profile are read into a shadow input packet. They are not applied to the five production scenes by this patch. |
| Video and publication | Existing FFmpeg assembly, deadline validation, private YouTube uploader, deduplication and receipts | Unchanged. This adapter has no media generation, workflow dispatch, credentials management, Drive writes, or upload operation. |

## Private review command

Provide the pinned master files in a trusted private directory outside the Day 1 checkout. From MY-FPL-DATA commit `6d3d595d82acf27bc6a67ea3f5155efebc3155b7` use `consumer/pull.py`, `consumer/consumer.json`, and `design_system/premium_4k/tokens.json`; get `configs/voice_narration.yaml` from commit `f8a1fe8d0ad0efcecf32790d2bac625aafb54187`. Copying a full repository into this public source tree is not required. The adapter checks the four file digests before using them. For actual rendering, the full shared graphics profile, licensed fonts and approved team/player artwork are separate inputs.

Inject the existing authorized GitHub read token for MY-FPL-DATA as `FPL_DATA_READ_TOKEN` via a trusted private session. Do not put it in shell commands, commits, logs, or public Actions. The checked-in adapter doesn't access repository secret settings or grant access.

```sh
umask 077
python -m vortex.day1_shared_inputs \
  --master-source "$VORTEX_PRIVATE_SOURCE" \
  --output "$VORTEX_PRIVATE_RUN/episode-input.json" \
  --season "$FPL_SEASON" --gameweek "$FPL_PLANNING_GW"
```

Use a new private output path for every run. The canonical reader freezes one commit, validates both products, checks freshness and captures digests. Day 1 additionally checks the planning deadline, aligns settled gameweeks, validates IDs and the club join, and omits incomplete club fields and all research projections. Missing/stale data stop the review; there is intentionally no legacy or stale cache fallback in this command. The CLI only prints counts and the data revision. Never commit or upload the packet or its data as a public artifact.

## Verification and remaining gates

- Nine added unit tests: observed zero, incomplete/no-match coverage, research exclusion, settled-week mismatch, invalid club join, wrong preview/season, passed deadline and duplicate IDs.
- Offline readback using authorized captured GW15 master bytes, not synthetic data: 679 players and 20 clubs, settled through GW14. The canonical reader checked the player receipt, JSON/CSV club view coverage and blob identity. Verified simulated transient retry, stale and wrong-GW rejection, atomic exclusive output and mode 0600. This does not certify a future refresh, current hosted access, or a rendered episode.
- [Master release evidence](https://github.com/mukundacity-glitch/MY-FPL-DATA/blob/f8a1fe8d0ad0efcecf32790d2bac625aafb54187/historical_evidence/phase1_validation/phase1_fresh_readiness_dec09.json): current official player inputs changed after the frozen V3 run; selected forecast was not regenerated and complete decision exports are not approved. MY-FPL-DATA is read-only for this migration.
- Before cutover, obtain a verified release for the correct official preview GW, reconcile same-input xPts/xMins, exact FDR, legal squads and all decisions that Day 1 actually uses. Then bind narration and on-screen values to the same immutable inputs and render a real five-scene episode in private no-upload mode. Inspect data, motion, typography and measured audio timing, verify private upload/deduplication on the authorized path, and only then remove obsolete Day 1-only code and run post-cleanup regression. Do not merge this patch as a production migration or claim a final slide list before an actual final episode exists.
