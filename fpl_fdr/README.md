> Production now uses one combined FDR-XG -DEFCON-DATA workflow and a 19-board pack. See [the complete output/delivery contract](../xg_reports/README.md). Install both `fpl_fdr/requirements.txt` and `xg_reports/requirements.txt` for combined generation. The existing FDR engine and local commands below remain supported.

# FPL-FDR

Separate Python workflow for VORTEX fixture research and export. Existing WC/FH,
Day 1/2/3, squad selection and publishing workflows are unchanged. No X posting
code or X credentials are used.

## Assumptions and decisions

- Official event deadlines determine the season. Clubs and badges are joined by
  stable official identities, not spreadsheet row positions.
- Team league points and player FPL points are different targets. Expected team
  points are `3 P(win) + P(draw)` and cannot exceed three per fixture.
- Current VORTEX means the checksum-pinned WC/FH Day 3 fixture engine, not the
  inconsistent FDR_2026 workbook. The workbook's producer and a complete archive
  of its original forecasts have not been supplied.
- Three coordinated views are exported: full-season FDR, rolling eight-GW
  projections, and the all-competitions calendar. Every board is 7680×4320
  and keeps all clubs together.
- Blank assignments are automatic. An event-null fixture makes its team's blanks
  provisional; causes are `OTHER/unknown`, never guessed from the calendar.
- The new model is a challenger, not an automatic claim of improvement. Research
  selection requires a positive lower paired-bootstrap CS log-loss gain, at least
  100 fixtures, at least 1% relative gain and no material goal-RMSE regression.
- Market and availability overlays are separately labelled. Their historical
  effect is unmeasured without historical point-in-time feeds.
- Confirming a top-10k rank advantage requires a squad-decision backtest with
  transfers, hits, captaincy, chips, minutes and ownership. FDR alone cannot
  guarantee that outcome.

## Backtest before deployment

1. Reconstruct unchanged WC/FH forecasts at each official GW deadline. Restrict
   raw match evidence before that cutoff and remove current injury fields.
2. Evaluate all completed fixtures on identical targets. Retrospectively revised
   xG is a limitation; these are not original archived predictions.
3. Fit the challenger separately for each GW using only previous evidence. Fit
   CS Platt calibration only on **earlier-fold out-of-sample predictions**.
4. Report MAE/RMSE for goals, binary CS Brier/log loss, calibration bins, home/away
   signed goal bias, rating/goal/league-point Spearman correlations and expected
   versus actual league-point rank correlation. Bootstrap paired CS-log-loss
   differences by GW, not individual team rows.
5. Select conservatively, then collect original pre-deadline forecasts in the
   persistent Drive ledger for future evaluation. Genuine archived results are
   reported separately, including the count of missing historical forecasts.

The first 130-fixture, GW1–13 replay is recorded in `INITIAL_BACKTEST.md` and
`INITIAL_BACKTEST.json`. The calibrated challenger did **not** improve the
incumbent: goal RMSE 1.1678 versus 1.1605; CS log loss 0.5788 versus 0.5780.
The code correctly retained VORTEX. The confidence interval includes no gain.
Do not retune on this evaluation set and describe it as independent confirmation.

## Maths and data flow

```text
Official bootstrap / fixtures / flagged-player summaries
                  + checksum-pinned WC/FH source and verified FPL Core archive
                  + fresh bookmaker 1X2 and totals
    -> schema validation, identity matching, TTL cache and source timestamps
    -> deadline-based VORTEX replay and time-decayed challenger estimation
    -> before/after metrics and conservative selection
    -> availability importance and fresh-market overlay
    -> one coherent joint score distribution per fixture
    -> goals, CS, W/D/L, expected league points, A/D FDR, swings and GW counts
    -> three HTML views, 16:9 master/detail PNGs, XLSX and X captions
    -> verification, annual replacement Drive delivery and persistent forecast ledger
```

The challenger estimates four log-strengths per club: home/away attack and
home/away defensive weakness, plus home/away league intercepts. For a home team
`h` against away team `a`:

