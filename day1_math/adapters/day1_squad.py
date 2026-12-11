"""Day 1 pinned Phase 11: legal XI, captain ranking and single free-transfer shortlist.
Research only, from already assembled, validated pre-deadline features (not a
manager feed or multi-move chip planner). Prices are in millions, not tenths.
Source SHA-256: 8b9b0654308562da96b14afb9df6df957cacf2391277b463352c338705b3847e.
"""
from collections import Counter
from itertools import combinations
from math import isfinite

import numpy as np
import pandas as pd

PHASE11_DIFFERENTIAL_OWNERSHIP_MAX = 10.0

def _vx_phase11_best_lineup(frame, score_col="final_gameweek_xpts"):
    if not isinstance(frame, pd.DataFrame) or frame.empty or score_col not in frame.columns:
        return pd.DataFrame(), pd.DataFrame()
    f = frame.copy()
    f[score_col] = pd.to_numeric(f[score_col], errors="coerce")
    f = f.dropna(subset=["player_id", "position", score_col]).copy()
    groups = {pos: f.loc[f["position"].astype(str).str.upper().eq(pos)].copy() for pos in ("GK", "DEF", "MID", "FWD")}
    if len(groups["GK"]) < 1 or len(groups["DEF"]) < 3 or len(groups["MID"]) < 2 or len(groups["FWD"]) < 1:
        return pd.DataFrame(), pd.DataFrame()
    best_ids = None
    best_score = -np.inf
    gk_ids = groups["GK"]["player_id"].astype(int).tolist()
    def ids(pos): return groups[pos]["player_id"].astype(int).tolist()
    score_map = f.set_index("player_id")[score_col].to_dict()
    for gk in gk_ids:
        for nd in range(3, 6):
            for nm in range(2, 6):
                nf = 10 - nd - nm
                if nf < 1 or nf > 3:
                    continue
                if nd > len(ids("DEF")) or nm > len(ids("MID")) or nf > len(ids("FWD")):
                    continue
                for dc in combinations(ids("DEF"), nd):
                    for mc in combinations(ids("MID"), nm):
                        for fc in combinations(ids("FWD"), nf):
                            chosen = (gk,) + dc + mc + fc
                            sc = float(sum(float(score_map[x]) for x in chosen))
                            if sc > best_score:
                                best_score = sc
                                best_ids = set(chosen)
    if not best_ids:
        return pd.DataFrame(), pd.DataFrame()
    xi = f.loc[f["player_id"].isin(best_ids)].copy()
    bench = f.loc[~f["player_id"].isin(best_ids)].copy()
    return xi, bench



def _vx_phase11_team_counts(frame):
    if not isinstance(frame, pd.DataFrame) or frame.empty:
        return {}
    return frame.groupby("team_id").size().astype(int).to_dict()


def _vx_phase11_legal_single_swap(squad, out_row, in_row, bank):
    if str(out_row["position"]) != str(in_row["position"]):
        return False
    available = float(bank) + float(out_row["selling_price"])
    if float(in_row["price"]) > available + 1e-9:
        return False
    counts = _vx_phase11_team_counts(squad)
    out_team = int(out_row["team_id"]); in_team = int(in_row["team_id"])
    counts[out_team] = counts.get(out_team, 0) - 1
    counts[in_team] = counts.get(in_team, 0) + 1
    return max(counts.values() or [0]) <= 3


