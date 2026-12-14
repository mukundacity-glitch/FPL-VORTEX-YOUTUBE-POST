# VORTEX MANUAL STUDIO — approved data boundaries

Two primary data providers only: the public official FPL API and the user's
MY-FPL-DATA repository. Media asset hosts are not analytical data providers.

| Domain | Source and policy |
| --- | --- |
| Live player/club identity, availability, cost, selection, transfer counts, observed stats | Official bootstrap-static; preserve original field names, time and units |
| Results and fixture calendar | Official fixtures; provisional matches explicitly labelled |
| Settled historical player returns | Official event/{gw}/live; use checked settlement gate |
| Player history and prices | Official element-summary/{id}; compare verified point-in-time cost records for exact price changes |
| Public manager team | Official entry/{id}, history, transfers and event/{gw}/picks; only available revealed records; no authentication bypass |
| Other managers | Explicit public manager IDs or an identified public league cohort; sample size, GW and methodology required |
| Availability/injury/suspension | Official status, news, news_added, playing chances and relevant disciplinary records; unknown return dates remain unknown |
| Real-world transfers | Official roster/club changes and explicit official confirmation only; do not conflate FPL transfer counts with football transfers |
| Forecasts | MY-FPL-DATA exports/topic3_current/current-predictions.json.gz and receipt.json; existing provenance, schedule, roster, model and freshness gate |
| FDR, team goals/CS and player xPts/xMins/xG/xA/DEFCON | Read verified fields from selected master edition; do not substitute different research kernels or invent missing fields |
| Accuracy, simulation and decision outputs | Selected master model and verified compatible outputs only; report historical evaluation sample/cutoff and distinguish model probability from market odds |

The inspected master consumer catalog labels remaining_season/latest.json.gz
as a separate research kernel, not the selected V3 model or bookmaker odds.
Its inspected receipt dated Dec 10, 2026 targets GW15. The price preview is
dated Dec 1, 2026. Neither is a valid current replacement for the topic3
edition inspected Dec 14. Do not treat archived previews, charts or research
estimates as today's figures.

Stage each source once and keep exact identities and units; distinguish actual
vs forecast, season totals vs per-match values, official FPL FDR vs VORTEX
FDR, model clean-sheet probabilities vs bookmaker odds, and price predictions
vs observed price changes. Price change intervals require a baseline from
the same season. No baseline means unknown, not zero. Historical-only scenes
must not require a current forecast. Missing optional data are explicitly
unavailable; missing required fields block only dependent scenes/videos.

Public repository: never commit manager-specific payloads, private scripts,
credentials or unpublished videos. Manager records are local run inputs;
avoid public logs/artifacts and private-account access. Do not generate or
publish other managers' private plans. No paid sources or changes to upstream.

Implementation status: snapshot.py stages official roster/fixtures/settled
history and canonical forecasts; observations.py adds pure price comparison
and on-demand public manager/player fetch helpers. These helpers are not yet
connected to a production workflow. Persistent price history, full scene
registry, simulation/optimizer adapters, publishing and live rendering
remain to be implemented and verified.