`log(lambda_h) = intercept_h + attack_home[h] + weakness_away[a]`

`log(lambda_a) = intercept_a + attack_away[a] + weakness_home[h]`

Its likelihood uses a 65% xG / 35% goals training response where verified xG is
available; missing xG falls back explicitly to observed goals. This is a
regularised quasi-Poisson strength fit, not an exact Bayesian posterior on xG.
Gaussian penalties shrink teams to league priors and venue effects toward each
other. Promoted priors use 0.82 attack / 1.18 defensive weakness. These are
overrideable assumptions. Evidence weights decay with a 120-day half-life;
red-card matches receive a 0.35 weight rather than silently disappearing.

Dixon–Coles rho is then estimated on actual score outcomes. Its four low-score
corrections must remain positive; fixture-specific support constraints are
applied before constructing the distribution. Tail truncation is bounded and
the score matrix is normalized. W/D/L, goal means, CS and team points all come
from that same matrix.

Platt CS probabilities are reconciled into a valid joint distribution by
iterative proportional fitting. Goal means and W/D/L are recomputed afterward.
The challenger calibrator is never applied to the retained baseline because it
was trained on a different model's out-of-sample probabilities.

### Market odds

Reads `ODDS_API_KEY` only from the environment. Provider: The Odds API v4,
`soccer_epl/odds`, `h2h,totals`, UK region. Power de-vig solves
`sum((1/decimal_odds)^k)=1`, separately for each complete market. Exact club
names/verified aliases and kickoff match the official fixture. Market or book
timestamps older than 15 minutes, in-play events and incomplete 1X2/totals are
rejected. Median bookmaker probabilities are reconciled and fitted to two goal
rates; poor fits receive zero weight.

Default maximum market weight is 0.35. Applied weight is
`0.35 * 8 / (8 + min(home_effective_matches, away_effective_matches))`.
This conservative decaying weight is a judgement default, **not** a validated
optimum. Model and market **joint distributions** are mixed. Historical odds
were not supplied, so no market-assisted historical improvement is claimed.

### Availability, rotation and rest

Official chances are graded probabilities, not binary injury flags. Player
importance uses season minutes, position-shrunk xGI and, for flagged established
players, the last six element-summary appearances. Defence uses a minutes and
position proxy. The default assumes replacements retain half the lost output,
with bounded total effects. These causal multipliers remain unvalidated.
Missing summaries fall back to season data. A missing chance uses the explicit
status prior in config. News text and `news_added` remain provenance, not an
unreliable automatic press-conference parser.

Availability applies only to the next unexpired deadline, not indefinitely to
every future fixture. Unknown recovery dates do not become invented return
dates. At season start, insufficient minutes can leave importance unavailable
and the team effect neutral. Complete all-competition rest/travel/lineup feeds
are absent, so those adjustments are explicitly marked unavailable and are not
applied. ESPN incident matching in the incumbent is not a complete travel feed.

### Absolute scale

Attack FDR is 1 for xG ≥2.00, 2 for [1.65,2.00), 3 for [1.30,1.65), 4 for
[1.00,1.30), and 5 below 1.00. Defence FDR uses CS ≥50%, ≥38%, ≥27%, ≥17%, and
below 17% respectively. Equality belongs to the easier band. Overall is the
mean of attack/defence labels, so it can take half-steps. It is a planning
summary, not a calibrated probability. Black fill is used except overall
FDR ≥4 (red/white). HTML offers separate attack/defence views and corresponding
sort order. Absolute thresholds avoid per-season quantile drift.

Double GWs stack every fixture and each forecast; goals combine by addition.
Average FDR and CS are per fixture, excluding blanks; total projected goals span
the displayed range, with real blank zeros. No combined CS probability is implied.
Blank/unassigned states are explicit; congested double/triple weeks paginate clubs
when necessary. Full-season averages use remaining fixtures only.

## Updated files and replacement scope

Update the existing `fpl_fdr` package and its workflow. Other app workflows are preserved.

