from datetime import datetime, timezone
import unittest

from day2.elite_transfers import copy, latest


NOW = datetime(2026, 12, 14, tzinfo=timezone.utc)
BOOT = dict(events=[
    dict(id=14, deadline_time="2026-12-05T12:00:00Z", is_current=False),
    dict(id=15, deadline_time="2026-12-12T12:00:00Z", is_current=True),
    dict(id=16, deadline_time="2026-12-19T12:00:00Z", is_current=False),
], elements=[dict(id=i, web_name=n) for i, n in enumerate(("Out", "In", "Other"), 1)])


def provider(path):
    if "standings" in path:
        return dict(league=dict(name="Overall", league_type="s", scoring="c"),
                    standings=dict(results=[dict(rank_sort=i, entry=100+i) for i in (1, 2, 3)]))
    entry = int(path.split("/")[1])
    records = [dict(entry=entry, event=16, element_out=3, element_in=2,
                    time="2026-12-13T15:00:00Z")]
    if entry in (101, 102):
        transfer = dict(entry=entry, event=15, element_out=1, element_in=2,
                        time="2026-12-07T15:00:00Z")
        records.extend([transfer, dict(transfer)])
    return records


class EliteTransferTests(unittest.TestCase):
    def test_uses_locked_round_and_counts_distinct_managers(self):
        row = latest(BOOT, now=NOW, get=provider, size=3)
        self.assertEqual((row["gw"], row["out"], row["into"], row["managers"]), (15, "Out", "In", 2))
        self.assertIn("Out → In", copy(row)[0])
        self.assertIn("locked Gameweek 15", copy(row)[1])

    def test_partial_provider_failure_returns_no_claim(self):
        def broken(path):
            if "/102/" in path:
                raise TimeoutError()
            return provider(path)
        row = latest(BOOT, now=NOW, get=broken, size=3)
        self.assertEqual(row["state"], "VERIFIED DATA UNAVAILABLE")
        self.assertEqual(copy(row)[1], "")

    def test_transfers_with_wrong_manager_never_count(self):
        def broken(path):
            return provider(path.replace("/102/", "/101/"))
        self.assertEqual(latest(BOOT, now=NOW, get=broken, size=3)["state"],
                         "VERIFIED DATA UNAVAILABLE")

    def test_incomplete_standings_do_not_become_top_1000(self):
        self.assertEqual(latest(BOOT, now=NOW, get=provider, size=4)["state"],
                         "VERIFIED DATA UNAVAILABLE")

    def test_tie_is_labelled(self):
        def tied(path):
            records = provider(path)
            if "/102/" in path:
                for row in records:
                    if row["event"] == 15:
                        row["element_out"] = 3
            return records
        row = latest(BOOT, now=NOW, get=tied, size=3)
        self.assertTrue(row["tied"])
        self.assertIn("joint most common", copy(row)[1])
