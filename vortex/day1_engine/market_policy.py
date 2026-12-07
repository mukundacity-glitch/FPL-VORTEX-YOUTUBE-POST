"""Frozen Day 1 selection policy from day3/transfer_desk.py at ba6cb14f83068ae224ebd0cdc5b1d92acb90e458; math unchanged."""

import math


# A blank is at most three points per completed gameweek. Retention is an
# estimate from official rounded ownership and event transfers, not a count
# of distinct managers. These gates apply only to the presentation's HOLD list.
HOLD_MAX_RECENT_POINTS = 3.0
HOLD_MIN_OWNERSHIP = 8.0
HOLD_MIN_RETAINED_PERCENT = 80.0
HOLD_PREFERRED_RETAINED_PERCENT = 95.0


def select_transfer_desk(players, *, total_managers, recent_performance,
                         effective_ownership=None, count=5):
    """Rank gross event transfers within direction; rank retained blanks by EO.

    Positive net transfers qualify for BUY; negative net transfers qualify for
    SELL. This gives each player one direction even when both volumes are high.
    HOLD excludes those leaders and requires evidence of poor recent returns,
    substantial ownership, and low selling relative to the estimated owner base.
    HOLD may contain fewer than count players (including none); count is a
    presentation maximum, not evidence that five suitable holds always exist.
    Never fill a short list with unrelated model picks.
    """
    import pandas as pd

    required = {"id", "selected_by_percent", "transfers_in_event", "transfers_out_event"}
    missing = sorted(required - set(players.columns))
    if missing:
        raise RuntimeError(f"Transfer Desk missing official fields: {missing}")
    if not math.isfinite(float(total_managers)) or float(total_managers) <= 0:
        raise RuntimeError("Transfer Desk requires the official total manager count")
    frame = players.copy().rename(columns={"id": "player_id"})
    for col in ("player_id", "selected_by_percent", "transfers_in_event", "transfers_out_event"):
        frame[col] = pd.to_numeric(frame[col], errors="coerce")
        if frame[col].isna().any() or not frame[col].map(math.isfinite).all() or frame[col].lt(0).any():
            raise RuntimeError(f"Transfer Desk invalid official field: {col}")
    if frame.player_id.le(0).any() or frame.player_id.mod(1).ne(0).any() or frame.player_id.duplicated().any():
        raise RuntimeError("Transfer Desk requires unique positive integer player IDs")
    if frame.selected_by_percent.gt(100).any():
        raise RuntimeError("Transfer Desk ownership exceeds 100 percent")
    frame["player_id"] = frame.player_id.astype(int)
    frame["net_transfers"] = frame.transfers_in_event - frame.transfers_out_event
    eo = pd.to_numeric(frame.player_id.map(effective_ownership or {}), errors="coerce")
    valid_eo = eo.notna() & eo.map(lambda value: math.isfinite(value) and value >= 0)
    frame["ownership_score"] = eo.where(valid_eo, frame.selected_by_percent)
    frame["ownership_source"] = valid_eo.map({True: "TOP_10K_EO", False: "OFFICIAL_OWNERSHIP"})

    # Approximate the owner base at the beginning of the current transfer event.
    owners = float(total_managers) * frame.selected_by_percent / 100
    starting_owners = owners - frame.transfers_in_event + frame.transfers_out_event
    frame["retained_percent_estimate"] = (
        100 * (1 - frame.transfers_out_event / starting_owners.where(starting_owners.gt(0)))
    ).clip(0, 100)

    def recent_average(pid):
        evidence = recent_performance.get(int(pid), {})
        points, games = evidence.get("points"), evidence.get("gameweeks")
        if points is not None and games and int(games) > 0:
            average = float(points) / int(games)
        elif evidence.get("form") is not None:
            # Unused players with form=0 have no evidence of a recent blank.
            row = frame.loc[frame.player_id.eq(pid)].iloc[0]
            minutes = pd.to_numeric(row.get("minutes"), errors="coerce")
            if pd.isna(minutes) or minutes <= 0:
                return float("nan")
            average = float(evidence["form"])
        else:
            return float("nan")
        return average if math.isfinite(average) else float("nan")

    frame["recent_average_points"] = frame.player_id.map(recent_average)
    buy = frame.loc[frame.net_transfers.gt(0)].sort_values(
        ["transfers_in_event", "net_transfers", "player_id"], ascending=[False, False, True]
    ).head(count)
    sell = frame.loc[frame.net_transfers.lt(0)].sort_values(
        ["transfers_out_event", "net_transfers", "player_id"], ascending=[False, True, True]
    ).head(count)
    used = set(buy.player_id) | set(sell.player_id)
    hold_candidates = frame.loc[
        ~frame.player_id.isin(used)
        & frame.ownership_score.ge(HOLD_MIN_OWNERSHIP)
        & frame.recent_average_points.le(HOLD_MAX_RECENT_POINTS)
        & frame.retained_percent_estimate.ge(HOLD_MIN_RETAINED_PERCENT)
    ].copy()
    # Prefer strongly retained blanks, then rank qualified near-misses by ownership.
    hold_candidates["preferred_retention"] = hold_candidates.retained_percent_estimate.ge(
        HOLD_PREFERRED_RETAINED_PERCENT
    )
    hold = hold_candidates.sort_values(
        ["preferred_retention", "ownership_score", "retained_percent_estimate", "player_id"],
        ascending=[False, False, False, True],
    ).head(count)
    groups = {"BUY": buy, "HOLD": hold, "SELL": sell}
    if any(len(groups[key]) != count for key in ("BUY", "SELL")):
        sizes = ", ".join(f"{key}={len(value)}" for key, value in groups.items())
        raise RuntimeError(f"Transfer Desk needs {count} qualifying BUY/SELL players ({sizes}); "
                           "refresh transfer/ownership/recent-points data; no unrelated fallback picks")
    return {key: group.to_dict("records") for key, group in groups.items()}

