"""Headless projection of archived Day 3 cell 5. No notebook, network or file IO.
Caller must supply verified two-season raw match evidence and availability rows.
A digest on a prepared forecast alone does not establish upstream freshness.
"""
from datetime import datetime, timezone
import math
import numpy as np
import pandas as pd

def _vx_norm_team_name(value):
    text = str(value or "").strip().lower()
    for a, b in (("&", "and"), ("-", " "), ("_", " "), (".", ""), ("'", "")):
        text = text.replace(a, b)
    text = " ".join(text.split())
    aliases = {
        "man city": "manchester city",
        "man utd": "manchester united",
        "man united": "manchester united",
        "spurs": "tottenham hotspur",
        "tottenham": "tottenham hotspur",
        "wolves": "wolverhampton wanderers",
        "wolverhampton": "wolverhampton wanderers",
        "west ham": "west ham united",
        "brighton": "brighton and hove albion",
        "newcastle": "newcastle united",
        "nottingham forest": "nottingham forest",
        "nottm forest": "nottingham forest",
        "leeds": "leeds united",
    }
    return aliases.get(text, text)

def roster_context(current, previous, observed_at):
    """Original automatic baseline from complete season-local Premier League rosters."""
    stamp = pd.Timestamp(observed_at)
    if stamp.tzinfo is None or pd.isna(stamp):
        raise ValueError("timezone-aware observation required")
    previous = list(previous)
    current = list(current)
    names = {_vx_norm_team_name(t["name"]) for t in previous}
    if (len(names) != 20 or "" in names or len(current) != 20 or
        len({t['id'] for t in current}) != 20 or
        len({_vx_norm_team_name(t['name']) for t in current}) != 20):
        raise ValueError("complete unique Premier League rosters required")
    continuing = {t["id"] for t in current if
                  any(_vx_norm_team_name(t[k]) in names for k in ("name","short_name"))}
    if len(continuing) < 14:
        raise ValueError("roster continuity unproven")
    rows = []
    for team in current:
        promoted = team["id"] not in continuing
        row = {"team_id":team["id"], "name":team["name"], "short_name":team["short_name"],
               "promoted_team":promoted, "promoted_attack_prior_adjustment":math.log(.82) if promoted else 0.,
               "promoted_defence_prior_adjustment":math.log(1.18) if promoted else 0.,
               "promoted_team_uncertainty":.30 if promoted else 0., "context_uncertainty":.08,
               "context_complete":True,"context_source":"AUTO_BASELINE_FPL_CORE_ROSTER_CONTINUITY_V1",
               "context_source_timestamp":stamp.isoformat()}
        for prefix in ("squad_arrivals","squad_departures","manager","expected_xi"):
            for aspect in ("attack","defence"):
                row[f"{prefix}_{aspect}_delta"]=0.
        rows.append(row)
    return rows

def _vx_red_context_weight(row):
    # NPxG from heavily non-11v11 game states is downweighted, never deleted.
    rf = float(row.get("red_card_minutes_for", 0.0) or 0.0)
    ra = float(row.get("red_card_minutes_against", 0.0) or 0.0)
    distorted = min(90.0, abs(rf - ra))
    return float(max(0.35, 1.0 - 0.65 * distorted / 90.0))

def _vx_time_decay_weight(match_date, anchor_ts, half_life_days=90.0):
    d = pd.Timestamp(match_date)
    a = pd.Timestamp(anchor_ts)
    if d.tzinfo is None:
        d = d.tz_localize("UTC")
    else:
        d = d.tz_convert("UTC")
    if a.tzinfo is None:
        a = a.tz_localize("UTC")
    else:
        a = a.tz_convert("UTC")
    age_days = max(0.0, (a - d).total_seconds() / 86400.0)
    # Exact Phase-2 recency contract: w_match = 0.5 ** (days_since_match / 90).
    return float(0.5 ** (age_days / float(half_life_days)))