| File | Responsibility |
|---|---|
| `.github/workflows/fpl-fdr.yml` | 12-hour/manual refresh, tests, artifacts and failure issue |
| `config.json`, `config.py` | Tunable parameters and validation |
| `feeds.py`, `source.py`, `normalise.py` | Cached official data, verified VORTEX source and matched archive |
| `baseline_audit.py`, `backtest.py` | Incumbent replay, challenger comparison and calibration curves |
| `strength.py`, `probabilities.py` | Regularised strengths, Dixon–Coles and coherent probabilities |
| `availability.py`, `odds.py` | Availability importance and fresh de-vigged market blend |
| `calendar.py` | DGW/BGW detection, schedule changes and fixture swings |
| `assets.py`, `render.py`, `style.css` | Original branding, HTML, screenshots and captions |
| `excel.py` | Native XLSX, club images, frozen columns, source rows and live average formulas |
| `drive.py` | OAuth, scoped folder identity, overwrite-by-ID and checksum readback |
| `pipeline.py`, `__main__.py` | Orchestration, run summary and sanitized errors |
| `tests/` | Numerical, failure, calendar, saved-payload and XLSX checks |
| `requirements.txt` | Isolated Python dependencies |

## Setup and run

Repository Actions secrets reuse the existing names:

- `ODDS_API_KEY`: the existing The Odds API credential.
- Either `GOOGLE_DRIVE_OAUTH_JSON` (authorized-user JSON), **or all three**
  `GOOGLE_OAUTH_CLIENT_ID`, `GOOGLE_OAUTH_CLIENT_SECRET`,
  `GOOGLE_OAUTH_REFRESH_TOKEN`.

The Google grant needs Drive read/write scope and the Drive API enabled. A
YouTube-only refresh token is insufficient. Connector credentials are not
copied into Actions and secret values are never committed or printed.

Optional repository variable `FPL_FDR_FOLDER_ID` can identify an existing parent
folder. If omitted the workflow finds/creates `FPL-FDR` in My Drive. Files use:

```text
FPL-FDR/
  2026/
    01-full-season.html, 01-full-season.png, 01-full-season-page-*.png
    02-rolling-8.html, 02-rolling-8*.png
    03-rolling-schedule.html, 03-rolling-schedule*.png
    FPL-FDR.xlsx, FPL-FDR_SOURCE.zip, FPL-FDR_FULL_CODE.md
    *-caption.txt, *-hashtags.txt, captions.csv
    forecasts.json, backtest_report.json, BACKTEST.md
    state.json, manifest.json, publication.json, run_summary.json
  2027/  # created on the first calendar-2027 run; stable names replaced here
```

```bash
python -m pip install -r fpl_fdr/requirements.txt
python -m playwright install --with-deps chromium
python -m unittest discover -s fpl_fdr/tests -v
python -m fpl_fdr --output fdr-output --cache .fdr-cache
# With existing Google OAuth exported:
python -m fpl_fdr --output fdr-output --cache .fdr-cache --publish
```

`python -m fpl_fdr --snapshot /path/to/audit-snapshot` replays saved official
payloads and a verified archive, excludes current odds requests and labels that
limitation. `--config` selects an explicit alternative config. No built-in
HTTP server is exposed: the machine-readable data contract is the exported
`forecasts.json`; an existing app can serve it as `/api/fdr` without recomputing
the model in a browser. No endpoint is claimed deployed here.

The workflow cron is exactly `0 */12 * * *` (UTC). GitHub scheduling is
best-effort rather than an exact-time SLA. Manual runs use **Actions → FPL-FDR →
Run workflow** after the workflow reaches the default branch. PRs run tests only
and receive no publishing credentials.

## Failure behaviour and verification

- Schema-invalid/HTTP-failed payloads never replace the last-good cache. Eligible
  stale data retains its source time and a visible stale state. Over-age or
  missing essential model inputs fail rather than generate invented forecasts.
- Optional news/odds failures produce an explicit model-only output and summary
  warning. A market error cannot expose a credential-bearing URL in logs.
