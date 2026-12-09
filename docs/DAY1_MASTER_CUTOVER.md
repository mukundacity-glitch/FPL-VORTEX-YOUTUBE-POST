# MY-FPL-DATA cutover audit: Day 1 is the only writable consumer

## Status: selected V3 integration blocked upstream

The [master consumer catalog](https://github.com/mukundacity-glitch/MY-FPL-DATA/blob/main/consumer/consumer.json) currently marks selected V3 `not_released_by_this_contract`. The private remaining-season export is explicitly research and uses a different player model. The previously verified 3,395 selected V3 player-fixture rows were mathematical replay on pinned historical inputs, not current forecasts. A fresh official comparison rejected the archived forecast for age and changed official prices and availability. The audited availability adapter on MY-FPL-DATA PR #3 does not generate or release the complete live prediction bundle.

This Day 1 commit is a **containment and diagnosis change, not a full cutover**. The standard job resolves the catalog on every run, pins the exact commit, verifies the catalog's Git blob and supported schema, and stops before the old notebook, Value Board, renderer, OAuth or upload. It refuses stale/absence by not accepting any research snapshots as a substitute. An affirmative future catalog alone also cannot unlock rendering: the two Day 1 forecast consumers still have to be replaced and tested. The special official-results review/season/blank boundary path is unchanged. There is no new dependency, source, paid work, secret, data write or live dispatch. The local implementations remain in source/Git history pending proof of a compatible replacement.

## Day 1 existing paths and what must replace them

| Path | Existing behavior | Canonical replacement / verification |
|---|---|---|
| `.github/workflows/day-1.yml` → `1_final_day1.py` | Standard notebook computes local phases before presentation. The MY-FPL-DATA packet supplies approved design/voice and eligible observations only. | Present approved per-fixture/player-gameweek/3–5 GW forecasts and team-fixture FDR/probabilities directly from one exact released edition, never execute local model phases. |
| `vortex/day1_value_render.py` + `day1_value_live.py` + `day1_value_board.py` | Separate xPts formulas and squad, XI, captain and bench selection. | Consume released decisions and picks tied to the same forecast hash and actual manager inputs; omit unavailable outputs rather than substituting heuristics or labelling generic picks personal. |
| Official readiness/review + approved media/configuration | Official FPL checks gameweek/deadline; shared presentation and WC/FH Ryan already pinned in standard runner. | Preserve official deadline cross-check and operational behavior. Tie published observations, scoring rules, font/colour settings and voice config to the verified edition manifest at the real cutover. |

Minimum release gates: production-approved manifest, immutable repository/commit and bundle digests, compatible model/schema/configuration, current official season/GW/deadline, verified original generation and data cutoff, and unique, complete fixture/player/horizon/decision joins. Actual and forecast rows must stay separate. Compare all consumed tables on one frozen input and inspect a full non-publishing preview, including both old forecast seams, before removing those paths and unblocking the standard job. Do not infer missing 8-GW player values, manager picks, or calibrated probabilities from shorter horizons or research. Rollback must use a compatible verified canonical edition.

## Other accessible FPL repositories: read-only inventory

Nine accessible distinct repositories were identified. “Partial” describes source intake only, not verified publishing.

| Repository | Evidence and status |
|---|---|
| [MY-FPL-DATA](https://github.com/mukundacity-glitch/MY-FPL-DATA/blob/main/consumer/consumer.json) | Canonical producer for observed stats/design and labelled research. Selected V3 release blocked; no writes authorized here. |
| [FPL-VORTEX-YOUTUBE-POST](https://github.com/mukundacity-glitch/FPL-VORTEX-YOUTUBE-POST/actions) | Day 1 is partial, standard forecast cutover blocked. Day 2 is partial (observations/design/Ryan); Day 3 and WC/FH remain notebook-based; FDR uses its own incumbent package; xG/DEFCON uses official/FotMob and pinned notebook evidence. All workflows except Day 1 read-only. |
| [FPL-SHORTS-1](https://github.com/mukundacity-glitch/FPL-SHORTS-1/blob/main/tiktok/day1_video1/build_episode.py) | Reviewed forecast lane uses official recent facts and the FPLVORTEX website archive, not verified master forecasts. |
| [Telegram-Bot](https://github.com/mukundacity-glitch/Telegram-Bot/blob/main/vortex/editorial_inputs.py) | Official data and local/optional trusted model inputs; no selected V3 verified. |
| [Vortexnews-bot-Xpost](https://github.com/mukundacity-glitch/Vortexnews-bot-Xpost) | Direct FPL/FotMob confirmed news; copies validated Telegram posts to X. Mirror is transport, not a forecast engine. |
| [Vortex-Injury-Price-Discord](https://github.com/mukundacity-glitch/Vortex-Injury-Price-Discord/blob/main/src/price_change_bot.py) | Direct official injury data, LiveFPL prices and a separate heuristic; not verified master intake. |
| [fpl-site](https://github.com/mukundacity-glitch/fpl-site/blob/main/DATA_SOURCES.md) | Incumbent YouTube FDR, independent source history and site projection path; not a verified selected V3 consumer. |
| [FPLVORTEX](https://github.com/mukudahal/FPLVORTEX/blob/main/docs/MODEL_SPEC.md) | Separate website TypeScript model and immutable forecast archive; not a verified selected V3 consumer. |
| [FPL-VORTEX-AGENT](https://github.com/mukundacity-glitch/FPL-VORTEX-AGENT) | Orchestration/evidence tooling; a production selected V3 connection was not found in the reviewed entrypoints. |

## Verification

Run `python -m unittest discover -s tests -p 'test_day1_master_readiness.py'` for fixed revision, integrity, missing credentials/transport, unapproved/unsupported contract and authorization ordering. Run the Day 1 runner-diagnostics and boundary-workflow contract tests for private logs and safe phase/category. These tests and the real catalog check exercise a **blocked Run**, not fresh forecasts or a successful video. Do not represent any file or media as generated with the master V3 forecast on the basis of these tests.
