"""Public, dependency-free Day 3 gate. Exit 75 means deferred, not delivered."""
from __future__ import annotations

import os
from datetime import datetime, timezone
from pathlib import Path

from day3.live_evidence import (
    _describe_fixtures, _pending_review_fixtures, _score_locked_gameweeks, _unfinished_prior_fixtures,
    _upcoming_event, get_json,
)


def check(loader=get_json, *, allow_partial=False):
    bootstrap = loader("/bootstrap-static/")
    fixtures = loader("/fixtures/")
    if not isinstance(bootstrap, dict) or not isinstance(fixtures, list) or not fixtures:
        raise RuntimeError("Invalid or empty official FPL response; cannot check Day 3 readiness")
    event = _upcoming_event(bootstrap, datetime.now(timezone.utc).isoformat())
    gw = int(event["id"])
    find_pending = _pending_review_fixtures if allow_partial else _unfinished_prior_fixtures
    pending = find_pending(fixtures, gw, _score_locked_gameweeks(bootstrap))
    if allow_partial and not any(row.get("event") == gw for row in fixtures):
        raise RuntimeError("No official fixtures for the upcoming planning Gameweek")
    return gw, event["deadline_time"], _describe_fixtures(pending, bootstrap)


def main(loader=get_json):
    allow_partial = os.environ.get("DAY3_ALLOW_PARTIAL") == "1"
    gw, deadline, pending = check(loader, allow_partial=allow_partial)
    if pending and not allow_partial:
        message = (f"DEFERRED: official statistics for GW{gw} planning are not ready. "
                   "No production or upload was started. Rerun Day 3 after FPL finalises the results.")
        print(f"{message}\n{pending}")
        if path := os.getenv("GITHUB_STEP_SUMMARY"):
            with Path(path).open("a", encoding="utf-8") as stream:
                print(message, file=stream)
        return 75
    # Write only validated values to Actions' line-oriented output file.
    datetime.fromisoformat(deadline.replace("Z", "+00:00"))
    if "\n" in deadline or "\r" in deadline:
        raise ValueError("Invalid official deadline")
    if path := os.getenv("GITHUB_OUTPUT"):
        with Path(path).open("a", encoding="utf-8") as stream:
            print(f"gw={gw}\ndeadline={deadline}", file=stream)
    if pending:
        message = f"GW{gw} planning can proceed using a provisional review snapshot."
        print(message)
        if path := os.getenv("GITHUB_STEP_SUMMARY"):
            with Path(path).open("a", encoding="utf-8") as stream:
                print(message, file=stream)
    print(f"Official fixture gate passed for GW{gw}. Evidence must be reverified during capture.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