def _vx_weighted_mean(values, weights):
    v = np.asarray(values, dtype=float)
    w = np.asarray(weights, dtype=float)
    ok = np.isfinite(v) & np.isfinite(w) & (w > 0)
    if not ok.any():
        return np.nan
    return float(np.sum(v[ok] * w[ok]) / np.sum(w[ok]))

def _vx_shrink(raw_strength, n_eff, prior_equiv=4.0):
    if not np.isfinite(raw_strength):
        return 1.0
    n_eff = max(0.0, float(n_eff))
    return float((raw_strength * n_eff + 1.0 * prior_equiv) / (n_eff + prior_equiv))

def _vx_bool(value):
    if value is True or value is False:
        return bool(value)
    if value is None or (isinstance(value, float) and np.isnan(value)):
        return False
    text = str(value).strip().lower()
    if text in {"true", "1", "yes", "y"}:
        return True
    if text in {"false", "0", "no", "n", ""}:
        return False
    raise ValueError(f"Cannot parse boolean value: {value!r}")

def _vx_safe_ratio(value, denom, floor=0.05):
    return float(value) / max(float(floor), float(denom))

def compute(match_rows, context_rows, *, previous_season, current_season, as_of,
            injuries, suspensions):
    """Return priors, current signals and venue baselines, not a live forecast."""
    if previous_season == current_season:
        raise ValueError("distinct seasons required")
    anchor = pd.Timestamp(as_of)
    if pd.isna(anchor) or anchor.tzinfo is None:
        raise ValueError("timezone-aware cutoff required")
    frame = pd.DataFrame(match_rows)
    instants=[pd.Timestamp(v) for v in frame['match_date']]
    if any(pd.isna(t) or t.tzinfo is None for t in instants):
        raise ValueError("timezone-aware match observations required")
    dates=pd.Series([t.tz_convert('UTC') for t in instants],index=frame.index)
    frame['match_date']=dates
    if dates.isna().any() or (dates >= anchor).any() or not set(frame['season']).issubset({previous_season,current_season}):
        raise ValueError("invalid season/date or future match evidence")
    if frame.duplicated(['season','match_date','team_id']).any():
        raise ValueError("duplicate team-match evidence")
    stats=['npxg_for','npxga','big_chances_for','big_chances_against','set_piece_xg_for','set_piece_xg_against',
           'penalty_xg_for','penalty_xg_against','red_card_minutes_for','red_card_minutes_against']
    numbers=frame[stats].apply(pd.to_numeric, errors='raise')
    if not np.isfinite(numbers.to_numpy()).all() or (numbers<0).any().any() or not frame['venue'].isin(['H','A']).all():
        raise ValueError("invalid raw team match statistics")
    ctx = pd.DataFrame(context_rows)
    if ctx['team_id'].nunique()!=20 or len(ctx)!=20:
        raise ValueError("complete current roster required")
    stamps = pd.to_datetime(ctx['context_source_timestamp'],utc=True,errors='raise')
    if stamps.isna().any() or (stamps>anchor).any() or not ctx['context_complete'].eq(True).all():
        raise ValueError("invalid team context evidence")
    # A known match always has two venue-mirrored sides. A one-sided extract
    # must not change a league baseline by silently dropping an opponent.
    cols=['season','match_date','team_id','opponent_id','venue']
    by_side={tuple(r[c] for c in cols):r for r in frame.to_dict('records')}
    for (season,date,tid,opp,venue),row in by_side.items():
        other=by_side.get((season,date,opp,tid,'A' if venue=='H' else 'H'))
        if tid==opp or other is None or any(row[a]!=other[b] or row[b]!=other[a]
                for a,b in zip(stats[::2],stats[1::2])):
            raise ValueError("missing or inconsistent reciprocal team match")
    # Notebook floor only: not a certificate of full historical coverage.
    if len(frame[frame['season'].eq(previous_season)]) < 600:
        raise ValueError("insufficient previous season evidence: fewer than 300 matches")
    if not set(frame.loc[frame.season.eq(current_season),'team_id']).issubset(set(ctx.team_id)):
        raise ValueError("unknown current-season team")
    teams=ctx.rename(columns={'team_id':'id'})
    injuries_raw=pd.DataFrame(injuries)
    suspensions_raw=pd.DataFrame(suspensions)
    if injuries is None or suspensions is None:
        raise ValueError('current availability evidence required')
    for availability in (injuries_raw,suspensions_raw):
        if not availability.empty and ('team_id' not in availability.columns or
                not set(availability.team_id).issubset(set(ctx.team_id))):
            raise ValueError("invalid availability identity")
    PREVIOUS_SEASON, CURRENT_SEASON=previous_season,current_season
    forecast_timestamp=data_snapshot_timestamp=anchor.isoformat()
    def _vx_build_prior(match_frame, context_frame):
        f = match_frame.loc[match_frame["season"].astype(str).eq(PREVIOUS_SEASON)].copy()
        if f.empty:
            raise RuntimeError(f"No previous-season rows found for {PREVIOUS_SEASON}")

        f["match_date"] = pd.to_datetime(f["match_date"], utc=True, errors="coerce")
        if f["match_date"].isna().any():
            raise RuntimeError("Previous-season match_date contains invalid rows")

        num_cols = [
            "team_id","opponent_id","npxg_for","npxga","big_chances_for","big_chances_against",
            "set_piece_xg_for","set_piece_xg_against","penalty_xg_for","penalty_xg_against",
            "red_card_minutes_for","red_card_minutes_against"
        ]
        for c in num_cols:
            f[c] = pd.to_numeric(f[c], errors="raise")
        f["team_id"] = f["team_id"].astype(int)
        f["opponent_id"] = f["opponent_id"].astype(int)
        f["venue"] = f["venue"].astype(str).str.upper()
        f["_w"] = f.apply(_vx_red_context_weight, axis=1)

        mu_home = _vx_weighted_mean(f.loc[f["venue"].eq("H"), "npxg_for"], f.loc[f["venue"].eq("H"), "_w"])
        mu_away = _vx_weighted_mean(f.loc[f["venue"].eq("A"), "npxg_for"], f.loc[f["venue"].eq("A"), "_w"])
        if not np.isfinite(mu_home) or not np.isfinite(mu_away) or mu_home <= 0 or mu_away <= 0:
            raise RuntimeError("Cannot estimate previous-season venue NPxG baselines")

        # Penalties are a separate scoring component. NPxG remains the non-penalty
        # process baseline; penalty xG is added back explicitly downstream.
        pen_home = _vx_weighted_mean(f.loc[f["venue"].eq("H"), "penalty_xg_for"], f.loc[f["venue"].eq("H"), "_w"])
        pen_away = _vx_weighted_mean(f.loc[f["venue"].eq("A"), "penalty_xg_for"], f.loc[f["venue"].eq("A"), "_w"])
        pen_for_league = _vx_weighted_mean(f["penalty_xg_for"], f["_w"])
        pen_against_league = _vx_weighted_mean(f["penalty_xg_against"], f["_w"])
        if any((not np.isfinite(x) or x < 0) for x in (pen_home, pen_away, pen_for_league, pen_against_league)):
            raise RuntimeError("Cannot estimate previous-season penalty-xG baselines")

        team_ids = sorted(set(pd.to_numeric(teams["id"], errors="coerce").dropna().astype(int)))
        ah = {t: 1.0 for t in team_ids}
        dh = {t: 1.0 for t in team_ids}
        aa = {t: 1.0 for t in team_ids}
        da = {t: 1.0 for t in team_ids}

        # Fixed-point opponent adjustment. Attack >1 means stronger scoring process.
        # Defence >1 means weaker defence / more concession.
        for _ in range(20):
            new_ah, new_dh, new_aa, new_da = {}, {}, {}, {}
            for t in team_ids:
                h = f.loc[(f["team_id"].eq(t)) & (f["venue"].eq("H"))]
                a = f.loc[(f["team_id"].eq(t)) & (f["venue"].eq("A"))]

                h_att_ratio = h["npxg_for"].to_numpy() / np.maximum(
                    0.05, mu_home * np.array([da.get(int(o), 1.0) for o in h["opponent_id"]])
                )
                h_def_ratio = h["npxga"].to_numpy() / np.maximum(
                    0.05, mu_away * np.array([aa.get(int(o), 1.0) for o in h["opponent_id"]])
                )
                a_att_ratio = a["npxg_for"].to_numpy() / np.maximum(
                    0.05, mu_away * np.array([dh.get(int(o), 1.0) for o in a["opponent_id"]])
                )
                a_def_ratio = a["npxga"].to_numpy() / np.maximum(
                    0.05, mu_home * np.array([ah.get(int(o), 1.0) for o in a["opponent_id"]])
                )

                new_ah[t] = _vx_shrink(_vx_weighted_mean(h_att_ratio, h["_w"]), h["_w"].sum(), 4.0)
                new_dh[t] = _vx_shrink(_vx_weighted_mean(h_def_ratio, h["_w"]), h["_w"].sum(), 4.0)
                new_aa[t] = _vx_shrink(_vx_weighted_mean(a_att_ratio, a["_w"]), a["_w"].sum(), 4.0)
                new_da[t] = _vx_shrink(_vx_weighted_mean(a_def_ratio, a["_w"]), a["_w"].sum(), 4.0)

            # Geometric recentering prevents scale drift during iteration.
            def _recenter(d):
                vals = np.array([max(0.20, float(v)) for v in d.values()], dtype=float)
                gm = float(np.exp(np.mean(np.log(vals))))
                return {k: float(max(0.20, min(3.0, v / gm))) for k, v in d.items()}
            ah, dh, aa, da = map(_recenter, (new_ah, new_dh, new_aa, new_da))

        ctx = context_frame.copy()
        ctx["team_id"] = pd.to_numeric(ctx["team_id"], errors="raise").astype(int)
        ctx = ctx.set_index("team_id")

        rows = []
        for t in team_ids:
            team_rows = f.loc[f["team_id"].eq(t)]
            n = float(team_rows["_w"].sum())

            # Major squad, manager and expected-XI changes are applied exactly once
            # to the preseason prior as log-strength deltas.
            c = ctx.loc[t]
            att_delta = (
                float(c["squad_arrivals_attack_delta"])
                + float(c["squad_departures_attack_delta"])
                + float(c["manager_attack_delta"])
                + float(c["expected_xi_attack_delta"])
            )
            def_delta = (
                float(c["squad_arrivals_defence_delta"])
                + float(c["squad_departures_defence_delta"])
                + float(c["manager_defence_delta"])
                + float(c["expected_xi_defence_delta"])
            )

            promoted = _vx_bool(c["promoted_team"])
            promoted_att = float(c["promoted_attack_prior_adjustment"]) if promoted else 0.0
            promoted_def = float(c["promoted_defence_prior_adjustment"]) if promoted else 0.0
            promoted_unc = float(c["promoted_team_uncertainty"]) if promoted else 0.0

            # Temporary promoted adjustment lives ONLY here in the prior.
            ah_t = ah[t] * math.exp(att_delta + promoted_att)
            aa_t = aa[t] * math.exp(att_delta + promoted_att)
            dh_t = dh[t] * math.exp(def_delta + promoted_def)
            da_t = da[t] * math.exp(def_delta + promoted_def)

            overall_att = math.sqrt(max(0.05, ah_t) * max(0.05, aa_t))
            overall_def = math.sqrt(max(0.05, dh_t) * max(0.05, da_t))

            # Known injuries/suspensions enter uncertainty. Their strength impact
            # must be represented explicitly through expected-XI deltas, never by
            # a guessed per-player penalty.
            injury_count = int(
                pd.to_numeric(injuries_raw.get("team_id", pd.Series(dtype=float)), errors="coerce").eq(t).sum()
            )
            suspension_count = int(
                pd.to_numeric(suspensions_raw.get("team_id", pd.Series(dtype=float)), errors="coerce").eq(t).sum()
            )
            availability_unc = min(0.20, 0.025 * injury_count + 0.04 * suspension_count)
            sampling_unc = min(0.35, 1.0 / math.sqrt(max(1.0, n)))
            prior_unc = float(min(
                1.0,
                max(0.02, sampling_unc + float(c["context_uncertainty"]) + promoted_unc + availability_unc)
            ))

            # Penalty opportunity is sparse, so its separate attack/defence signals
            # receive heavy shrinkage and conservative caps. They never contaminate
            # the non-penalty attack/defence strength.
            pen_att_raw = float(_vx_weighted_mean(team_rows["penalty_xg_for"], team_rows["_w"]) / max(0.01, pen_for_league))
            pen_def_raw = float(_vx_weighted_mean(team_rows["penalty_xg_against"], team_rows["_w"]) / max(0.01, pen_against_league))
            pen_att_prior = float(np.clip(_vx_shrink(pen_att_raw, n, 12.0), 0.60, 1.40))
            pen_def_prior = float(np.clip(_vx_shrink(pen_def_raw, n, 12.0), 0.60, 1.40))

            rows.append({
                "team_id": t,
                "prior_attack_overall": overall_att,
                "prior_defence_overall": overall_def,
                "prior_attack_home": ah_t,
                "prior_defence_home": dh_t,
                "prior_attack_away": aa_t,
                "prior_defence_away": da_t,
                "prior_penalty_attack_signal": pen_att_prior,
                "prior_penalty_defence_signal": pen_def_prior,
                "prior_uncertainty": prior_unc,
                "promoted_attack_prior_adjustment": promoted_att,
                "promoted_defence_prior_adjustment": promoted_def,
                "promoted_team_uncertainty": promoted_unc,
                "previous_season_effective_matches": n,
            })

        prior = pd.DataFrame(rows)
        return prior, {
            "league_home_npxg": float(mu_home),
            "league_away_npxg": float(mu_away),
            "league_home_penalty_xg": float(max(0.0, pen_home)),
            "league_away_penalty_xg": float(max(0.0, pen_away)),
        }

    def _vx_build_current_signals(match_frame, prior, venue_baselines):
        f = match_frame.loc[match_frame["season"].astype(str).eq(CURRENT_SEASON)].copy()
        team_ids = sorted(set(pd.to_numeric(teams["id"], errors="coerce").dropna().astype(int)))
        p = prior.set_index("team_id")
        anchor = forecast_timestamp or data_snapshot_timestamp or datetime.now(timezone.utc).isoformat()

        if f.empty:
            # Valid preseason state: no current-season matches yet.
            rows = []
            for t in team_ids:
                rows.append({
                    "team_id": t,
                    "season_attack_signal": 1.0,
                    "season_defence_signal": 1.0,
                    "season_home_attack_signal": 1.0,
                    "season_home_defence_signal": 1.0,
                    "season_away_attack_signal": 1.0,
                    "season_away_defence_signal": 1.0,
                    "season_penalty_attack_signal": 1.0,
                    "season_penalty_defence_signal": 1.0,
                    "opponent_adjusted_npxg_for": np.nan,
                    "opponent_adjusted_npxga": np.nan,
                    "recent_form_weight": 0.0,
                    "sample_size": 0.0,
                    "home_sample_size": 0.0,
                    "away_sample_size": 0.0,
                    "home_recent_form_weight": 0.0,
                    "away_recent_form_weight": 0.0,
                })
            return pd.DataFrame(rows)

        f["match_date"] = pd.to_datetime(f["match_date"], utc=True, errors="coerce")
        if f["match_date"].isna().any():
            raise RuntimeError("Current-season match_date contains invalid rows")
        for c in (
            "team_id","opponent_id","npxg_for","npxga","big_chances_for","big_chances_against",
            "set_piece_xg_for","set_piece_xg_against","penalty_xg_for","penalty_xg_against",
            "red_card_minutes_for","red_card_minutes_against"
        ):
            f[c] = pd.to_numeric(f[c], errors="raise")
        f["team_id"] = f["team_id"].astype(int)
        f["opponent_id"] = f["opponent_id"].astype(int)
        f["venue"] = f["venue"].astype(str).str.upper()
        f["_red_w"] = f.apply(_vx_red_context_weight, axis=1)
        f["_time_w"] = f["match_date"].map(lambda x: _vx_time_decay_weight(x, anchor))
        f["_w"] = f["_red_w"] * f["_time_w"]

        mu_h = float(venue_baselines["league_home_npxg"])
        mu_a = float(venue_baselines["league_away_npxg"])

        # League feature baselines are estimated from the CURRENT raw season only.
        # They normalize unlike units (counts vs xG) before component blending.
        def _league_mean(col):
            val = _vx_weighted_mean(f[col], f["_w"])
            return max(0.05, float(val)) if np.isfinite(val) else 0.05

        bc_for_mu = _league_mean("big_chances_for")
        bc_against_mu = _league_mean("big_chances_against")
        sp_for_mu = _league_mean("set_piece_xg_for")
        sp_against_mu = _league_mean("set_piece_xg_against")
        pen_for_observed = _vx_weighted_mean(f["penalty_xg_for"], f["_w"])
        pen_against_observed = _vx_weighted_mean(f["penalty_xg_against"], f["_w"])
        pen_for_mu = max(0.05, float(pen_for_observed)) if np.isfinite(pen_for_observed) else 0.05
        pen_against_mu = max(0.05, float(pen_against_observed)) if np.isfinite(pen_against_observed) else 0.05
        use_penalty_attack = bool(np.isfinite(pen_for_observed) and pen_for_observed >= 0.03)
        use_penalty_defence = bool(np.isfinite(pen_against_observed) and pen_against_observed >= 0.03)

        def _row_adjusted(row):
            t_opp = int(row["opponent_id"])
            venue = str(row["venue"])
            if venue == "H":
                opp_def = float(p.loc[t_opp, "prior_defence_away"])
                opp_att = float(p.loc[t_opp, "prior_attack_away"])
                mu_for, mu_against = mu_h, mu_a
            else:
                opp_def = float(p.loc[t_opp, "prior_defence_home"])
                opp_att = float(p.loc[t_opp, "prior_attack_home"])
                mu_for, mu_against = mu_a, mu_h
            return pd.Series({
                "_adj_npxg_for": float(row["npxg_for"]) / max(0.20, opp_def),
                "_adj_npxga": float(row["npxga"]) / max(0.20, opp_att),
                "_npxg_att_ratio": _vx_safe_ratio(row["npxg_for"], mu_for * opp_def),
                "_npxg_def_ratio": _vx_safe_ratio(row["npxga"], mu_against * opp_att),
            })

        f = pd.concat([f, f.apply(_row_adjusted, axis=1)], axis=1)

        def _signal_subset(g, team_id):
            if g.empty:
                return {
                    "att": 1.0, "def": 1.0, "pen_att": 1.0, "pen_def": 1.0,
                    "adj_for": np.nan, "adj_against": np.nan,
                    "n_eff": 0.0, "n_matches": 0, "recency_mean": 0.0,
                }
            w = g["_w"]
            n_eff = float(w.sum())
            n_matches = int(len(g))
            recency_mean = float(pd.to_numeric(g["_time_w"], errors="coerce").fillna(0.0).mean())

            # NPxG dominates. Big chances and set-piece xG are secondary process
            # features. Penalties are kept separate, strongly shrunk and capped.
            npxg_att = _vx_weighted_mean(g["_npxg_att_ratio"], w)
            npxg_def = _vx_weighted_mean(g["_npxg_def_ratio"], w)
            bc_att = _vx_safe_ratio(_vx_weighted_mean(g["big_chances_for"], w), bc_for_mu)
            bc_def = _vx_safe_ratio(_vx_weighted_mean(g["big_chances_against"], w), bc_against_mu)
            sp_att = _vx_safe_ratio(_vx_weighted_mean(g["set_piece_xg_for"], w), sp_for_mu)
            sp_def = _vx_safe_ratio(_vx_weighted_mean(g["set_piece_xg_against"], w), sp_against_mu)

            # Penalty opportunity is noisy: shrink 75% toward league average and cap.
            if use_penalty_attack:
                pen_att_raw = _vx_safe_ratio(_vx_weighted_mean(g["penalty_xg_for"], w), pen_for_mu)
                pen_att = float(np.clip(1.0 + 0.25 * (pen_att_raw - 1.0), 0.80, 1.20))
            else:
                pen_att = 1.0
            if use_penalty_defence:
                pen_def_raw = _vx_safe_ratio(_vx_weighted_mean(g["penalty_xg_against"], w), pen_against_mu)
                pen_def = float(np.clip(1.0 + 0.25 * (pen_def_raw - 1.0), 0.80, 1.20))
            else:
                pen_def = 1.0

            def _geom(parts):
                total = 0.0
                for val, weight in parts:
                    total += weight * math.log(max(0.20, min(3.0, float(val))))
                return float(math.exp(total))

            # Core team strength is NON-PENALTY process strength. The weights sum
            # to one and penalties remain a separate component.
            attack = _geom(((npxg_att, 0.70), (bc_att, 0.15), (sp_att, 0.15)))
            defence = _geom(((npxg_def, 0.70), (bc_def, 0.15), (sp_def, 0.15)))

            return {
                "att": attack,
                "def": defence,
                "pen_att": pen_att,
                "pen_def": pen_def,
                "adj_for": _vx_weighted_mean(g["_adj_npxg_for"], w),
                "adj_against": _vx_weighted_mean(g["_adj_npxga"], w),
                "n_eff": n_eff,
                "n_matches": n_matches,
                "recency_mean": recency_mean,
            }

        rows = []
        for t in team_ids:
            g = f.loc[f["team_id"].eq(t)]
            gh = g.loc[g["venue"].eq("H")]
            ga = g.loc[g["venue"].eq("A")]
            overall = _signal_subset(g, t)
            home = _signal_subset(gh, t)
            away = _signal_subset(ga, t)

            # Venue-specific signals are estimated with the exact same recency-weighted
            # match evidence, then shrunk toward the overall current-season signal
            # when the venue sample is thin. The PRIOR/CURRENT blend is deliberately
            # NOT done here; Phase 2 owns that update with w = n / (n + 8).
            def _venue_signal(v, o, n_matches):
                venue_share = min(1.0, float(n_matches) / 6.0)
                return float(math.exp(
                    venue_share * math.log(max(0.20, v))
                    + (1.0 - venue_share) * math.log(max(0.20, o))
                ))

            rows.append({
                "team_id": t,
                "season_attack_signal": overall["att"],
                "season_defence_signal": overall["def"],
                "season_home_attack_signal": _venue_signal(home["att"], overall["att"], home["n_matches"]),
                "season_home_defence_signal": _venue_signal(home["def"], overall["def"], home["n_matches"]),
                "season_away_attack_signal": _venue_signal(away["att"], overall["att"], away["n_matches"]),
                "season_away_defence_signal": _venue_signal(away["def"], overall["def"], away["n_matches"]),
                "season_penalty_attack_signal": float(overall["pen_att"]),
                "season_penalty_defence_signal": float(overall["pen_def"]),
                "opponent_adjusted_npxg_for": overall["adj_for"],
                "opponent_adjusted_npxga": overall["adj_against"],
                "recent_form_weight": overall["recency_mean"],
                "sample_size": overall["n_matches"],
                "home_sample_size": home["n_matches"],
                "away_sample_size": away["n_matches"],
                "home_recent_form_weight": home["recency_mean"],
                "away_recent_form_weight": away["recency_mean"],
                "recency_effective_sample_size": overall["n_eff"],
            })

        return pd.DataFrame(rows)
    priors, baselines = _vx_build_prior(frame,ctx)
    signals = _vx_build_current_signals(frame,priors,baselines)
    return priors, signals, baselines
