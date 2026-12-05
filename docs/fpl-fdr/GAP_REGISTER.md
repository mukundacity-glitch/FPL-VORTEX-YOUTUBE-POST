# FPL-FDR permanent gap register

All 69 audit findings are recorded in [the structured register](evidence/GAP_REGISTER.json), including original weakness, current condition, priority, data/provenance, status, validation, remaining limitation, acceptance and evidence. Stage 1 does not mark later mathematical work complete. Transfer and captaincy engines are outside the user’s scope.

| # | Component | Current condition | Status |
|---|---|---|---|
| 1 | Time decay | Fixed 120-day half-life. | PARTIAL |
| 2 | xG versus goals weighting | Fixed 0.65 xG weight. | PARTIAL |
| 3 | Home advantage | Venue priors and regularization; dynamic effects unvalidated. | PARTIAL |
| 4 | Opposition adjustment | Opponent strength fitting exists; comprehensive ablation not found. | PARTIAL |
| 5 | Manager changes | No verified integrated FDR implementation; research or later-stage work remains. | NOT STARTED |
| 6 | Transfers | No verified integrated FDR implementation; research or later-stage work remains. | NOT STARTED |
| 7 | Team chemistry | No verified integrated FDR implementation; research or later-stage work remains. | NOT STARTED |
| 8 | Goalkeeper PSxG | No verified integrated FDR implementation; research or later-stage work remains. | NOT STARTED |
| 9 | Finishing skill | xG/goals mixture; no validated finishing persistence. | PARTIAL |
| 10 | Defensive structure versus GK | No verified integrated FDR implementation; research or later-stage work remains. | NOT STARTED |
| 11 | Set pieces | No verified integrated FDR implementation; research or later-stage work remains. | NOT STARTED |
| 12 | Penalties | Penalty-related player fields; no verified team event process. | PARTIAL |
| 13 | Red-card timing | Fixed red-card downweight 0.35; ESPN timing sourced by incumbent. | PARTIAL |
| 14 | Score effects | No verified integrated FDR implementation; research or later-stage work remains. | NOT STARTED |
| 15 | Goal distribution alternatives | Dixon–Coles Poisson; alternatives not compared. | PARTIAL |
| 16 | Dixon–Coles | Four-cell Dixon–Coles correction and bounded rho in challenger. | VERIFIED COMPLETE |
| 17 | Rotation | Availability exists; validated rotation predictor absent. | PARTIAL |
| 18 | Replacement quality | Replacement fraction fixed at 0.5. | PARTIAL |
| 19 | Player interactions | No verified integrated FDR implementation; research or later-stage work remains. | NOT STARTED |
| 20 | Strength evolution | Exponential decay; future state-space model absent. | PARTIAL |
| 21 | xMins distribution | Recent minutes heuristic; full distribution unvalidated. | PARTIAL |
| 22 | xStarts | No verified integrated FDR implementation; research or later-stage work remains. | NOT STARTED |
| 23 | Player xG share | No verified integrated FDR implementation; research or later-stage work remains. | NOT STARTED |
| 24 | Player xA share | No verified integrated FDR implementation; research or later-stage work remains. | NOT STARTED |
| 25 | Player xCS | No verified integrated FDR implementation; research or later-stage work remains. | NOT STARTED |
| 26 | xSaves | No verified integrated FDR implementation; research or later-stage work remains. | NOT STARTED |
| 27 | xDC | No verified integrated FDR implementation; research or later-stage work remains. | NOT STARTED |
| 28 | xBonus | No verified integrated FDR implementation; research or later-stage work remains. | NOT STARTED |
| 29 | xCards | No verified integrated FDR implementation; research or later-stage work remains. | NOT STARTED |
| 30 | xPenalty returns | Role-related inputs exist elsewhere; no integrated validated FDR penalty process. | PARTIAL |
| 31 | Complete xPTS | No verified integrated FDR implementation; research or later-stage work remains. | NOT STARTED |
| 32 | Position-specific FDR | Overall currently averages attack/defence bands. | PARTIAL |
| 33 | DGW | Multiple fixtures retained; correlated minutes not validated. | PARTIAL |
| 34 | BGW | Blank fixtures retained; player points not validated. | PARTIAL |
| 35 | Postponements | Content-addressed observed fixture revisions and as-of source selection added; no reconstruction of missing original schedules. | PARTIAL |
| 36 | Fixture swings | FDR swings exist; point-value swings absent. | PARTIAL |
| 37 | Transfer value | Excluded by user scope: no transfer/captain/chip tools. | NOT APPLICABLE |
| 38 | Captaincy | Excluded by user scope: no transfer/captain/chip tools. | NOT APPLICABLE |
| 39 | Player correlation | No verified integrated FDR implementation; research or later-stage work remains. | NOT STARTED |
| 40 | Ownership and EO | Ownership data in other repositories; keep separate from expected football points. | PARTIAL |
| 41 | Historical sample size | Artifact verifies 510 archive matches; 130 scored fixtures / 260 team observations. | VERIFIED COMPLETE |
| 42 | Backtesting | Deadline-based walk-forward evaluation exists; metrics reproduced exactly in dry run. | VERIFIED COMPLETE |
| 43 | Leakage audit | Strict availability joins, field whitelist, replay isolation, no historical player/team fallback; original legacy xG/schedule availability remains unproven. | PARTIAL |
| 44 | Nested hyperparameter tuning | No verified integrated FDR implementation; research or later-stage work remains. | NOT STARTED |
| 45 | Overfitting control | Paired forward gates exist; untouched-sample safeguards need audit. | PARTIAL |
| 46 | Ensemble | No verified integrated FDR implementation; research or later-stage work remains. | NOT STARTED |
| 47 | Ensemble weights | No verified integrated FDR implementation; research or later-stage work remains. | NOT STARTED |
| 48 | Probability calibration | Earlier-fold CS calibration and coherent joint probabilities exist. | PARTIAL |
| 49 | Predictive intervals | Comparison uncertainty exists; fixture predictive intervals not validated. | PARTIAL |
| 50 | Model drift | Live paired evidence enables monitoring; drift alarm unverified. | PARTIAL |
| 51 | Ablation testing | No verified integrated FDR implementation; research or later-stage work remains. | NOT STARTED |
| 52 | Benchmarks | Incumbent/challenger/official FDR; broader benchmarks need validation. | PARTIAL |
| 53 | Forecast horizons | Four forward bins implemented; currently zero scored fixtures in each. | PARTIAL |
| 54 | Simulation | No verified integrated FDR implementation; research or later-stage work remains. | NOT STARTED |
| 55 | Model promotion | Paired pre-deadline archive with fingerprint and thresholds exists; no promotion passed. | PARTIAL |
| 56 | Reproducibility | Pinned incumbent preserved; immutable input-hashed reference; 130 fixtures / 520 values reproduced exactly in two clean local workspaces. Cross-runner check is recorded after CI/production. | PARTIAL |
| 57 | Objective function | Team goals/CS/league-point metrics; player utility not validated. | PARTIAL |
| 58 | Player FPL validation | No verified integrated FDR implementation; research or later-stage work remains. | NOT STARTED |
| 59 | Segmentation | Venue bias exists; club/position/horizon slices incomplete. | PARTIAL |
| 60 | Independent test | Live source observations now carry actual availability times; historical feature availability is not inferred from event time. | PARTIAL |
| 61 | Live bookmaker odds | Integration present; latest artifact market fixtures=0, key unavailable warning. | PARTIAL |
| 62 | All-competition schedule | Latest artifact supplemental events=0; feed not configured. | PARTIAL |
| 63 | Congestion | Schedule machinery exists; no validated fatigue coefficient. | PARTIAL |
| 64 | Travel fatigue | No verified integrated FDR implementation; research or later-stage work remains. | NOT STARTED |
| 65 | Injury recovery | Availability heuristic; recovery distribution unvalidated. | PARTIAL |
| 66 | Promoted teams | Promoted attack .82 and defence weakness 1.18 are heuristics. | PARTIAL |
| 67 | Tactical matchups | No verified integrated FDR implementation; research or later-stage work remains. | NOT STARTED |
| 68 | Live archive validation | Verified archive has 250 new paired forecasts; live scored samples=0. | PARTIAL |
| 69 | Data freshness | Existing TTL/stale controls preserved; source/fetch/availability receipts retained without refreshing stale timestamps. | PARTIAL |