- Current-season fixture coverage must reconcile before model output is used.
- Cache eviction does not lose the permanent ledger: it is restored from the
  current or previous calendar year's Drive `state.json` for the matching season before publication.
- Existing exact folders/files are reused; ambiguous duplicate names fail closed.
  Exact generated filenames in the dedicated annual folder are authorised for
  replacement, including connector-created files. Every upload has MD5 readback.
  Obsolete files from the prior publication manifest are trashed only after all
  replacements succeed. A partial failed batch can leave mixed generations;
  inspect manifest checksums and the final publication receipt.
- Failure generates a sanitized summary and an `[FPL-FDR] Refresh failed` issue.
  GitHub's own Actions notifications follow the account's notification settings.
- Local tests do not verify repository secrets or a successful scheduled run.
  Actual Drive and odds authentication are only verified by a real Actions run.
- Model and source versions/hashes accompany outputs. The pinned extractor can
  discover future seasons automatically, but missing future upstream archives,
  schema changes or unresolved club aliases intentionally fail closed.

Primary method/source references:
https://academic.oup.com/jrsssc/article-abstract/46/2/265/6990546
https://the-odds-api.com/liveapi/guides/v4/
https://fantasy.premierleague.com/api/fixtures/

## Version 1.1 annual replacement and schedule setup
Only these three presentation views are now emitted: `01-full-season.html`,
`02-rolling-8.html`, `03-rolling-schedule.html`. Current PNGs/captions use the same
stable stems. The three published PNGs are 7680×4320.
All are 16:9. Club pagination handles tall double-GW and schedule rows.
Excel has the three views plus Fixture data, Calendar and Backtest audit tabs.

Drive is **FPL-FDR/YYYY**, with calendar year in America/New_York, not football
season, GW or run timestamp. Filenames are replaced in place. A publication
manifest identifies obsolete generated pages for recoverable Trash removal only
after new uploads pass checksum readback. Do not put unrelated same-named files
in this dedicated generated-output folder. `FPL_FDR_FOLDER_ID`, if set, must
identify the top-level **FPL-FDR** root, not a year or former dated subfolder.
Existing connector-created files with exact generated filenames are adopted and
marked on first update. A failed Drive batch can leave some replaced files and
some previous files: Drive is not transactional. `manifest.json` and the final
`publication.json` receipt identify a complete generation; never claim atomicity.

The workflow remains `0 */12 * * *` UTC plus manual dispatch. Existing odds and
OAuth secret names are unchanged. No social publishing is added. No new library
is required for this update.

### Optional complete schedule input

Set repository variable `FPL_FDR_SCHEDULE_URL` to a maintained HTTPS JSON endpoint
without authentication/query strings. Do not put credentials in this URL. An
internal relay can authenticate to a third-party provider using secrets privately.
No such provider has yet been identified in this project: default output is
explicitly PL-only. Dates, fixtures and international windows are never guessed.
The feed must refresh within 24h, use exact current FPL `short_name` values and
supply provenance. A valid envelope has this **schema**, not example match data:

```text
as_of_utc: timezone-aware timestamp
events: list of
  id: stable unique event ID
  type: EUROPE | FA_CUP | LEAGUE_CUP | CHAMPIONSHIP | INTERNATIONAL | BREAK
  team_codes: exact affected FPL club codes
  start_utc: timezone-aware timestamp
  end_utc: optional zoned timestamp >= start
  venue: H | A | N (required for club matches)
  opponent: optional verified opponent label
  source: source URL or provider name
complete_club_coverage: optional list of
  team_code: exact FPL code
  from_utc: start of verified complete all-club-competition coverage
  through_utc: end of coverage
  source: source URL/provider
```

Only a bounded completeness assertion permits `ALL CLUB` rest labels. International
duty is displayed separately and never resets whole-club rest. Rest is fractional
kickoff-to-kickoff days, not recovery after final whistle. A <3d flag is congestion
risk information; there is no unvalidated numeric rotation or goal adjustment.
Actual confirmed lineups/pressers/player travel still need reliable separate data.
See `RESEARCH_AND_DESIGN.md` for the source review, all 13 observed gaps, layout
specification, assumptions, data limits and why the candidate model is retained
only if the rolling backtest selection gate actually passes.

