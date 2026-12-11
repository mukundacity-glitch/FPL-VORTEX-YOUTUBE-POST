# FPL VORTEX AUTO

<a id="actions-workflows"></a>

## Run FPL workflows

Use these **six** links for normal operation. Each opens the workflow without starting it. To launch a run, select **Run workflow** on `main`. No separate test is required before a normal video run. Check YouTube Studio for the private draft once the workflow succeeds.

| Workflow | What it does |
| --- | --- |
| [Day 1](https://github.com/mukundacity-glitch/FPL-VORTEX-YOUTUBE-POST/actions/workflows/day-1.yml) | Five-scene gameweek review and value board. |
| [Day 2](https://github.com/mukundacity-glitch/FPL-VORTEX-YOUTUBE-POST/actions/workflows/day-2.yml) | Produce the Day 2 video, upload a **private** YouTube draft and save verified outputs to Drive. |
| [Day 3](https://github.com/mukundacity-glitch/FPL-VORTEX-YOUTUBE-POST/actions/workflows/day-3.yml) | Check official FPL fixture readiness and render the transfer and chip plan. Disable dry run to upload private drafts. |
| [WC-FH](https://github.com/mukundacity-glitch/FPL-VORTEX-YOUTUBE-POST/actions/workflows/wc-fh.yml) | **Render and upload** creates private Wildcard and/or Free Hit drafts. **Refresh player picker** does not upload a video. The scheduled run checks for missing source videos for social posts; it does not publish to YouTube. |
| [FPL-FDR](https://github.com/mukundacity-glitch/FPL-VORTEX-YOUTUBE-POST/actions/workflows/fpl-fdr.yml) | Refresh fixture difficulty ratings and deliver the output to Drive. Runs every 12 hours or on demand; not a YouTube upload. |
| [XG-DEFCON](https://github.com/mukundacity-glitch/FPL-VORTEX-YOUTUBE-POST/actions/workflows/xg-defcon.yml) | Produce the xG and defensive-contribution video and upload a **private** YouTube draft. Nothing is scheduled. [Review guide](docs/XG_DEFCON_PRIVATE_REVIEW.md). |

<details>
<summary>Why are there other entries in Actions?</summary>

These are not extra video runs. Leave them alone during normal operation.

- **Day 1 scheduler contracts (no production)** is a pull-request check for the proposed scheduler ([PR #85](https://github.com/mukundacity-glitch/FPL-VORTEX-YOUTUBE-POST/pull/85)), not a separate Day 1 schedule on `main`.
- **WC-FH offline contracts** checks changes without production credentials or rendering. It stays separate from the live WC-FH queue.
- **FPL Analytics - Auto Refresh** is a separate, optional private data refresh. Its half-hourly schedule skips unless automatic refresh is enabled.
- **Automated Security Scan** checks dependencies, secrets and configuration. **CodeQL**, **Dependency Graph** and **GitHub Advanced Security** are GitHub-managed entries. None is a video publisher.

</details>

## Day 1 five-scene live production (Scene 05 integrated)

The manual **Day 1** GitHub Actions workflow now keeps all 33 existing Day 1
cells and their first four video scenes. Before the approved background/outro
mix, it automatically generates Scene 05 using a fresh official FPL API snapshot
(`bootstrap-static`, `fixtures`, selected `element-summary` history),
a constrained £100m / 15-player squad optimiser and five-GW projected lineups.

- `vortex/day1_value_live.py`: injury/availability, minutes, ownership, net
  transfers, FDR and estimated xPts; MILP selects 2 GK / 5 DEF / 5 MID /
  3 FWD, with <=3 per club, low-cost GK and DEF coverage.
- `vortex/day1_value_board.py`: legal XI, captain, vice and bench order
  independently optimized across the next five GWs.
- `tools/day1-broadcast/ValueBoard.jsx`: green pitch, portrait/crest safe
  spacing, readable fixture badges, 10-match radar, weekly projections and
  ownership/momentum panel, with original FPL VORTEX lion logo and handles.
- `vortex/day1_value_render.py`: natural Ryan narration, pre-music Scene 05
  encoding, 4K five-scene splice, timing and asset/data evidence files.
- `tests/test_day1_value_board.py`, `tests/test_day1_value_live.py`,
  `tests/test_day1_broadcast.py`: validation gates.

**Production conditions:** The previously rendered Scenes 01–04 must pass their
existing QA; the official next GW must match the finalized review; valid prices,
fixtures and eligible players must yield a legal squad. If a gate fails, the
workflow stops rather than uploading an old video as a fresh five-scene master.

The five-scene MP4 is not produced merely by merging source code: run GitHub
Actions > **Day 1** > **Run workflow** and review the resulting MP4 artifact,
`DATA/scene05_value_board.json`, `DATA/scene05_narration.json`, and
`DATA/final_video_qa.json`. The existing YouTube upload remains **Private
only**, never automatically Public. This change does not delete original
Scene 01–04 source logic, assets, or review content.

### Day 1 Value Board — dynamic research and animated analysis

The live Scene 05 squad is selected from the official FPL player pool each run;
the default research squad has no fixed player-name shortlist and uses the
£100m budget, legal 2/5/5/3 squad structure and three-per-club limit. Selection
blends 60% next-Gameweek expected points with 40% average expected points over
the actual remaining forecast horizon, so the final weeks are not penalised for
having fewer fixtures ahead.

The board adds a five-Gameweek recent-points versus projected-xPts comparison,
expected minutes, xPts per £m and a descriptive data-coverage signal for each
featured player. The header shows squad value, bank and the available-horizon
projection. The British-English Ryan narration explains those figures and
labels the model as a VORTEX research estimate, not an official FPL forecast
or a guarantee. Its inputs are refreshed from official bootstrap, fixtures
and player-history endpoints. A missing recent-history sample is shown as
limited evidence rather than being invented.

## Day 1 and Day 2 video workflows

Day 1 remains the existing implementation on `main`:

- Workflow: `.github/workflows/day-1.yml`
- Source: `1_final_day1.py`
- Media integration: `vortex/day1_media.py`
- YouTube package/upload: `vortex/youtube_studio_package.py` and `vortex/youtube_private_upload.py`
- Output root: `My Drive/FPL_VORTEX/FIRST VIDEO`

Day 2 is isolated from Day 1:

- Workflow: `.github/workflows/day-2.yml`
- Day 2 automation code/config: `day2/`
- Colab source: Drive file `DAY2_FINAL.ipynb` (configured by file/path in `day2/config.json`)
- Output root: `My Drive/FPL_VORTEX/Day_2`
- Actions artifacts: `day2-video-output-*` and `day2-video-log-*`
- YouTube uploads are explicitly `private`; automatic Public, Unlisted, and scheduled publishing are disabled.

The Day 2 workflow reads shared model inputs and generates its own local media assets from the same pinned FPL-SHORTS-1 templates and Creative Claw audio used by Day 1. It never publishes to the Day 1 output path and never edits the Day 1 workflow or scripts. The Day 1 opening/music mix contract is reproduced in `day2/media.py`: opening first with its original audio, background music beginning at the Day 2 `slide_00` program start at the same `12/255` gain, and the final 6 seconds of the generated outro track. The Day 2 notebook keeps the canonical VORTEX logo/lion-head treatment and its Scene 7 subscribe CTA.

### Day 1 decision-led 4K video — seven minutes preferred (natural voice)

The existing **Day 1** workflow preserves all 33 original source cells and fifteen original V6.0 hero-card players (11 starters + four bench). The dynamic `vortex/day1_editorial.py` narration now spotlights the four biggest *verified* decisions using actual official availability/minutes and **the repository's own VORTEX xPts/xMinutes model**. All other player cards remain in their existing reveal sequence.

- `.github/workflows/day-1.yml` sets a **330-second editorial pacing preference** and **420-second preferred total runtime** including the existing intro/outro. Durations are measured and logged, **not used to reject a valid longer video**. Eleven non-spotlight cards use short factual voiceover while four key players receive deeper commentary. Ryan's TTS rate is never increased to force the duration.
- Five fixed agenda headings are wired through the existing spoken/visual system; no new standalone Shorts workflow is added.
- `vortex/youtube_studio_package.py` verifies valid measured duration, 4K, SEO metadata and the **Private-only** policy; it logs an advisory rather than rejecting an otherwise-valid video when it exceeds seven minutes.
- `vortex/youtube_private_upload.py` checks the owned YouTube upload history for the same **official season and Gameweek** and prevents duplicate uploads on manual reruns; previously published public videos are never overwritten.
- **No new scheduler or automatic public YouTube publication was added.** Start the existing manual `Day 1` action after verifying the FPL event; its in-run content updates from live sources.
- Inspect the implementation and release evidence in [Day 1 audit](docs/DAY1_SEVEN_MINUTE_AUDIT.md). A real MP4 preview exists only after the production workflow has rendered it, not simply because source or tests were updated.

### Run Day 1 manually

1. Open the repository **Actions** tab.
2. Select **Day 1**.
3. Choose **Run workflow** on `main`.

The manual workflow has no input fields. It runs the final 4K render, uploads to
YouTube as Private, and saves the verified MP4 in GitHub Actions when the
repository is private. It uses fixture ratings from the latest successful
FPL-FDR run on `main` and the approved WC/FH Ryan narration profiles.

No Day 2 input or file is required for Day 1.

### Run Day 2 manually

Open [Day 2 in Actions](https://github.com/mukundacity-glitch/FPL-VORTEX-YOUTUBE-POST/actions/workflows/day-2.yml),
select `main`, and choose **Run workflow**. A successful production run uploads
a private YouTube video with subscriber notifications and automatic publishing
disabled.

### Edit Day 2 metadata and assets

Edit `day2/metadata.json` for the default:

- video date
- topic/title template
- description/summary
- hashtags/tags

Edit `day2/config.json` only when the Day 2 Colab file or output location changes.

Day 2 generates its media locally on each run. The opening ident, outro ident and background score are Creative Claw MP3s; the 16:9 artwork is fetched from [`FPL-SHORTS-1`](https://github.com/mukundacity-glitch/FPL-SHORTS-1). FFmpeg creates the 4K/30fps opening, outro, popup and transition videos. The workflow does not fetch media assets from Google Drive.

### GitHub secrets

Day 2 reuses the existing repository secret names established by Day 1:

- `GOOGLE_OAUTH_CLIENT_ID`
- `GOOGLE_OAUTH_CLIENT_SECRET`
- `GOOGLE_OAUTH_REFRESH_TOKEN`
- `YOUTUBE_OAUTH_CLIENT_ID`
- `YOUTUBE_OAUTH_CLIENT_SECRET`
- `YOUTUBE_OAUTH_REFRESH_TOKEN`
- `YOUTUBE_CHANNEL_ID`

The YouTube client ID/secret may fall back to the Google OAuth client ID/secret exactly as Day 1 does. `YOUTUBE_OAUTH_REFRESH_TOKEN` must authorize YouTube upload/read access for the same channel identified by `YOUTUBE_CHANNEL_ID`.

No credential value is written to logs, source, artifacts, or metadata files.

## Day 3 workflow and authentication

[`day-3.yml`](.github/workflows/day-3.yml) checks official fixture readiness, downloads the production notebook and model state from Drive, and builds media from checksum-verified assets in the repository. The workflow renders a 60 fps landscape master and a 60 fps portrait Short. `dry_run` defaults to true and runs preflight, rendering, and verification. It writes to the runner and Actions artifacts. Disabling `dry_run` enables private YouTube delivery and verified Drive copies. `upload_main` controls whether private delivery includes the landscape master.

The default landscape episode is **My Final Thoughts**, with seven chapters from opening verdict through final XI and next-week outlook. The renderer measures Ryan's narration, can use shorter reads without deleting cards, and rejects an assembled file longer than 12 minutes. The landscape chapters reuse the notebook’s native 4K broadcast slides, including the full-frame Benching Dilemma PNG. Supporting decision cards use the same Day 3 artwork. The Short shares the episode’s opening verdict and headline stat. Set `DAY3_FORMAT=legacy` locally when comparing against the previous notebook assembly.

- `plan=ROLL` means zero transfers and no active chip. The mandatory `planned_chip` dropdown, including its Wildcard default, applies only to `NEITHER`.
- `TRANSFER — MANUAL` needs one to five complete, consecutive OUT/IN pairs. Final Thoughts uses a fresh pre-deadline `MODEL_INPUTS/current_squad_state.json` for transfer plans. `TRANSFER — AUTO` uses the model’s best positive free move or supported two-move hit. With public picks only, ROLL can show the provisional XI and last-visible account figures.
- The official fixture gate supplies `DAY3_PREFLIGHT_GW` and `DAY3_PREFLIGHT_DEADLINE`. A moved deadline or a material change in the published statistics blocks delivery. Start a fresh dispatch for the current round.
- Read YouTube and Drive errors separately. For an `invalid_grant`, reauthorize the affected account with offline access and replace `GOOGLE_OAUTH_REFRESH_TOKEN` or `YOUTUBE_OAUTH_REFRESH_TOKEN`. An exhausted YouTube quota requires a retry after the reset. YouTube's Shorts thumbnail is exported as a file. The API applies the landscape thumbnail.
- The workflow logs notebook output through a credential filter and emits phase and cell heartbeats every 30 seconds. Read the last lines of `day3.log` and `day3-status.json` in the private diagnostics artifact. A runner termination can still prevent the artifact step from running.
- YouTube uploads carry a stable episode tag. A retry looks for the existing private video under the authenticated channel. It reuses a matching media hash and stops for an existing episode with different media. A newly uploaded video can take time to appear in the uploads playlist.

### Local verification and resume

Use Python 3.12, ffmpeg/ffprobe, rclone, Chromium and the fonts shipped with the repository.

```bash
python -m pip install -c requirements-day1.constraints.txt -r day3/requirements.txt
python -m playwright install --with-deps chromium
python -m pytest -q day3
sha256sum --check day3/sources/SHA256SUMS
python -m day3.run_notebook day3/sources/day3.ipynb --validate-only
```

For a live local dry run, provision a writable `/content/drive/MyDrive`, restore the same model archive and state as the workflow, and download the production notebook using the Google Drive credentials. Prepare assets with `python -m day3.prepare_assets "$DAY1_ASSET_DIR"`. Export the current values for `DAY3_PREFLIGHT_GW`, `DAY3_PREFLIGHT_DEADLINE`, `FPL_ENTRY_ID`, `ODDS_API_KEY` and `DAY3_OUTPUT_ROOT`. Generate the cited editorial brief with `python -m vortex.expert_editorial --output "$VORTEX_EDITORIAL_BRIEF"` if needed.

```bash
set -o pipefail
export MPLBACKEND=Agg DAY3_BUILD_SHORT=1
export DAY3_PLAN_SELECTION=ROLL DAY3_PLANNED_CHIP=Wildcard
python -m day3.run_notebook "$DAY3_NOTEBOOK_PATH" --status-file day3-status.json \
  2>&1 | python -m day3.log_filter | tee day3.log
python -m day3.verify_evidence --output-root "$DAY3_OUTPUT_ROOT"
python -m day3.publish_private --prepare-only --output-root "$DAY3_OUTPUT_ROOT" \
  --plan ROLL --transfer-mode AUTO
```

Use `--resume` with the same notebook, input values and local work/output directories. A complete checkpoint is reused only when the input fingerprint and live evidence still validate. An incomplete run can reuse matching scene MP4s through notebook render fingerprints. A repeat attempt of the same GitHub run can restore a completed delivery checkpoint from the private repository cache and revalidate it before uploading. Incomplete scene checkpoints stay local to the runner.


The **Elite Ownership** field under **Run workflow** starts blank. Paste the full visible text from `https://fpl.team/top/`, including Gameweek, sample size, template XI and bench, seven captains, and current/total chip panels for Top 10k and Overall. Line breaks and flattened text are supported. The paste supplies the slide and its narration for that run; player IDs come from official FPL data. It does not replace official effective ownership calculated from manager picks.

Leave the field blank to fetch the page live. The runner ignores the Drive notebook's saved example text. An explicit incomplete paste fails validation; a paste outside the decision Gameweek or its preceding review Gameweek stops with a request for current data, rather than silently switching sources. The slide and narration retain the actual source Gameweek and sample size. This input does not edit the Drive notebook.

The authentication components are:

| Component | Credentials | Request flow and storage |
| --- | --- | --- |
| GitHub checkout | GitHub's job `GITHUB_TOKEN` | The workflow grants `contents: read`; `actions/checkout` uses the token to fetch the repo. This token is separate from the Google credentials. |
| Drive setup in `day-3.yml` | `GOOGLE_OAUTH_CLIENT_ID`, `GOOGLE_OAUTH_CLIENT_SECRET`, `GOOGLE_OAUTH_REFRESH_TOKEN` | POST a form with `grant_type=refresh_token` to `https://oauth2.googleapis.com/token`. Download the notebook with `Authorization: Bearer <access_token>`. Store the client credentials, refresh token, access token, and expiry in `$RUNNER_TEMP/rclone/rclone.conf`, with mode `0600`. |
| Drive data/state transfer | The same temporary rclone configuration | `vortex-drive` accesses My Drive for notebooks, model inputs, state and output sync. The numbered PNGs and opening, outro and background media are built from the checksum-verified repository assets. Only the configuration path is written to `GITHUB_ENV`. |
| Colab compatibility in [`day3/run_notebook.py`](day3/run_notebook.py) | Runner environment variables | `google.colab.userdata.get(name)` reads the corresponding environment value. The Drive mount shim creates local directories; rclone restores notebook inputs and model state, while the workflow builds media from the repository assets. |
| YouTube in [`day3/publish_private.py`](day3/publish_private.py) | `YOUTUBE_OAUTH_REFRESH_TOKEN`, YouTube client ID/secret, `YOUTUBE_CHANNEL_ID` | `Credentials(token=None, ...)` refreshes through Google's token endpoint. The client ID/secret individually fall back to their `GOOGLE_OAUTH_*` counterparts when absent; the YouTube refresh token has no fallback. The API client retains the access token in memory. |
| Odds benchmark | `ODDS_API_KEY` | The Odds API EPL request uses the key from the environment. |
| Official FPL data | No FPL login credentials | Public bootstrap, fixtures, entry/picks, and event-live reads use HTTP requests. OAuth tokens for Drive/YouTube are not FPL session tokens. |

The YouTube credentials request `youtube.upload` and `youtube.readonly`. `_verify_channel()` calls `channels.list(mine=True)` and rejects a channel other than `YOUTUBE_CHANNEL_ID`. `_upload_video()` explicitly sets `privacyStatus=private` and `notifySubscribers=false`; `_verify_private()` checks the resulting status. Upload metadata and reports contain video/channel information, not OAuth credentials. The repository uses preauthorized refresh tokens; it does not implement an interactive OAuth consent/callback flow or store Google passwords.

References: [GitHub workflow token authentication](https://docs.github.com/en/actions/tutorials/authenticate-with-github_token), [Google refresh tokens and offline access](https://developers.google.com/identity/protocols/oauth2/web-server#offline), and [rclone Drive configuration](https://rclone.org/drive/).

### Completed DEFCON history versus live review

The notebook's canonical FPL snapshot distinguishes `review_gw` (which may be `LIVE/PARTIAL`) from `review_ready_gws` (fully completed events). When the forecast is GW7 and GW6 is still partial, the review can show GW6 while DEFCON's completed history ends at GW5.

The Day 3 runner validates every player's DEFCON cutoff and the complete model-history list against `review_ready_gws`. Player and team cumulative totals use that same history, and the board labels its completed cutoff explicitly. A stale/mixed player cutoff or missing model-history event still stops the run. Once GW6 becomes review-ready, DEFCON must advance to GW6. The patch does not change the model formulas or the live review's gameweek selection.

After applying a runner fix, start a new **Day 3** workflow on `main`. Re-running a failed job retains the old run's source commit.
