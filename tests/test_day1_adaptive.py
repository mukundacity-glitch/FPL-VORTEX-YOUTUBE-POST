import copy
import unittest
from datetime import datetime, timezone, timedelta

from vortex.day1_engine.snapshot import create_snapshot
from vortex.day1_engine.adaptive import (
    gameweek_context, manager_points, status_narration, revision_identity,
)

NOW = datetime(2026, 8, 15, 15, tzinfo=timezone.utc)


def match(i, **changes):
    row = dict(id=i, event=1, team_h=1, team_a=2,
               kickoff_time="2026-08-15T14:00:00Z", started=False,
               finished=False, finished_provisional=False, minutes=0,
               team_h_score=None, team_a_score=None)
    row.update(changes)
    return row


def finished(i, **changes):
    return match(i, **dict(dict(started=True, minutes=90, finished=True,
                                team_h_score=0, team_a_score=0), **changes))


def snap(matches, *, at=NOW, locked=False, live=None):
    boot = dict(events=[
        dict(id=1, deadline_time="2026-08-15T12:00:00Z",
             finished=locked, data_checked=locked),
        dict(id=2, deadline_time="2026-08-22T12:00:00Z", finished=False, data_checked=False),
    ], teams=[{"id": i} for i in range(1, 5)], element_types=[{"id": 1}],
        elements=[dict(id=i, team=1 if i < 12 else 3, element_type=1)
                  for i in range(1, 16)])
    live = {} if live is None else {"1": {"elements": live}}
    source_times = {"/bootstrap-static/": at.isoformat(), "/fixtures/": at.isoformat()}
    if live:
        source_times["/event/1/live/"] = at.isoformat()
    return create_snapshot(boot, matches, live, observed_at=at.isoformat(), source_times=source_times)


class AdaptiveTests(unittest.TestCase):
    def test_season_opening_and_pre_match(self):
        s = snap([match(1)], at=NOW-timedelta(hours=4))
        ctx = gameweek_context(s)
        self.assertEqual((ctx["review_gw"], ctx["preview_gw"], ctx["mode"]), (None, 1, "PRE_MATCH"))
        self.assertTrue(ctx["season_opening"])
        self.assertEqual(ctx["completed_count"], 0)
        self.assertEqual(manager_points(s, ctx)["official_points"], None)

    def test_live_without_full_time(self):
        s = snap([match(1, started=True, minutes=30, team_h_score=0, team_a_score=1)])
        ctx = gameweek_context(s)
        self.assertEqual(ctx["mode"], "LIVE")
        self.assertEqual((ctx["completed_count"], ctx["live_count"], ctx["remaining_count"]), (0,1,1))
        self.assertTrue(ctx["bonus_may_change"])

    def test_partial_and_provisional_full_time(self):
        s = snap([finished(1, finished=False, finished_provisional=True),
                  match(2, kickoff_time="2026-08-16T15:00:00Z")])
        ctx = gameweek_context(s)
        self.assertEqual(ctx["mode"], "PARTIAL")
        self.assertEqual(ctx["fixture_states"], {1:"FULL_TIME_PROVISIONAL", 2:"SCHEDULED"})
        self.assertEqual(ctx["double_or_more_team_ids"], [1,2])
        self.assertEqual(ctx["player_remaining_fixtures"][1], [2])
        self.assertNotIn(12, ctx["player_remaining_fixtures"])
        self.assertEqual(ctx["blank_team_ids"], [3,4])

    def test_all_full_time_not_locked_and_final(self):
        self.assertEqual(gameweek_context(snap([finished(1)]))["mode"], "PROVISIONAL")
        ctx = gameweek_context(snap([finished(1)], locked=True))
        self.assertEqual(ctx["mode"], "FINAL")
        self.assertFalse(ctx["autosubs_may_change"])
        self.assertEqual(gameweek_context(snap([finished(1, finished=False,
            finished_provisional=True)], locked=True))["mode"], "PROVISIONAL")

    def test_unassigned_unscheduled_and_past_kickoff_are_not_results(self):
        ctx = gameweek_context(snap([match(1, kickoff_time=None), match(2),
                                    match(3, event=None, kickoff_time=None),
                                    match(4, event=2)]))
        self.assertEqual(ctx["fixture_states"], {1:"UNSCHEDULED", 2:"AWAITING_STATUS"})
        self.assertEqual(ctx["unassigned_fixture_ids"], [3])
        self.assertEqual(ctx["remaining_count"], 2)

    def test_blank_and_rescheduled(self):
        ctx = gameweek_context(snap([match(1, event=2)]))
        self.assertTrue(ctx["blank_gameweek"])
        self.assertEqual(ctx["mode"], "PROVISIONAL")
        self.assertEqual(ctx["blank_team_ids"], [1,2,3,4])
        self.assertEqual(gameweek_context(snap([], locked=True))["mode"], "FINAL")

    def test_season_end(self):
        ctx = gameweek_context(snap([match(1, event=2)], at=NOW+timedelta(days=8)))
        self.assertTrue(ctx["season_closing"])
        self.assertIsNone(ctx["preview_gw"])
        self.assertEqual(ctx["review_gw"], 2)
        self.assertIn("no upcoming", status_narration(ctx))

    def test_observed_points_and_missing_data(self):
        records = [dict(id=i, stats={"total_points": 2}) for i in range(1,16)]
        records[1]["stats"]["total_points"] = -1
        s = snap([match(1, started=True)], live=records)
        ctx = gameweek_context(s)
        entry = dict(entry_history=dict(event=1, event_transfers_cost=4, points=99, overall_rank=42),
                     picks=[dict(element=i,multiplier=2 if i==1 else 1 if i<=11 else 0)
                            for i in range(1,16)])
        p = manager_points(s, ctx, entry)
        self.assertEqual((p["observed_gross"], p["observed_net"]), (21,17))
        self.assertIsNone(p["official_points"])
        self.assertIsNone(p["official_rank"])
        self.assertIn("provisional net points are 17", status_narration(ctx,p))
        s2 = snap([match(1, started=True)], live=records[1:])
        p2 = manager_points(s2,gameweek_context(s2),entry)
        self.assertEqual(p2["missing_player_ids"], [1])
        self.assertIsNone(p2["observed_net"])
        wrong = copy.deepcopy(entry)
        wrong["entry_history"]["event"] = 2
        with self.assertRaisesRegex(ValueError, "mismatch"):
            manager_points(s,ctx,wrong)
        final = snap([finished(1)], locked=True, live=records)
        self.assertEqual(manager_points(final,gameweek_context(final),entry)["official_rank"],42)

    def test_revision_stable_for_identical_facts_not_time_or_mode_changes(self):
        a = snap([finished(1)])
        b = snap([finished(1)], at=NOW+timedelta(minutes=5))
        c = snap([finished(1)], locked=True)
        key = lambda s, v="v1": revision_identity(s, gameweek_context(s), render_version=v)
        self.assertNotEqual(a.snapshot_id,b.snapshot_id)
        self.assertEqual(key(a),key(b))
        self.assertNotEqual(key(a),key(c))
        self.assertNotEqual(key(a),key(a,"v2"))