## Light editorial edition (2.0)
The PNG/HTML presentation now uses a pale blue canvas and club column, circular original club badges, bold sans-serif statistics, rounded green/cyan/grey/raspberry cards, and grouped gameweek headers. The official league roster is always taken in full; no club is removed to fit a graphic. If content overflows, export increases resolution in 16:9 increments up to 7680 pixels wide and fails closed rather than splitting clubs. The three existing view filenames are retained, with 04-favourable-runs, 05-projected-goals and 06-clean-sheet-odds added. Native workbook sheet structure remains unchanged. Raw model and forecast values are not modified. Display rounds FDR to one decimal, goals to two decimals, CS to whole percentages; exact ties round toward the lower number, and goals 1.01–1.09 are assigned to the lower (grey) band. Black text on green/cyan/grey; white on red. All-club competition coverage still depends on the verified supplemental feed. The twelve-hour refresh and Drive publication remain unchanged.

## Approved VORTEX background (2.1)
The exact user-uploaded cyan 1536×864 PNG is retained at FPL-FDR/VORTEX_BACKGROUND_TEMPLATE.png in Google Drive, outside year-specific generated outputs. Production fetches the configured Drive file ID with existing OAuth and validates its pinned SHA-256 before publication. No substitute is used. For offline builds, set FPL_FDR_BACKGROUND_TEMPLATE to the original PNG or place it in the assets cache under the configured name. The original artwork provides both logos and the social footer; the heading is centered between the logos, with content confined to the clear area. No generated or reconstructed logos. Darkened green #25B74B, cyan #46BFD1, grey #D0D5D8 and raspberry #8B2054 retain the four previously agreed metric thresholds and foreground rules.
Sheet 01 shows all 38 GWs plus average remaining FDR. Sheet 02 is ranked by ascending unrounded average FDR and shows average FDR, projected goals and CS probability per played/scheduled fixture in the displayed window, excluding blanks. Double GWs contribute two fixtures. Sheet 03 is the weekly schedule and rest intervals, 04 favourable runs, 05 goals, 06 CS, 07 chronological all-competition match-date matrix, 08 daily known-match recovery timeline. Calendar uses verified dates only; no unknown cup/Europe opponents are invented. Timeline bands describe gaps between known match dates (not measured hours or confirmed all-competition recovery). All 20 official clubs remain on each export; the 16:9 canvas expands when needed. Native workbook keeps its existing six tabs, with rolling projected-goals summary changed to AVERAGEIFS to match the graphics.

## Final presentation contract (2.2; supersedes previous presentation descriptions)
Only three PNG/HTML FDR boards are exported: 01-full-season (all 38 GWs plus AVG remaining FDR), 02-rolling-8 (eight GWs, sorted easiest average FDR first, with AVG FDR, AVG CS %, AVG GOALS), and 03-rolling-schedule (next eight GWs chronological known all-competition fixtures). No separate goals, clean-sheet, favourable-run or recovery PNGs, no season companion pages. Model calibration plots and the workbook/data audit files are retained as diagnostics, not extra presentation boards. Every fixture card shows opponent [H/A], FDR, CS %, projected goals, in that exact top-to-bottom order where applicable. Each metric keeps its existing colour thresholds independently. Competition cells display a three-letter opponent code, venue if known and short competition code; their fill means competition, not difficulty. PL fixtures use the normal FDR band; non-PL FDR is not fabricated. A provider-supplied opponent code takes precedence over a deterministic three-character abbreviation. Missing cup/European fixtures are not invented. The native XLSX remains an audit workbook with three planning and three supporting tabs; its third tab remains the weekly schedule. Model and evidence-gated selection code, background template, Drive delivery and twice-daily schedule are unchanged. The owner may manually dispatch the workflow after reviewing/merging this PR.

