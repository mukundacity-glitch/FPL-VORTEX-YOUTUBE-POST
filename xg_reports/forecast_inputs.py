"""Bind the original report calculations to the verified canonical edition."""
from collections import defaultdict
from datetime import datetime, timezone
import json
from pathlib import Path

from vortex.day1_master_xpts import MASTER_ORIGIN, canonical_view
from xg_reports.analysis import load_edition


def install(notebook, edition):
    """Reuse one published forecast; preserve notebook rankings and chip math."""
    edition = Path(edition)
    raw = (edition / "current-predictions.json").read_bytes()
    receipt = json.loads((edition / "receipt.json").read_bytes())

    def master(snapshot, weeks):
        boot = dict(elements=snapshot.players, events=snapshot.events)
        now = datetime.now(timezone.utc)
        doc, checked = load_edition(edition, boot, snapshot.fixtures, now)
        if checked != receipt or (edition / "current-predictions.json").read_bytes() != raw:
            raise ValueError("Forecast edition changed during report generation")
        # Keep the established full-season schema, model, roster, schedule and
        # per-fixture/weekly reconciliation gates, in addition to the next-GW gate.
        canonical_view(raw, receipt, boot, snapshot.fixtures, snapshot.gameweek(), now=now)
        tables = doc["tables"]
        weekly = {(r["player_id"], r["gameweek"]): r for r in tables["player_gameweek"]}
        groups = defaultdict(list)
        for row in tables["player_fixture"]:
            groups[row["player_id"], row["gameweek"]].append(row)
        teams = {row["fixture_id"]: row for row in tables["team_fixture"]}
        calendar = notebook.fixture_calendar(snapshot.gameweek(), snapshot.teams.keys(),
                                               teams.values(), doc["pending_fixtures"])
        provenance = dict(fixture_calendar=calendar, engine_commit=receipt["engine_commit"],
                          provider_commit=receipt["provider_commit"],
                          source_mode="canonical_published_edition",
                          receipt_sha256=receipt["forecast_sha256"],
                          calculated_at=receipt["calculated_at"], scope=receipt["scope"],
                          model=receipt["selected_math"]["player_forecast"])
        return weekly, groups, teams, provenance

    # The two report builders resolve this function at runtime. Neither can
    # launch the old embedded engine once a verified edition is supplied.
    notebook._master_forecast = master
    original_next6 = notebook.build_next6_xpts_players
    original_chip = notebook.build_chip_strategy
    original_footer = notebook._footer

    def next6(*args, **kwargs):
        plan = original_next6(*args, **kwargs)
        plan["source"] = "Verified Vortex FPL Data forecast edition"
        return plan

    def chip(*args, **kwargs):
        result = original_chip(*args, **kwargs)
        result.extra["forecast"] = "Vortex FPL Data · verified xPts"
        result.extra["sources"] = [*result.extra["sources"], MASTER_ORIGIN]
        return result

    def footer(draw, lines, *args, **kwargs):
        lines = ["Verified Vortex FPL Data forecast edition · shared report inputs."
                 if line == "Independent local VORTEX forecast engine · no runtime link to MY-FPL-DATA."
                 else line for line in lines]
        return original_footer(draw, lines, *args, **kwargs)

    notebook.build_next6_xpts_players = next6
    notebook.build_chip_strategy = chip
    notebook._footer = footer
