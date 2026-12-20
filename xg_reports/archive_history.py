"""Bounded, explicitly labelled archive lag for the opponent-exploit matrix.

Keep the imported notebook byte-for-byte intact. Only the history input to its
opponent-exploit renderer may roll back one round, and only when the original
archive validator confirms that all earlier completed fixtures are covered.
"""
from __future__ import annotations


def _availability_error(error, through, year, archive_url):
    # These errors mean observations are absent, not mathematically invalid.
    # The generic messages may refer to an older round; the retry below must
    # validate that entire earlier history, so they cannot mask an older gap.
    if isinstance(error, ValueError):
        return str(error) in {
            "Incomplete archive coverage",
            f"Missing archive fixtures GW{through}",
            "Empty archive",
        }
    response = getattr(error, "response", None)
    if response is None or response.status_code != 404:
        return False
    return response.url in {
        archive_url(year, name, through)
        for name in ("matches.csv", "shots.csv", "playermatchstats.csv")
    }


def install(notebook):
    """Adapt only the opponent report; all other reports keep the live period."""
    original_render = notebook.exploit_main
    original_context = notebook._new_context

    def render():
        models, boot, fixtures, now, snapshot = original_context()
        period = notebook.reporting_period(boot, fixtures)
        requested = period["gameweek"]
        target = snapshot.gameweek()
        if not requested or not target:
            raise ValueError("No completed history or future deadline")
        year = int(models["season_id"](snapshot, now).split("-")[0])
        actual_period = period
        render_fixtures = fixtures
        deferred = []
        reason = None
        with notebook.requests.Session() as session:
            try:
                history = models["positional_history"](
                    snapshot, requested, year, session
                )
            except Exception as error:
                if requested <= 1 or not _availability_error(
                    error, requested, year, notebook.archive_url
                ):
                    raise
                # Defer the entire newest round, not individual missing rows.
                # Keep future fixtures for recommendations. The snapshot also
                # retains the full schedule for the original scoring model.
                deferred = [
                    f["id"] for f in period["fixtures"]
                    if f["event"] == requested
                ]
                if not deferred:
                    raise
                deferred_set = set(deferred)
                render_fixtures = [
                    f for f in fixtures if f["id"] not in deferred_set
                ]
                actual_period = notebook.reporting_period(boot, render_fixtures)
                if actual_period["gameweek"] != requested - 1:
                    raise
                # The exact same strict archive/identity/linked-npxG validator
                # runs again. No partial or older invalid history is accepted.
                history = models["positional_history"](
                    snapshot, requested - 1, year, session
                )
                reason = (
                    f"GW{requested} positional shot/appearance archive not "
                    "fully available; newest round deferred."
                )
                print(
                    f"OPPONENT_EXPLOIT: {reason} Verified history through "
                    f"GW{requested - 1}; target GW{target}; "
                    f"deferred fixture IDs: {sorted(deferred)}"
                )

        actual = actual_period["gameweek"]
        # The immutable renderer computes its own title, period metadata and
        # player recommendations. Supply the exact verified historical cut
        # and reuse the validated archive result instead of fetching it twice.
        def verified_history(s, through, archive_year, session):
            if s is not snapshot or through != actual or archive_year != year:
                raise ValueError("Opponent history cutoff changed during render")
            return history

        render_models = dict(models, positional_history=verified_history)
        notebook._new_context = lambda: (
            render_models, boot, render_fixtures, now, snapshot
        )
        try:
            result = original_render()
        finally:
            notebook._new_context = original_context
        if result is None:
            return result
        metadata_path = notebook.resolve_out_dir(None) / "OPPONENT_EXPLOIT" / "1.metadata.json"
        metadata = notebook.json.loads(metadata_path.read_text())
        if (
            metadata.get("history_through") != actual
            or metadata.get("gameweek") != actual
            or metadata.get("fixture_count") != actual_period["fixture_count"]
            or metadata.get("target_gw") != target
        ):
            raise ValueError("Opponent report does not identify its verified history")
        metadata["archive_history"] = {
            "status": "latest_round_pending" if deferred else "current",
            "requested_through": requested,
            "verified_through": actual,
            "verified_fixture_count": actual_period["fixture_count"],
            "deferred_fixture_ids": sorted(deferred),
            "reason": reason,
        }
        notebook._atomic_json(metadata_path, metadata)
        return result

    notebook.exploit_main = render
