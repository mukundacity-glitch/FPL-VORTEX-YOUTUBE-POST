# FPL-FDR permanent gap register

All 69 findings, original weaknesses, provenance, statuses and acceptance evidence are in [the structured register](evidence/GAP_REGISTER.json). Stage 3 preserves unresolved findings and makes no unsupported completion claims.

| # | Component | Current verified condition | Status |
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
| 41 | Historical sample size | Stage 3 independently verified 9 immutable original Drive archives, 510 match labels, 130 backtest fixtures/260 observations/13 GWs; metrics exactly reproduced; 90 eligible index entries and zero completed scored live fixtures across all horizons. | PARTIAL |
| 42 | Backtesting | Stage 3 independently verified 9 immutable original Drive archives, 510 match labels, 130 backtest fixtures/260 observations/13 GWs; metrics exactly reproduced; 90 eligible index entries and zero completed scored live fixtures across all horizons. | IMPLEMENTED — AWAITING LIVE EVIDENCE |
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
| 53 | Forecast horizons | Stage 3 independently verified 9 immutable original Drive archives, 510 match labels, 130 backtest fixtures/260 observations/13 GWs; metrics exactly reproduced; 90 eligible index entries and zero completed scored live fixtures across all horizons. | IMPLEMENTED — AWAITING LIVE EVIDENCE |
| 54 | Simulation | No verified integrated FDR implementation; research or later-stage work remains. | NOT STARTED |
| 55 | Model promotion | Stage 3 independently verified 9 immutable original Drive archives, 510 match labels, 130 backtest fixtures/260 observations/13 GWs; metrics exactly reproduced; 90 eligible index entries and zero completed scored live fixtures across all horizons. | IMPLEMENTED — AWAITING LIVE EVIDENCE |
| 56 | Reproducibility | Stage 3 independently verified 9 immutable original Drive archives, 510 match labels, 130 backtest fixtures/260 observations/13 GWs; metrics exactly reproduced; 90 eligible index entries and zero completed scored live fixtures across all horizons. | IMPLEMENTED — AWAITING LIVE EVIDENCE |
| 57 | Objective function | Team goals/CS/league-point metrics; player utility not validated. | PARTIAL |
| 58 | Player FPL validation | No verified integrated FDR implementation; research or later-stage work remains. | NOT STARTED |
| 59 | Segmentation | Venue bias exists; club/position/horizon slices incomplete. | PARTIAL |
| 60 | Independent test | Stage 3 independently verified 9 immutable original Drive archives, 510 match labels, 130 backtest fixtures/260 observations/13 GWs; metrics exactly reproduced; 90 eligible index entries and zero completed scored live fixtures across all horizons. | PARTIAL |
| 61 | Live bookmaker odds | Integration present; latest artifact market fixtures=0, key unavailable warning. | PARTIAL |
| 62 | All-competition schedule | Latest artifact supplemental events=0; feed not configured. | PARTIAL |
| 63 | Congestion | Schedule machinery exists; no validated fatigue coefficient. | PARTIAL |
| 64 | Travel fatigue | No verified integrated FDR implementation; research or later-stage work remains. | NOT STARTED |
| 65 | Injury recovery | Availability heuristic; recovery distribution unvalidated. | PARTIAL |
| 66 | Promoted teams | Promoted attack .82 and defence weakness 1.18 are heuristics. | PARTIAL |
| 67 | Tactical matchups | No verified integrated FDR implementation; research or later-stage work remains. | NOT STARTED |
| 68 | Live archive validation | Stage 3 independently verified 9 immutable original Drive archives, 510 match labels, 130 backtest fixtures/260 observations/13 GWs; metrics exactly reproduced; 90 eligible index entries and zero completed scored live fixtures across all horizons. | PARTIAL |
| 69 | Data freshness | Existing TTL/stale controls preserved; source/fetch/availability receipts retained without refreshing stale timestamps. | PARTIAL |