def evaluate(squad, incoming, *, bank, gameweek_weights):
    """Return ranked IDs and scored, non-actionable free-transfer options. No writes."""
    squad = pd.DataFrame(squad).copy()
    pool = pd.DataFrame(incoming).copy()
    if not isfinite(bank) or bank < 0 or not gameweek_weights:
        raise ValueError("invalid bank or gameweek weights")
    if not all(type(k) is int and 1 <= k <= 38 and isfinite(v) and v > 0 for k,v in gameweek_weights.items()):
        raise ValueError("invalid gameweek weights")
    if len(squad) != 15 or Counter(squad["position"]) != {"GK":2,"DEF":5,"MID":5,"FWD":3}:
        raise ValueError("invalid squad composition")
    if squad.groupby("team_id").size().max() > 3:
        raise ValueError("too many players from one club")
    for frame in (squad,pool):
        if frame.empty:
            continue
        for key in ("player_id","team_id"):
            if not all(type(value) is int and value > 0 for value in frame[key].tolist()):
                raise ValueError("invalid identity")
        if frame["player_id"].duplicated().any():
            raise ValueError("duplicate player")
        if not frame["position"].isin(["GK","DEF","MID","FWD"]).all():
            raise ValueError("invalid position")
        for col in ("final_gameweek_xpts","next_3_xpts","next_5_xpts","phase11_weighted_horizon_xpts",
                    "selling_price" if frame is squad else "price"):
            if not np.isfinite(frame[col].astype(float)).all():
                raise ValueError("missing required "+col)
        if (frame["selling_price" if frame is squad else "price"] <= 0).any():
            raise ValueError("nonpositive price")
        if "overall_selected_by_percent" not in frame:
            frame["overall_selected_by_percent"] = np.nan
    if pool.empty:
        pool = squad.iloc[0:0].copy()
        pool["decision_pool_ready"] = pd.Series(dtype=bool)
    elif not all(type(v) is bool for v in pool["decision_pool_ready"].tolist()):
        raise ValueError("ambiguous decision readiness")
    phase11_current_squad_state = squad
    phase11_player_decision_pool = pool
    _gw_weights = dict(gameweek_weights)
    PHASE11_BANK = bank
    PHASE11_SQUAD_STATE_STATUS = "RESEARCH_ONLY"
    PHASE11_UPSTREAM_RELEASED = PHASE11_SQUAD_STATE_FRESH = PHASE11_BEFORE_DEADLINE = False
    phase11_recommended_lineup = pd.DataFrame()
    phase11_bench_order = pd.DataFrame()
    phase11_best_goalkeeper = pd.DataFrame()
    if not phase11_current_squad_state.empty:
        phase11_recommended_lineup, _bench = _vx_phase11_best_lineup(phase11_current_squad_state, "final_gameweek_xpts")
        if not phase11_recommended_lineup.empty:
            phase11_recommended_lineup = phase11_recommended_lineup.sort_values(["position", "final_gameweek_xpts"], ascending=[True, False]).reset_index(drop=True)
            _bench_gk = _bench.loc[_bench["position"].eq("GK")].copy()
            _bench_out = _bench.loc[~_bench["position"].eq("GK")].sort_values("final_gameweek_xpts", ascending=False).copy()
            _bench_out["bench_order"] = np.arange(1, len(_bench_out) + 1)
            if not _bench_gk.empty:
                _bench_gk["bench_order"] = 4
            phase11_bench_order = pd.concat([_bench_out, _bench_gk], ignore_index=True)
            phase11_best_goalkeeper = phase11_recommended_lineup.loc[phase11_recommended_lineup["position"].eq("GK")].copy()

    # ------------------------------
    # CAPTAINCY
    # ------------------------------
    phase11_captain_rankings = pd.DataFrame()
    PHASE11_BEST_CAPTAIN = None
    PHASE11_BEST_VICE = None
    PHASE11_SAFE_CAPTAIN = None
    PHASE11_CEILING_CAPTAIN = None
    PHASE11_DIFFERENTIAL_CAPTAIN = None
    if not phase11_recommended_lineup.empty:
        _cap = phase11_recommended_lineup.copy()
        _cap["captain_ev"] = 2.0 * pd.to_numeric(_cap["final_gameweek_xpts"], errors="coerce")

        # Mean xPts remains the canonical captain EV. "Safe" and "ceiling" labels
        # now use the explicit Phase-10 return distribution rather than the
        # uncalibrated Phase-3 confidence index.
        for _c in ("return_p25", "return_p50", "return_p90", "prob_10_plus", "prob_15_plus"):
            if _c not in _cap.columns:
                _cap[_c] = np.nan
            _cap[_c] = pd.to_numeric(_cap[_c], errors="coerce")
        _cap["safe_captain_score"] = _cap["return_p50"].where(
            _cap["return_p50"].notna(), pd.to_numeric(_cap["final_gameweek_xpts"], errors="coerce")
        )
        _cap["ceiling_captain_score"] = _cap["prob_10_plus"].where(
            _cap["prob_10_plus"].notna(), 0.0
        )

        _cap = _cap.sort_values(
            ["final_gameweek_xpts", "prob_10_plus", "return_p90"],
            ascending=False, na_position="last"
        ).reset_index(drop=True)
        _cap["captain_rank"] = np.arange(1, len(_cap) + 1)
        phase11_captain_rankings = _cap.copy()
        PHASE11_BEST_CAPTAIN = _cap.iloc[0].to_dict()
        if len(_cap) > 1:
            PHASE11_BEST_VICE = _cap.iloc[1].to_dict()

        _safe = _cap.sort_values(
            ["safe_captain_score", "return_p25", "final_gameweek_xpts"],
            ascending=False, na_position="last"
        )
        PHASE11_SAFE_CAPTAIN = _safe.iloc[0].to_dict() if not _safe.empty else None

        _ceil = _cap.sort_values(
            ["prob_10_plus", "prob_15_plus", "return_p90", "final_gameweek_xpts"],
            ascending=False, na_position="last"
        )
        PHASE11_CEILING_CAPTAIN = _ceil.iloc[0].to_dict() if not _ceil.empty else None

        own_signal_col = "eo_top_1k" if "eo_top_1k" in _cap.columns and _cap["eo_top_1k"].notna().any() else "overall_selected_by_percent"
        _diff = _cap.loc[
            pd.to_numeric(_cap.get(own_signal_col), errors="coerce").fillna(100.0)
            <= PHASE11_DIFFERENTIAL_OWNERSHIP_MAX
        ].copy()
        if not _diff.empty:
            floor = float(_cap["final_gameweek_xpts"].max()) * 0.75
            _diff = _diff.loc[_diff["final_gameweek_xpts"] >= floor].sort_values(
                ["prob_10_plus", "return_p90", "final_gameweek_xpts"],
                ascending=False, na_position="last"
            )
            if not _diff.empty:
                row = _diff.iloc[0].to_dict()
                row["differential_source"] = "TOP_1K_EO" if own_signal_col == "eo_top_1k" else "OVERALL_OWNERSHIP_FALLBACK"
                PHASE11_DIFFERENTIAL_CAPTAIN = row

    # ------------------------------
    _transfer_rows = []
    if not phase11_current_squad_state.empty and np.isfinite(PHASE11_BANK):
        current_ids = set(phase11_current_squad_state["player_id"].astype(int))
        incoming_pool = phase11_player_decision_pool.loc[
            phase11_player_decision_pool["decision_pool_ready"]
            & ~phase11_player_decision_pool["player_id"].isin(current_ids)
        ].copy()
        for _, out_row in phase11_current_squad_state.iterrows():
            out_id = int(out_row["player_id"])
            for _, in_row in incoming_pool.loc[incoming_pool["position"].eq(out_row["position"])].iterrows():
                if not _vx_phase11_legal_single_swap(phase11_current_squad_state, out_row, in_row, PHASE11_BANK):
                    continue
                g1 = float(in_row["final_gameweek_xpts"] - out_row["final_gameweek_xpts"])
                g3 = float(in_row["next_3_xpts"] - out_row["next_3_xpts"])
                g5 = float(in_row["next_5_xpts"] - out_row["next_5_xpts"])
                wh = float(in_row["phase11_weighted_horizon_xpts"] - out_row["phase11_weighted_horizon_xpts"])
                horizon_avg = wh / max(1e-9, sum(_gw_weights.values()))
                utility = 0.65 * g1 + 0.35 * horizon_avg
                conf = float(in_row.get("player_model_confidence", 0.0) or 0.0)
                # Confidence remains visible for diagnosis but does not alter transfer
                # utility until its relationship with forecast error is calibrated.
                risk_adjusted = utility
                _transfer_rows.append({
                    "out_player_id": out_id,
                    "out_player_name": out_row.get("player_name"),
                    "out_team_id": int(out_row["team_id"]),
                    "in_player_id": int(in_row["player_id"]),
                    "in_player_name": in_row.get("player_name"),
                    "in_team_id": int(in_row["team_id"]),
                    "position": str(out_row["position"]),
                    "out_selling_price": float(out_row["selling_price"]),
                    "in_price": float(in_row["price"]),
                    "bank_after": float(PHASE11_BANK + float(out_row["selling_price"]) - float(in_row["price"])),
                    "gain_next_gw": g1,
                    "gain_next_3": g3,
                    "gain_next_5": g5,
                    "weighted_horizon_gain": wh,
                    "decision_utility": float(utility),
                    "risk_adjusted_utility": float(risk_adjusted),
                    "incoming_confidence": conf,
                    "incoming_overall_ownership": float(in_row["overall_selected_by_percent"]) if np.isfinite(in_row["overall_selected_by_percent"]) else np.nan,
                    "incoming_top_1k_eo": float(in_row.get("eo_top_1k")) if np.isfinite(pd.to_numeric(in_row.get("eo_top_1k"), errors="coerce")) else np.nan,
                    "squad_state_status": PHASE11_SQUAD_STATE_STATUS,
                    "actionable": bool(PHASE11_UPSTREAM_RELEASED and PHASE11_SQUAD_STATE_FRESH and PHASE11_BEFORE_DEADLINE),
                })
    phase11_transfer_shortlist = pd.DataFrame(_transfer_rows)
    if not phase11_transfer_shortlist.empty:
        phase11_transfer_shortlist = phase11_transfer_shortlist.sort_values(
            ["risk_adjusted_utility", "gain_next_5", "gain_next_gw"], ascending=False
        ).reset_index(drop=True)
        phase11_transfer_shortlist["transfer_rank"] = np.arange(1, len(phase11_transfer_shortlist) + 1)

    return {
        "xi": phase11_recommended_lineup["player_id"].tolist(),
        "bench": phase11_bench_order["player_id"].tolist(),
        "captain": int(PHASE11_BEST_CAPTAIN["player_id"]),
        "vice": int(PHASE11_BEST_VICE["player_id"]),
        "safe": int(PHASE11_SAFE_CAPTAIN["player_id"]),
        "ceiling": int(PHASE11_CEILING_CAPTAIN["player_id"]),
        "differential": int(PHASE11_DIFFERENTIAL_CAPTAIN["player_id"]) if PHASE11_DIFFERENTIAL_CAPTAIN else None,
        "single_free_transfers": phase11_transfer_shortlist.to_dict("records"),
    }
