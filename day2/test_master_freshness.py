"""Release freshness checks for Day 2's canonical player edition."""
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
import unittest

from day2.master import MODEL, canonical_view


class CanonicalFreshnessTests(unittest.TestCase):
    def setUp(self):
        self.cutoff = datetime(2026, 12, 15, 1, 56, tzinfo=timezone.utc)
        self.target = (self.cutoff + timedelta(days=4)).isoformat()
        self.bootstrap = {"events": [{"id": 1, "deadline_time": "2026-08-15T11:00:00Z"},
                                     {"id": 16, "deadline_time": self.target}],
                          "elements": []}
        self.tables = {key: [] for key in ("player_fixture", "player_gameweek",
                                           "player_horizon", "team_fixture")}

    def validate(self, now, *, forecast_gw=16):
        metadata = dict(season="2026-27", start_gameweek=forecast_gw, through_gameweek=38,
                        calculated_at=self.cutoff.isoformat(), target_deadline=self.target,
                        provider_commit="b" * 40, selected_math={"player_forecast": MODEL})
        raw = json.dumps(dict(metadata=dict(metadata, scope="fresh_draft_forecast_no_model_promotion",
                                          official_source_sha256={}),
                              tables=self.tables, roster=[], pending_fixtures=[])).encode()
        receipt = dict(metadata, schema_version=1, scope="verified_live_draft_no_consumer_activation",
                       source_sha256={}, engine_commit="a" * 40, run_id="123",
                       rows={key: 0 for key in self.tables}, forecast_sha256=sha256(raw).hexdigest())
        return canonical_view(raw, receipt, self.bootstrap, getattr(self, "fixtures", []), 16, now=now)

    def test_old_forecast_passes_when_every_finished_match_is_included(self):
        self.fixtures = [{"id": 1, "event": 15, "team_h": 1, "team_a": 2, "finished": True,
                          "kickoff_time": (self.cutoff - timedelta(hours=3)).isoformat()}]
        self.assertEqual(self.validate(self.cutoff + timedelta(hours=40))["start_gameweek"], 16)

    def test_forecast_made_before_a_finished_match_stops(self):
        self.fixtures = [{"id": 1, "event": 15, "team_h": 1, "team_a": 2, "finished": True,
                          "kickoff_time": (self.cutoff - timedelta(hours=1)).isoformat()}]
        with self.assertRaisesRegex(ValueError, r"before the latest finished match"):
            self.validate(self.cutoff + timedelta(hours=1))

    def test_wrong_gameweek_is_not_reported_as_stale(self):
        with self.assertRaisesRegex(ValueError, "does not match the current FPL"):
            self.validate(self.cutoff + timedelta(hours=1), forecast_gw=15)

    def test_future_cutoff_and_closed_deadline_fail(self):
        for now in (self.cutoff - timedelta(seconds=1), datetime.fromisoformat(self.target)):
            with self.subTest(now=now), self.assertRaisesRegex(ValueError, "does not match"):
                self.validate(now)
