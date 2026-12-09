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

## GitHub-only cutover inventory

Use verified, equivalent or better inputs already in MY-FPL-DATA; do not migrate Drive folders wholesale.

| Drive dependency in current Day 1 / upstream producer | GitHub disposition |
| --- | --- |
| Player and club observations, old raw form files | Use the current consumer catalog; do not copy overlapping raw files. Archived match and player history already exists in MY-FPL-DATA. |
| Historical calibration and current model snapshots | Existing evidence can support replay; it is not a fresh released forecast. The master needs an approved fresh package for xPts, xMins, FDR and decisions before Day 1 can stop restoring its original model inputs. |
| Personal squad, manager history, elite EO | Official settled observations and valid forecasts are separate. Do not infer fresh manager state or measured EO from the public stats. Only supply what the relevant master product actually verifies. |
| Logos and media | MY-FPL-DATA has a logo and locked 4K fonts/tokens. This audit did not establish equivalence for the approved Day 1 opener, outro and audio assets. Preserve those media versions and verify exact replacement assets before disabling the asset restore. |
| Video, QA, detailed logs and output folders | Keep private. Do not move personal data, media or receipts into this public GitHub repository. Retention and size limits must be verified in private storage before stopping outgoing Drive copies. No old Drive files should be deleted. |
| Duplicate-upload journal | A disabled-by-default GitHub backend is available below. The separate YouTube credential and private upload policy do not change. |

The current workflow's Drive journal records durable upload intent before asking YouTube to create a draft. A read of the channel inventory alone cannot prove an interrupted upload will never complete, so don't remove the journal or simply start a blank replacement on launch day.

### Optional private GitHub journal backend (not activated)

The existing uploader understands the explicit journal value `github:MY-FPL-DATA/day1-upload-state`. That backend refuses any other repository or branch, checks the repository remains private, and stores only the existing intent/outcome record. File creation claims an upload once; SHA-checked updates cannot overwrite another video outcome. A failed write is not retried blindly. The old Drive path still behaves exactly as before when selected.

The backend requires a pre-provisioned private state branch and separate authorized `FPL_DATA_DAY1_JOURNAL_TOKEN` with permission to write that state. The read-only forecast token cannot be reused for writing. This patch does not create the branch, change permissions or configure credentials. Grant only the necessary write access and confine the state to the isolated branch using the repository's access controls. Run CI without customer credentials. Avoid putting a write token into an untrusted job of the public Day 1 repository.

Before activation: stop simultaneous attempts, reconcile every unresolved legacy Drive record with YouTube, verify private GitHub storage and authorization, and check no upstream published workflow triggers on the state branch. Test the same-revision no-duplicate behavior end to end before changing the existing configuration. Keep private YouTube verification and time-sensitive FPL freshness checks. Only then stop future Drive restores and writes; leave historical Drive files untouched.

## Day 1 visual acceptance: two distinct owner references

- **Frame reference:** the supplied blank blue/cyan/magenta broadcast frame defines the layout. Preserve the FPL VORTEX lion/wordmark at upper left and Premier League mark at upper right. Keep the existing branded bottom bar, logos, footer copy, and handles exactly as approved. No alternate wordmark or restyled footer. Populate only the center content area.
- **Typography/color reference:** the supplied “3 Traps to Avoid” card sample shows the typography and semantic treatment, not a new Day 1 segment or a layout. Take content fonts and semantic colors from the [pinned MY-FPL-DATA design tokens](https://github.com/mukundacity-glitch/MY-FPL-DATA/blob/6d3d595d82acf27bc6a67ea3f5155efebc3155b7/design_system/premium_4k/tokens.json); use labels as well as colors. Do not reuse its example players, numbers, verdicts, or recommendation copy.
- **Render:** keep Day 1 scene order, content structure, and original animation cues. The attached frame (1672 × 941) and type sample (2048 × 1152) are visual references, not final native 4K assets. Use the exact approved native-resolution frame or original layered assets if available; do not stretch, upscale, redraw, or change the approved logos/handles to make them fit. Render text and data overlays at native 3840 × 2160 from live components.
- **Before accepting a render:** compare the top and bottom zones with the owner-approved frame, verify original logos/handles and their placement, read every center value against the frozen data, and check that each scene remains readable on mobile without clipped names, text, or overlap. Verify real frames from the final MP4, with no publication until the regular Day 1 checks pass. This record applies to Day 1 only; no other repository was modified.

### Shared observed stats, font colors and speech can be tested separately

Use `python -m vortex.day1_shared_inputs --from-github --output <private-new-json> --season <season> --gameweek <planning-GW>` in a trusted private session with the existing MY-FPL-DATA read token. It resolves one snapshot and fetches the pinned design, font bytes and voice configuration directly from GitHub. Nonmatching bytes, stale data, invalid gameweek or mismatched coverage fail rather than switching sources. Never publish the packet from the public Day 1 repo.

- Market Outlook accepts `shared_packet=` for the transfer counts, price, ownership and availability. Its existing fixture context, form and ordering logic are retained; the shared stats are not used as projected points.
- Market Outlook's preview renderer accepts `shared_graphics=` and the pinned master profile path to apply shared font families and text/palette changes inside the existing tables only. Header, logos, footer and animation cues are untouched.
- Scene 5 accepts `shared_voice=` for the approved Ryan speaking profile. The ordinary and condensed narration use the same settings; Day 1 still owns its narration text and assembles the finished video.
- These hooks are optional on the existing renderers and tested without publishing. The production workflow has not been pointed at them. Preview activation is not V3 forecast release, nor proof that the full episode and actual synchronized speech have passed end-to-end QA.