## Forward accuracy safeguards
Every live refresh runs the original VORTEX and the existing calibrated challenger in parallel with identical available inputs. Timestamped compressed evidence is written outside the annual replacement folder at FPL-FDR/FORECAST-EVIDENCE/<season>/, including matched raw input, official snapshots, availability, odds, schedule, source receipts and both predictions. The compact state index scores actual completed matches in four pre-deadline horizon bins (0–2, 2–7, 7–28, 28–56 days); it retains the latest valid prediction per bin without pooling duplicate forecasts. Stale runs are archived but excluded from the promotion index. Rescheduled match identities are excluded. Every refresh reports horizon-specific goals errors, CS Brier/log loss, calibration and the original/continuous/official FDR rank benchmark when official ratings are present. A challenger cannot replace the original without passing both the reconstructed backtest and actual paired forward gates in both short horizons: at least 100 fixtures and ten GWs per horizon, at least 1% CS log-loss gain, positive lower paired 95% bound, non-worse CS Brier, and goals RMSE tolerance 0.02. No parameter or rating equation was changed. Forecast evidence is retained indefinitely subject to Drive storage; the scoring index is season-scoped. Reconstructed replays do not produce new live evidence. data_quality.json reports source gaps and forward_validation.json reports the decision. Unvalidated player XI, goalkeeper, fatigue, cross-league and player FPL-point research remains disabled; the system does not invent missing competition events or claim validated player-level accuracy. The GitHub schedule remains 00:00/12:00 UTC plus manual runs and FDR-only main pushes. The three approved presentation boards remain unchanged.

## Stage 7: automatic supplemental fixture collection

If a validated maintained schedule feed is unavailable, use the existing ODDS_API_KEY to discover active competitions and retrieve upcoming event listings (not odds) for UCL, UEL, UEC, FAC and EFL. Both discovery and event endpoints have zero usage-credit cost according to The Odds API v4 documentation. No new secret is required. Exact official club identities and explicit aliases only; H/A is the provider-designated side, not a certified physical venue. Each matched club gets an opponent-specific entry. Provider listings may omit fixtures, especially distant rounds, and do not establish complete club coverage, international duty or historical fatigue. Empty or failed sources do not prove REST. Stage 7 remains partial pending actual production verification and complete source coverage. Keep the fixture data for the team's private analytical use; do not redistribute raw feeds as standalone data products. See https://the-odds-api.com/liveapi/guides/v4/ and https://the-odds-api.com/terms-and-conditions.html.


### Approved 8K template

All three board PNGs (full season, rolling eight, and all competitions) are 7680 × 4320. The checked-in PNG named in `presentation.background_template_name` is the master. Its SHA-256 is checked before use; the few pixels of edge padding bring it to exact 16:9 without cropping. Both logos and the footer are embedded in that artwork. The repository always wins over the optional `FPL_FDR_BACKGROUND_TEMPLATE` path or the local cache, which must match the same approved checksum. Google Drive is still used for delivery and evidence but no longer supplies branding.

## Current production presentation and model policy

Only the existing VORTEX incumbent generates production forecasts, based on the matched GW1–14 comparison. Automatic promotion and new live challenger forecasts are disabled; old research archives are preserved. On each run the official FPL fixtures and bookmaker feed are requested anew, the incumbent replay is recalculated, and verified archived pre-deadline predictions are scored separately. The existing market weight, availability adjustments and FDR equations are unchanged. Missing/stale/rejected market quotes are marked model-only, never fabricated.

