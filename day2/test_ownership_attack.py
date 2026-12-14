import unittest

from day2.ownership_attack import select, spoken


def candidate(pid, **overrides):
    return dict(dict(id=pid, name=f"Pick {pid}", full_name=f"Player {pid}", pos="DEF",
                     start_probability=95, fixture_fdr=3, expected_points=4.5,
                     availability_status="A", availability_pct=100, projected_xg=.15,
                     projected_xa=.12), **overrides)


def inputs(weekly=None):
    def fetch(gw):
        if gw > 10:
            raise AssertionError("Unsettled GW history requested")
        rows = []
        for pid in range(1, 10):
            minutes, starts = (weekly or {}).get((pid, gw), (90, 1))
            rows.append(dict(id=pid, stats=dict(minutes=minutes, starts=starts,
                                               defensive_contribution=8)))
        return dict(elements=rows)
    return dict(safe_eo=True, target=12, protected_ids={9}, fetch=fetch,
                events=[dict(id=i, finished=i <= 10, data_checked=i <= 10) for i in range(1, 13)],
                eo_by_id={i: dict(eo_top_1k=x) for i, x in enumerate(
                    (5.0, 7.0, 4.999, 7.001, 6.0, 6.0, 6.0, 6.0, 6.0), 1)})


class OwnershipAttackTests(unittest.TestCase):
    def test_strict_bounds_fixture_priority_and_rotation_risk(self):
        weekly = {(6, i): (74, 1) for i in range(1, 11)}
        weekly.update({(5, 9): (20, 0), (5, 10): (20, 0)})
        kw = inputs(weekly)
        rows = [candidate(i) for i in range(1, 10)]
        rows[1].update(fixture_fdr=2.5)
        rows[6].update(start_probability=79)
        rows[7].update(availability_status="D")
        picks, status = select(rows, **kw)
        self.assertEqual([p["id"] for p in picks], [2, 1])
        self.assertEqual([p["exposure"] for p in picks], [7.0, 5.0])
        self.assertEqual(picks[0]["historical_starts"], 10)
        self.assertIn("2.5 out of five", spoken(picks, status)[0])
        self.assertEqual(len(spoken(picks, status)[1]), 2)
        self.assertNotIn("classification", rows[1])

    def test_exact_minutes_threshold_and_double_gw_start_count(self):
        kw = inputs({**{(1, i): (75, 1) for i in range(1, 11)}, (1, 1): (75, 2)})
        rows, _ = select([candidate(1)], **kw)
        self.assertEqual((rows[0]["historical_avg_minutes"], rows[0]["historical_starts"]), (75, 10))

    def test_exact_eo_missing_no_ownership_substitution_and_no_fetch(self):
        def fail(_):
            self.fail("Missing EO should not add historical network calls")
        kw = dict(inputs(), safe_eo=False, fetch=fail)
        picks, status = select([candidate(1, overall_ownership=6.0)], **kw)
        self.assertEqual(picks, [])
        self.assertIn("unavailable", spoken(picks, status)[0])
        self.assertEqual(spoken(picks, status)[1], [])

    def test_official_history_failure_has_no_loose_fallback(self):
        def unavailable(_):
            raise TimeoutError()
        picks, status = select([candidate(1)], **dict(inputs(), fetch=unavailable))
        self.assertEqual(picks, [])
        self.assertIn("MINUTES OR STARTS", status)
