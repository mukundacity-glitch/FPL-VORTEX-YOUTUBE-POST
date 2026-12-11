from copy import deepcopy
import json
import unittest

from day1_math.decision_engine.effective_ownership import aggregate


class ObservedEffectiveOwnership(unittest.TestCase):
    def setUp(self):
        self.base = dict(season="2026-27", gameweek=14, cohort="Anonymous test cohort",
            settlement=dict(season="2026-27",gameweek=14,finished=True,data_checked=True,
                 deadline_at="2026-12-05T11:00:00Z",observed_at="2026-12-07T10:00:00Z"),
            observed_at="2026-12-07T12:00:00Z")
        self.normal = self.entry("anonymous_1", None, 1)

    def entry(self, handle, chip, captain):
        return dict(season="2026-27",gameweek=14,sample_id=handle,active_chip=chip,
                    observed_at="2026-12-07T11:00:00Z",
                    picks=[dict(player_id=i,multiplier=(3 if chip=="3xc" else 2) if i==captain
                                 else 1 if i<=11 or chip=="bboost" else 0) for i in range(1,16)])

    def test_ownership_is_not_eo_and_triple_captain_can_exceed_100(self):
        c=aggregate(**self.base,sample=[self.normal,self.entry("anonymous_2","3xc",1)])
        one=c["players"][0]
        self.assertEqual((one["ownership_percent"],one["effective_ownership_percent"]),(100,250))
        self.assertEqual(c["players"][-1]["effective_ownership_percent"],0)
        self.assertNotIn("anonymous_1",json.dumps(c))
        self.assertFalse(c["production_release_enabled"])

    def test_bench_boost_and_resolved_replacement_captain(self):
        b = self.entry("anonymous_2","bboost",2)
        self.normal["picks"][0]["multiplier"]=0
        self.normal["picks"][1]["multiplier"]=2
        c=aggregate(**self.base,sample=[self.normal,b])
        self.assertEqual(c["players"][1]["effective_ownership_percent"],200)
        self.assertEqual(c["players"][-1]["effective_ownership_percent"],50)

    def test_invalid_entry_and_clock_are_not_silently_averaged(self):
        future=deepcopy(self.normal)
        future["observed_at"]="2026-12-09T10:00:00Z"
        badentry=deepcopy(self.normal)
        badentry["picks"][1]["multiplier"]=2
        poorchip=self.entry("anonymous_2","3xc",1)
        poorchip["picks"][0]["multiplier"]=2
        for sample in ([self.normal,self.normal],[future],[badentry],[poorchip]):
            with self.subTest(sample=sample), self.assertRaises(ValueError):
                aggregate(**self.base,sample=sample)
        with self.assertRaisesRegex(ValueError,"settled"):
            aggregate(**{**self.base,"settlement":{**self.base["settlement"],"data_checked":False}},sample=[self.normal])
