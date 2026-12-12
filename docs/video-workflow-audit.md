# FPL VORTEX video workflow audit

Reviewed the [YouTube source](https://github.com/mukundacity-glitch/FPL-VORTEX-YOUTUBE-POST/tree/5efbfd0c68fe35a5c1921c2ea19c9f21cd4aa945) against [MY-FPL-DATA](https://github.com/mukundacity-glitch/MY-FPL-DATA/tree/99bbd5471c3224e43cb50a55d90f6d82e8aa65b6). All changes are local. No workflow triggers, credentials, privacy settings or upload destinations changed.

## Model and presentation changes

| Workflow | Source and decision | Presentation |
|---|---|---|
| Day 1 | Reused the byte-identical MY-FPL-DATA original_day1 adapter for weighted rates, Poisson helpers, minutes distributions and simulated returns. Grouped role history once. | Short Value Board narration keeps all 15 cues, compares captain and deputy, and animates actual and projected points against a common scale. Zero has zero height. |
| Day 2 | Imported the source day2_risk adapter for differential and exposure scores. The pinned notebook supplies base player forecasts. Corrected windows for blanks and doubles and removed unsupported approval language. | Shorter recommendations, explicit ownership denominators and a progress bar timed to speech. |
| Day 3 | The active preview uses the verified MY-FPL-DATA draft. The separate legacy renderer now evaluates DEFCON with the source survival function. Dispersion stays at zero until calibrated. | Preserved 40 seconds at 30 fps. The comparison uses the displayed spread. The legacy player and team scripts are shorter. |
| WC/FH | Kept the existing notebook model. The upstream replay adapter expects a complete squad and Gameweek matrix. | Shortened manual cues and scaled card entrances to the available speech window. |
| xG, DEFCON and game state | The existing notebook produces observed reports. No forecast is substituted for an observation. | Fixed the opening audio reference and split the narration bus for ducking. Three-second idents, frame-aligned holds, steady charts, progress indicators and deduplicated narration. |
| FPL-FDR | Existing independent forecast and graphics pipeline retained. | Full browser export regression passed. |

### Release constraints

The MY-FPL-DATA Topic 3 receipt identifies V3 as a draft without consumer activation. The remaining-season receipt disables production release. Day 1's Phase 10 manual model approval defaults to false. While closed, the Value Board uses its labelled local form, minutes and fixture estimate. When released, it checks approval, edition hash, identity, freshness, deadlines and completeness. A double sums both fixtures once. The board never adds ep_next to Phase 10 values. Invalid approved inputs stop the render. Check modelDiagnostics.forecast_source for the actual path.

The copied original_day1 adapter is the incumbent model. Its SHA-256 is 12b3d2e16c3667b53acc273a6434704947748119eb81748bcb0da53f2341e667. Reusing it prevents drift. No forecast accuracy gain is claimed.

### Voice and runtime

The existing shared WC/FH notebook profiles use Ryan at +7% for body and +16% for intro. These remain unchanged. The xG renderer follows standalone WC/FH Ryan at +4% and −2 Hz, down from +6%. No speech rate increased.

| Synthetic comparison | Before | After |
|---|---:|---:|
| Day 1 Value Board test squad, full versus compact | 343 words | 117 words |
| Day 2 scenes 5 and 6 | 617 words | 209 words |
| Day 3 legacy player | 97 words | 61 words |
| Day 3 legacy team | 83 words | 65 words |
| Day 3 intro | 86 words | 70 words |
| xG fixed timeline versus nine 3-second audio fixtures | 84 s | 47 s |

The xG test used generated tones and test cards. Real speech determines runtime. The Day 1 compact path was previously a fallback. These samples measure individual scripts, not complete episodes.

## Local verification

749 tests passed with no skips across nine suites. Counts were 277 general, 72 Day 1 mathematics, 24 Day 2, 167 Day 3, 75 WC/FH, 115 FDR, 4 data, 8 4K components and 7 intro. Chrome was used for browser checks with FPL_FDR_TEST_BROWSER=1. All 33 Day 1 blocks compiled with top-level await enabled. All 21 Day 2 cells compiled after patching. In 48 test scenarios across four positions, multiple histories and minutes assumptions, each of 1,600 simulated returns matched the baseline.

A Remotion Value Board test frame, Day 3 native 4K test frames and a 1080p30 FFmpeg sequence were checked using synthetic inputs. The FFmpeg output matched the planned duration. No real manager data, live TTS, full production episodes, GitHub Actions jobs or uploads were verified. Google Stitch remained unauthenticated. Review used local code, test fixtures and renderers.