Three original-brand 7680×4320 presentation boards: full-season FDR (all 38 GWs), next-official-deadline rotation FDR (fixture, projected goals, CS probability and known rest, final average FDR), and all-competitions calendar (each club's next six known dated matches from tomorrow ET, incomplete feeds disclosed). All rank by the average displayed eligible FDR; no numerical rotation penalty is invented. One tabbed HTML dashboard is refreshed at the same filename each run, with independently sortable headers and fixture detail. Official FA fixtures plus independent ESPN scoreboard listings supplement the odds-provider events; dates and kickoff times are in distinct colors, and cup trophies are displayed on non-PL cup cards. The highlighted two-line footer discloses calculation, replay W/D/L match rate and error, verified live match rate when available, and accepted market timestamp/coverage.

Annual FPL-FDR/YYYY contains seven managed presentation files: three PNG, one standalone FPL-FDR.html with three independently interactive tabs, and three caption TXT files (exactly three hashtags inside each). The dashboard embeds the generated PNGs so its Share control works offline after downloading. Native file sharing depends on browser/device support; fallback is download PNG, copy caption, and open the X composer. The Drive preview may block scripts; open the downloaded HTML in a browser. A shared URL is only usable if the recipient has access. The file is regenerated under its stable name at each refresh. Prior managed exports move to internal evidence only after verified delivery. Model forecasts, manifests, research and receipts remain in the existing GitHub Actions artifact/internal evidence for consumers. The existing twice-daily workflow and manual trigger remain unchanged.


## Additive six-gameweek intelligence upgrade (stages 1–8)

The three original boards and filenames remain. A fourth board, `04-pl-six-gw.png`,
has its own caption and dashboard tab. It starts at the next official deadline
after the forecast information timestamp and covers six consecutive GWs (or the
remaining season). It excludes non-PL matches and preserves blanks and doubles.
The annual folder now has nine managed presentation files, not seven. The HTML
dashboard has four tabs; original 8K branding and twice-daily schedule remain.
The overall capture is the downloadable graphic; attack and defence are
interactive views. The share dialog discloses this distinction.

- Projected goals = sum of fixture goal expectations; expected clean sheets =
  sum of fixture CS probabilities. The latter is an expected count, not the
  probability of at least one clean sheet. Colours use per-fixture averages.
- `rolling_live_accuracy.json` records 5/10 settled-GW windows, with coverage
  and error statistics from verified original predictions. The board shows
  the 10-GW result when available. This is not an origin-based six-GW accuracy
  test. A reconstructed replay is never counted as live performance.
- `provider_benchmark.json` compares original official FPL difficulty against
  VORTEX on matching outcomes. Copilot and FPL Review lack authenticated
  historical forecasts and remain unscored.
- `congestion_validation.json` reports observed-minus-expected goals and CS
  rates by pre-deadline rest exposure with complete club coverage. Requires
  30 team observations in each group before a contrast is displayed.
  This is observational and does not fit or apply a fatigue coefficient.
- Per-match 80% equal-tail conditional goal outcome intervals use the final
  score distribution, including any accepted market blend. The actual
  discrete interval may contain more than 80% mass. `interval_coverage.json`
  measures empirical coverage only from original archived intervals. These
  are not parameter confidence intervals or independently calibrated ranges.

No changes to incumbent equations, promotion policy, forecast model identity,
other content workflows, credentials, or schedules. Evidence-dependent
conclusions remain unavailable until verified observations exist.


## Fifth board: market-implied goals and clean-sheet intelligence

`05-market-intelligence.png` and its caption are included in the existing
annual delivery; the dashboard now has five tabs and eleven managed files.
The two ten-team panels are ranked by market-implied projected goals.
The third panel lists each official next-deadline PL fixture once, home first,
with its modal scoreline. Blank/double rounds follow the official schedule.
All artwork and fill bands use the established VORTEX presentation.

This board reuses the existing `ODDS_API_KEY` collection; no second odds request,
new secret, paid endpoint, or VORTEX strength prior is used. The original
de-vigged bookmaker 1X2 and 2.5-total consensus is fitted independently to
Poisson goal rates with zero team-model regularization. Goals, clean-sheet
probabilities and modal scoreline derive from that single fitted distribution.
Missing, stale or rejected quotes display unavailable values rather than
incumbent estimates. The displayed scoreline is not a quoted correct-score
market or a guaranteed outcome. The analytical X caption is generated from
the actual accepted quotes; the existing three hashtags remain within 280
characters. The current schedule and other production workflows are unchanged.
