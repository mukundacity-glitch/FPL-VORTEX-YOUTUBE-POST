import copy
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from day1_math.benchmark.walk_forward import walk_forward

D1 = "2026-10-10T10:00:00Z"
D2 = "2026-10-17T10:00:00Z"

class Reader:
    model_id = "reader"
    def predict(self, evidence):
        return [{"xpts": evidence["payload"]["value"]}]

class Mutator:
    model_id = "mutator"
    def predict(self, evidence):
        evidence["payload"]["value"] = 99
        return [{"xpts": 99}]

class WalkForwardTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        payload = {"value": 3}
        stamp = "2026-10-09T10:00:00Z"
        blob = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
        (self.root / "source.json").write_text(json.dumps(dict(payload=payload,
            observed_at=stamp, effective_at=stamp, evidence_class="original",
            sha256=hashlib.sha256(blob).hexdigest())))
        self.settled = []

    def settle(self, deadline):
        self.settled.append(deadline)
        return []

    def test_candidate_inputs_are_isolated(self):
        row = walk_forward([D1], self.root, [Mutator, Reader], self.settle)[0]
        self.assertEqual(row["predictions"]["reader"], [{"xpts": 3}])

    def test_equivalent_deadlines_rejected(self):
        with self.assertRaisesRegex(ValueError, "Duplicate deadlines"):
            walk_forward([D1, "2026-10-10T06:00:00-04:00"], self.root, [Reader], self.settle)
        self.assertEqual(self.settled, [])

    def test_generator_candidates_reused_across_folds(self):
        rows = walk_forward([D2, D1], self.root, (x for x in [Reader]), self.settle)
        self.assertEqual([list(r["predictions"]) for r in rows], [["reader"], ["reader"]])
        self.assertEqual(self.settled, [D1, D2])

    def test_empty_candidates_rejected(self):
        with self.assertRaisesRegex(ValueError, "No candidates"):
            walk_forward([D1], self.root, [], self.settle)
        self.assertEqual(self.settled, [])

    def test_candidate_identity_stable(self):
        ids = iter(["reader", "changed"])
        def factory():
            model = Reader()
            model.model_id = next(ids)
            return model
        with self.assertRaisesRegex(ValueError, "Candidate identity changed"):
            walk_forward([D1, D2], self.root, [factory], self.settle)
        self.assertEqual(self.settled, [D1])

    def test_predictions_detached_from_adapter_state(self):
        shared = [{"xpts": 3}]
        class Shared:
            model_id = "shared"
            def predict(self, evidence):
                return shared
        def settle(deadline):
            shared[0]["xpts"] = 99
            return []
        row = walk_forward([D1], self.root, [Shared], settle)[0]
        self.assertEqual(row["predictions"]["shared"], [{"xpts": 3}])

    def test_duplicate_candidate_rejected_before_settlement(self):
        with self.assertRaisesRegex(ValueError, "Duplicate candidate"):
            walk_forward([D1], self.root, [Reader, Reader], self.settle)
        self.assertEqual(self.settled, [])

    def test_empty_deadlines_rejected(self):
        with self.assertRaisesRegex(ValueError, "No deadlines"):
            walk_forward([], self.root, [Reader], self.settle)
        self.assertEqual(self.settled, [])



class SupervisedChronologyTests(unittest.TestCase):
    def build(self):
        snapshots,settlements=[],[]
        for gw in (1,2,3,4,5,37,38):
            from datetime import datetime, timezone, timedelta
            start=datetime(2024,8,1,tzinfo=timezone.utc)+timedelta(days=7*(gw-1))
            for h in (1,3):
                k=dict(season="2024-25",origin_gw=gw,horizon=h,entity_id=1,rules_version="official-2024-25")
                snapshots.append(dict(k,deadline=start.isoformat(),available_at=(start-timedelta(hours=1)).isoformat(),
                    evidence_class="historical_reconstruction",features={"prior_mean":float(gw)}))
                end=start+timedelta(days=7*(min(38,gw+h-1)-gw)+2)
                settlements.append(dict(k,settled_at=end.isoformat(),
                    complete=gw+h-1<=38,targets={"points":float(gw*10)}))
        return snapshots,settlements

    def run_folds(self,s,y):
        from day1_math.benchmark.walk_forward import supervised_folds
        class Spy:
            model_id="mean"
            def fit(self,x,y):
                self.mean=sum(r[0] for r in y)/len(y)
            def predict(self,x):
                assert all(len(r)==1 for r in x)
                return [{"points":self.mean} for _ in x]
        return supervised_folds(s,y,[Spy],feature_columns=("prior_mean",),
                                target_columns=("points",),horizons=(1,3))

    def test_multihorizon_future_label_shuffle(self):
        s,y=self.build()
        original=self.run_folds(s,y)
        altered=copy.deepcopy(y)
        for r in altered:
            if r["origin_gw"]>=4 or (r["origin_gw"]==3 and r["horizon"]==3):
                r["targets"]["points"]=-999.
        a=next(r for r in original if r["origin_gw"]==4 and r["horizon"]==3)
        b=next(r for r in self.run_folds(s,altered) if r["origin_gw"]==4 and r["horizon"]==3)
        self.assertEqual(a["training_rows"],1)
        self.assertEqual(a["predictions"],b["predictions"])
        self.assertNotEqual(a["settlements"],b["settlements"])
        self.assertEqual(a["evidence_classes"],["historical_reconstruction"])
        last=next(r for r in original if r["origin_gw"]==38 and r["horizon"]==3)
        self.assertEqual(last["horizon_status"],"truncated")

    def test_label_must_be_settled_even_if_gameweek_ended(self):
        s,y=self.build()
        next(r for r in y if r["origin_gw"]==1 and r["horizon"]==1)["settled_at"]="2024-09-01T00:00:00+00:00"
        fold=next(r for r in self.run_folds(s,y) if r["origin_gw"]==2 and r["horizon"]==1)
        self.assertEqual(fold["training_rows"],0)

    def test_reject_outcome_in_features_or_late_source(self):
        s,y=self.build()
        s[0]["features"]["points"]=1.
        with self.assertRaisesRegex(ValueError,"columns"):
            self.run_folds(s,y)
        s,y=self.build()
        s[0]["available_at"]=s[0]["deadline"]
        with self.assertRaisesRegex(ValueError,"Post-deadline"):
            self.run_folds(s,y)


if __name__ == "__main__":
    unittest.main()
