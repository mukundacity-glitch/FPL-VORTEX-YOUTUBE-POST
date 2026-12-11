"""Isolated Day 1 Phase 10 mathematical kernels for the 2026/27 incumbent.
The caller supplies original point-in-time features and per-player allocated goals
and assists; this layer does not fetch, infer missing roles, or release a forecast.
The analytic mean, not the mean of the simulated returns, is incumbent xPts.
Source: legacy_benchmarks/v1/youtube/1_final_day1.py,
SHA256 8b9b0654308562da96b14afb9df6df957cacf2391277b463352c338705b3847e.
"""
import math
import numpy as np

PHASE10_GOAL_POINTS = {"GK": 10.0, "DEF": 6.0, "MID": 5.0, "FWD": 4.0}
PHASE10_ASSIST_POINTS = 3.0
PHASE10_CS_POINTS = {"GK": 4.0, "DEF": 4.0, "MID": 1.0, "FWD": 0.0}
PHASE10_DEFCON_THRESHOLDS = {"DEF": 10.0, "MID": 12.0, "FWD": 12.0}
PHASE10_DEFCON_POINTS = 2.0
PHASE10_YELLOW_POINTS = -1.0
PHASE10_RED_POINTS = -3.0
PHASE10_OWN_GOAL_POINTS = -2.0
PHASE10_PENALTY_MISS_POINTS = -2.0
PHASE10_PENALTY_SAVE_POINTS = 5.0
PHASE10_RETURN_SIMULATIONS = 1600
PHASE10_RETURN_SEED = 2627
PHASE10_RETURN_MODEL = "APPROX_JOINT_EVENT_MONTE_CARLO_V1"

