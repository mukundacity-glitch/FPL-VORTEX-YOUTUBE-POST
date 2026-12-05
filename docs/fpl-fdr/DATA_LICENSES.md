# Source permissions and restrictions

Reviewed 2026-12-04; permission statements are source-specific, not a legal clearance of existing production collection. Source discovery did not expand collection or redistribute raw datasets. The new ingestion API defaults to denial for all registered providers. Unknown permissions remain BLOCKED for new imports.

| Source | Verified condition / permitted next step | Evidence |
|---|---|---|
| User AGENT code | MIT LICENSE; preserve notices and pinned checksum. Does not license upstream football data. | https://github.com/mukundacity-glitch/FPL-VORTEX-AGENT/blob/80e92e3e49ab8d459f25a61cf33e410a1e4745a9/LICENSE |
| FPL | Terms restrict automated extraction and reproduction; public unauthenticated endpoint is not an unrestricted license. No expanded ingestion approved. | https://fantasy.premierleague.com/help/terms |
| Core / ESPN / FotMob | Core maintainer attribution/reuse statement does not settle upstream provider rights; existing verified receipts retained. New copying disabled. | https://github.com/olbauday/FPL-Core-Insights ; exact provider URLs in existing refresh receipts |
| vaastav | Code license reserves data ownership to FPL/Understat. Historical labels only if permission is resolved; exclude xP and ep_this from features. | https://github.com/vaastav/Fantasy-Premier-League/blob/master/LICENSE ; DATA_DICTIONARY.md |
| The Odds API | Current free plan lists 500 credits/month; analytics allowed subject to terms and raw-feed resale restrictions. Existing key absent in verified production run. No quota calls made for inventory. Stage 6 owns quota enforcement. | https://the-odds-api.com/ ; https://the-odds-api.com/terms-and-conditions.html |
| football-data.org | Free plan: 12 competitions, 10 calls/minute, delayed schedules/scores. PL, Championship, UCL, World Cup and European Championship listed free. FA Cup, EFL Cup, Europa, Conference and comprehensive international duty not verified free. No account/token configured. | https://www.football-data.org/pricing ; https://www.football-data.org/coverage ; https://www.football-data.org/client/register |
| StatsBomb / Hudl open data | Selective historical event/lineup coverage; research and attribution/logo conditions. Full LICENSE.pdf must be reviewed for an intended deployment before import. Not a complete current EPL feed. | https://github.com/hudl/open-data/blob/master/README.md ; LICENSE.pdf |
| football-data.co.uk | Fair-use statement excludes commercial/AI training use without appropriate permission. No dataset imported. | https://www.football-data.co.uk/contact.php |
| Official scoring | Documentation only; versioned rules implementation is Stage 9. | https://fantasy.premierleague.com/help/rules |
| Graphics / club badges | Existing user branding and club marks retained under existing usage. No new rights inferred or visual edits made. | fpl_fdr/config.json; fpl_fdr/assets.py |

Provider limits and terms can change; recheck at any later import. No paid service, subscription, new credential, expanded API collector or claim of unrestricted rights was introduced.


## Stage 3

Stage 3 grants no additional data rights. Expanded historical imports remain blocked under the existing registry. Existing production inputs are retained privately in the original evidence folder; no raw historical dataset is committed to the repository. Availability in a user-owned repository is not a licence.
