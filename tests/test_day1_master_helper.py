import unittest
from datetime import datetime, timezone, timedelta

from vortex.day1_master_helper import validate_metadata


class MasterHelperContractTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 12, 10, 1, tzinfo=timezone.utc)
        self.deadline = self.now + timedelta(days=2)
        self.meta = dict(start_gameweek=15, last_gameweek=38,
                         source_effective_at=(self.now-timedelta(minutes=5)).isoformat(),
                         generated_at=self.now.isoformat(),
                         target_deadline=self.deadline.isoformat(),
                         scope="private_research", production_release_enabled=False)

    def check(self, meta):
        return validate_metadata(meta, target=15, deadline=self.deadline, now=self.now)

    def test_current_remaining_season(self):
        self.check(self.meta)

    def test_reject_stale(self):
        with self.assertRaisesRegex(ValueError, "stale"):
            self.check(dict(self.meta, source_effective_at=(self.now-timedelta(hours=1)).isoformat()))

    def test_reject_incomplete_or_wrong_gameweek(self):
        for changes in (dict(start_gameweek=16), dict(last_gameweek=20)):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.check(dict(self.meta, **changes))

    def test_reject_release_override(self):
        with self.assertRaisesRegex(ValueError, "research model contract"):
            self.check(dict(self.meta, production_release_enabled=True))

    def test_reject_mismatched_deadline(self):
        with self.assertRaisesRegex(ValueError, "deadline"):
            self.check(dict(self.meta, target_deadline=(self.deadline+timedelta(hours=1)).isoformat()))