def _vx_phase10_expected_floor_poisson(mu, divisor, tail=30):
    mu = float(max(0.0, mu))
    probs = [math.exp(-mu)]
    for k in range(1, int(tail) + 1):
        probs.append(probs[-1] * mu / k)
    # Remaining tail is negligible for football-count means at chosen support.
    return float(sum((k // int(divisor)) * probs[k] for k in range(len(probs))))

def _vx_phase10_prob_ge_poisson(mu, threshold, tail=40):
    mu = float(max(0.0, mu))
    p = math.exp(-mu)
    cdf = p if threshold > 0 else 0.0
    for k in range(1, int(threshold)):
        p = p * mu / k
        cdf += p
    return float(np.clip(1.0 - cdf, 0.0, 1.0))

def _vx_phase10_weighted_mean(values, weights):
    v = np.asarray(values, dtype=float)
    w = np.asarray(weights, dtype=float)
    mask = np.isfinite(v) & np.isfinite(w) & (w > 0)
    if not np.any(mask):
        return np.nan
    return float(np.average(v[mask], weights=w[mask]))

def _vx_phase10_minutes_distribution(player_code, appearance_probability, sixty_probability, expected_minutes, history):
    """Three-state minutes PMF matching current appearance/60+/mean constraints.

    Nonlinear FPL scoring is integrated over this PMF instead of evaluating at
    mean minutes. Historical minutes set the typical short/long minute locations;
    current availability/overrides set the probability masses.
    """
    app = float(np.clip(appearance_probability, 0.0, 1.0))
    p60 = float(np.clip(sixty_probability, 0.0, app))
    target = float(np.clip(expected_minutes, 0.0, 90.0))
    p_short = max(0.0, app - p60)
    p_long = p60

    short_m, long_m = 30.0, 75.0
    if history:
        mins_hist = np.array([minutes for minutes, weight in history], dtype=float)
        ww = np.array([weight for minutes, weight in history], dtype=float)
        sh = (mins_hist > 0) & (mins_hist < 60)
        lg = mins_hist >= 60
        if sh.any():
            val = _vx_phase10_weighted_mean(mins_hist[sh], ww[sh])
            if np.isfinite(val): short_m = float(np.clip(val, 1.0, 59.0))
        if lg.any():
            val = _vx_phase10_weighted_mean(mins_hist[lg], ww[lg])
            if np.isfinite(val): long_m = float(np.clip(val, 60.0, 90.0))

    # Reconcile the support values to the current expected-minutes constraint.
    if p_long > 1e-12:
        long_m = float((target - p_short * short_m) / p_long)
        if long_m < 60.0 or long_m > 90.0:
            long_m = float(np.clip(long_m, 60.0, 90.0))
            if p_short > 1e-12:
                short_m = float(np.clip((target - p_long * long_m) / p_short, 1.0, 59.0))
    elif p_short > 1e-12:
        short_m = float(np.clip(target / p_short, 1.0, 59.0))

    pmf = []
    p0 = max(0.0, 1.0 - app)
    if p0 > 1e-12: pmf.append((0.0, p0))
    if p_short > 1e-12: pmf.append((short_m, p_short))
    if p_long > 1e-12: pmf.append((long_m, p_long))
    total = sum(p for _, p in pmf)
    if total <= 0:
        return [(0.0, 1.0)]
    return [(float(m), float(p / total)) for m, p in pmf]

def _vx_phase10_return_stats(samples):
    a = np.asarray(samples, dtype=float)
    if a.size == 0 or not np.isfinite(a).any():
        return {
            "return_mc_mean": np.nan, "return_mc_std": np.nan,
            "return_p10": np.nan, "return_p25": np.nan, "return_p50": np.nan,
            "return_p75": np.nan, "return_p90": np.nan,
            "prob_10_plus": np.nan, "prob_15_plus": np.nan,
        }
    return {
        "return_mc_mean": float(np.mean(a)),
        "return_mc_std": float(np.std(a, ddof=0)),
        "return_p10": float(np.quantile(a, 0.10)),
        "return_p25": float(np.quantile(a, 0.25)),
        "return_p50": float(np.quantile(a, 0.50)),
        "return_p75": float(np.quantile(a, 0.75)),
        "return_p90": float(np.quantile(a, 0.90)),
        "prob_10_plus": float(np.mean(a >= 10.0)),
        "prob_15_plus": float(np.mean(a >= 15.0)),
    }

def _vx_phase10_simulate_fixture_return(row, feat, history):
    pid = int(row["player_id"]); pcode = int(row["player_code"]); fid = int(row["fixture_id"])
    rng = np.random.default_rng(PHASE10_RETURN_SEED + fid * 100003 + pid * 97)
    n = int(PHASE10_RETURN_SIMULATIONS)
    app = float(np.clip(row["appearance_probability"], 0.0, 1.0))
    p60 = float(np.clip(row["sixty_minute_probability"], 0.0, app))
    em = float(np.clip(row["expected_minutes"], 0.0, 90.0))
    pmf = _vx_phase10_minutes_distribution(pcode, app, p60, em, history)
    mins_vals = np.asarray([m for m, _ in pmf], dtype=float)
    probs = np.asarray([p for _, p in pmf], dtype=float)
    probs = probs / probs.sum()
    mins = rng.choice(mins_vals, size=n, p=probs)
    played = mins > 0
    sixty = mins >= 60.0
    pts = played.astype(float) + sixty.astype(float)

    expected_frac = float(sum((m / 90.0) * p for m, p in pmf))
    mu_goal = float(row.get("expected_nonpenalty_goals", 0.0) or 0.0) + float(row.get("expected_penalty_goals", 0.0) or 0.0)
    mu_assist = float(row.get("assist_points", 0.0) or 0.0) / max(PHASE10_ASSIST_POINTS, 1e-9)
    if expected_frac > 1e-12:
        goal_rate90 = max(0.0, mu_goal / expected_frac)
        assist_rate90 = max(0.0, mu_assist / expected_frac)
        goals = rng.poisson(goal_rate90 * mins / 90.0)
        assists = rng.poisson(assist_rate90 * mins / 90.0)
    else:
        goals = np.zeros(n, dtype=int); assists = np.zeros(n, dtype=int)
    pos = str(row["position"])
    pts += goals * PHASE10_GOAL_POINTS.get(pos, 0.0)
    pts += assists * PHASE10_ASSIST_POINTS

    lam_against = float(row.get("opponent_projected_goals", 0.0) or 0.0)
    conceded = rng.poisson(np.maximum(0.0, lam_against * mins / 90.0))
    if PHASE10_CS_POINTS.get(pos, 0.0) > 0:
        pts += (sixty & (conceded == 0)).astype(float) * PHASE10_CS_POINTS[pos]
    if pos in {"GK", "DEF"}:
        pts -= np.floor(conceded / 2.0)

    if feat is not None and pos == "GK":
        saves90 = float(max(0.0, feat.get("saves_per90", 0.0) or 0.0))
        saves = rng.poisson(saves90 * mins / 90.0)
        pts += np.floor(saves / 3.0)
        psave_rate = float(max(0.0, feat.get("penalty_saves_per_appearance", 0.0) or 0.0))
        pts += rng.poisson(psave_rate, size=n) * played.astype(int) * PHASE10_PENALTY_SAVE_POINTS

    if feat is not None:
        # DEFCON and bonus are sampled conditional on appearing. Bonus evidence is
        # current-regime only; before enough 2026/27 evidence exists its mean is zero,
        # avoiding contamination from the previous BPS rules.
        defcon_uncond = float(np.clip(feat.get("defcon_probability", 0.0) or 0.0, 0.0, 1.0))
        defcon_cond = float(np.clip(defcon_uncond / app, 0.0, 1.0)) if app > 1e-12 else 0.0
        pts += (rng.random(n) < defcon_cond).astype(float) * played.astype(float) * PHASE10_DEFCON_POINTS

        bonus_uncond = float(np.clip(feat.get("bonus_probability", 0.0) or 0.0, 0.0, 1.0))
        bonus_cond = float(np.clip(bonus_uncond / app, 0.0, 1.0)) if app > 1e-12 else 0.0
        bonus_mean_app = float(np.clip(feat.get("bonus_points_per_appearance", 0.0) or 0.0, 0.0, 3.0))
        bonus_hit = (rng.random(n) < bonus_cond) & played
        if bonus_cond > 1e-12:
            award_mean = float(np.clip(bonus_mean_app / bonus_cond, 1.0, 3.0))
            lo = int(math.floor(award_mean)); hi = int(math.ceil(award_mean))
            if hi == lo:
                award = np.full(n, lo, dtype=float)
            else:
                award = lo + (rng.random(n) < (award_mean - lo)).astype(float)
            pts += bonus_hit.astype(float) * award

        # Rare negatives are sampled as count processes conditional on playing.
        for col, score in (
            ("yellow_cards_per_appearance", PHASE10_YELLOW_POINTS),
            ("red_cards_per_appearance", PHASE10_RED_POINTS),
            ("own_goals_per_appearance", PHASE10_OWN_GOAL_POINTS),
            ("penalty_misses_per_appearance", PHASE10_PENALTY_MISS_POINTS),
        ):
            rate = float(max(0.0, feat.get(col, 0.0) or 0.0))
            pts += rng.poisson(rate, size=n) * played.astype(int) * float(score)

    return pts.astype(float)

def fixture_projection(row, features, history, *, season):
    """For one prepared player-fixture: exact incumbent analytic xPts, PMF and MC.
    history: explicit (minutes, recency weight) pairs for this player's role history.
    Empty history uses the original short/long-minute support prior; absent required
    features raise instead of creating a false zero. Inputs are pre-deadline only.
    """
    if season != "2026-27":
        raise ValueError("This Day 1 scoring profile is pinned to 2026-27")
    if row.get("calculation_status") != "READY":
        raise ValueError("Day 1 allocation evidence is not ready")
    for key in ("player_id", "player_code", "fixture_id"):
        if type(row.get(key)) is not int or row[key] < 1:
            raise ValueError(f"invalid {key}")
    if (features.get("player_id"), features.get("player_code")) != (row["player_id"], row["player_code"]):
        raise ValueError("player feature identity mismatch")
    pos = row["position"]
    if pos not in PHASE10_GOAL_POINTS:
        raise ValueError("unknown original position")
    def check(record, key, high=math.inf):
        v = record.get(key)
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or not 0 <= v <= high:
            raise ValueError(f"invalid or missing {key}")
        return float(v)
    app = check(row, "appearance_probability", 1)
    p60 = check(row, "sixty_minute_probability", app)
    mins = check(row, "expected_minutes", 90)
    mu_goal = check(row, "expected_nonpenalty_goals") + check(row, "expected_penalty_goals")
    mu_assist = check(row, "assist_points") / PHASE10_ASSIST_POINTS
    lam_against = check(row, "opponent_projected_goals")
    p = features
    for key in ("defcon_probability", "bonus_probability"):
        check(p, key, 1)
    check(p, "bonus_points_per_appearance", 3)
    for key in ("yellow_cards_per_appearance", "red_cards_per_appearance", "own_goals_per_appearance",
                "penalty_misses_per_appearance") + (("saves_per90", "penalty_saves_per_appearance") if pos == "GK" else ()):
        check(p, key)
    history = tuple(history)
    for minutes, weight in history:
        if not (math.isfinite(minutes) and 0 <= minutes <= 120 and math.isfinite(weight) and weight >= 0):
            raise ValueError("invalid role history")
    if p60 * 60 + (app-p60) - 1e-8 > mins or mins > p60 * 90 + (app-p60) * 59 + 1e-8:
        raise ValueError("minutes incompatible with appearance and 60+ probabilities")
    appearance_points = float(app + p60)
    goal_points = float(mu_goal * PHASE10_GOAL_POINTS.get(pos, 0.0)) if np.isfinite(mu_goal) else np.nan
    assist_points = float(mu_assist * PHASE10_ASSIST_POINTS) if np.isfinite(mu_assist) else np.nan

    minutes_pmf = _vx_phase10_minutes_distribution(int(p["player_code"]), app, p60, mins, history)
    no_concede_uncond = 0.0
    clean_sheet_points = 0.0
    gc_deduction = 0.0
    save_points = 0.0
    save_prob = 0.0
    for m_played, p_m in minutes_pmf:
        if m_played <= 0 or p_m <= 0:
            continue
        no_concede = math.exp(-lam_against * min(1.0, m_played / 90.0))
        no_concede_uncond += p_m * no_concede
        if m_played >= 60.0:
            clean_sheet_points += p_m * no_concede * PHASE10_CS_POINTS.get(pos, 0.0)
        if pos in {"GK", "DEF"}:
            gc_mu = float(lam_against * m_played / 90.0)
            gc_deduction -= p_m * _vx_phase10_expected_floor_poisson(gc_mu, 2)
        if pos == "GK":
            save_mu = float(max(0.0, p["saves_per90"]) * m_played / 90.0)
            save_prob += p_m * _vx_phase10_prob_ge_poisson(save_mu, 3)
            save_points += p_m * _vx_phase10_expected_floor_poisson(save_mu, 3)
    player_cs_prob = float(no_concede_uncond / app) if app > 1e-12 else 0.0

    penalty_save_points = 0.0
    if pos == "GK":
        penalty_save_points = float(app * max(0.0, p["penalty_saves_per_appearance"]) * PHASE10_PENALTY_SAVE_POINTS)

    defcon_points = float(PHASE10_DEFCON_POINTS * np.clip(p["defcon_probability"], 0.0, 1.0))
    bonus_points = float(app * max(0.0, p["bonus_points_per_appearance"]))

    yellow = float(app * max(0.0, p["yellow_cards_per_appearance"]))
    red = float(app * max(0.0, p["red_cards_per_appearance"]))
    own = float(app * max(0.0, p["own_goals_per_appearance"]))
    pmiss = float(app * max(0.0, p["penalty_misses_per_appearance"]))
    negative = float(
        yellow * PHASE10_YELLOW_POINTS
        + red * PHASE10_RED_POINTS
        + own * PHASE10_OWN_GOAL_POINTS
        + pmiss * PHASE10_PENALTY_MISS_POINTS
    )
    card_probability = float(np.clip(app * min(1.0, max(0.0, p["yellow_cards_per_appearance"] + p["red_cards_per_appearance"])), 0.0, 1.0))

    xpts = float(
            appearance_points + goal_points + assist_points + clean_sheet_points
            + gc_deduction + save_points + penalty_save_points + defcon_points
            + bonus_points + negative
        )
    samples = _vx_phase10_simulate_fixture_return(row, features, history)
    return {"fixture_expected_points": xpts, "minutes_pmf": minutes_pmf,
            "distribution_model": PHASE10_RETURN_MODEL, **_vx_phase10_return_stats(samples)}
