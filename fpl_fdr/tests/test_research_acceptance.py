import hashlib,json,tempfile,unittest
from pathlib import Path
from zipfile import ZipFile
from fpl_fdr.config import load
from fpl_fdr.research_acceptance import freeze_spec,holdout_rows,research_decision,audit_artifact


class AcceptanceTests(unittest.TestCase):
    def test_registration_and_missing_live_evidence_fail_closed(self):
        spec=freeze_spec('candidate',{'a':1},'2026-12-01T00:00:00Z','2026-12-02T00:00:00Z')
        row={'source':'original archive','spec_sha256':spec['sha256'],'original_provider_confirmed':True,'reconstructed':False,
             'forecast_at_utc':'2026-12-03T00:00:00Z','persisted_at_utc':'2026-12-03T01:00:00Z',
             'deadline_utc':'2026-12-04T00:00:00Z','kickoff_utc':'2026-12-04T12:00:00Z',
             'outcome_available_at_utc':'2026-12-04T16:00:00Z','fixture_id':1,'horizon':'0-2d'}
        self.assertEqual(holdout_rows([row],spec,required_source='original archive'),[row])
        self.assertEqual(holdout_rows([{**row,'reconstructed':True}],spec,required_source='original archive'),[])
        with self.assertRaises(ValueError):holdout_rows([row,row],spec,required_source='original archive')
        with self.assertRaises(ValueError):holdout_rows([row],{**spec,'candidate':'changed'},required_source='original archive')
        r=research_decision({'selection_passed':True},{'promotion_passed':True},load())
        self.assertEqual(r['production_model'],'incumbent')
        self.assertFalse(r['eligible_for_separate_integration_review'])
        self.assertFalse(r['production_promotion_allowed'])

    def test_even_complete_research_gate_never_changes_live_model(self):
        h={'passed':True,'fixtures':100,'gameweeks':10,'relative_gain':.02,'interval':{'lower':.001},
           'baseline':{'goals_rmse':1.,'cs_brier':.2},'challenger':{'goals_rmse':1.,'cs_brier':.19}}
        r=research_decision({'selection_passed':True},{'promotion_passed':True,'horizons':{'0-2d':h,'2-7d':h}},load(),
                            data_permissions_verified=True,protected_outputs_verified=True,independent_registration_verified=True)
        self.assertTrue(r['eligible_for_separate_integration_review'])
        self.assertFalse(r['production_promotion_allowed'])

    def test_artifact_rejects_unsafe_paths(self):
        with tempfile.TemporaryDirectory() as root:
            p=Path(root)/'test.zip'
            with ZipFile(p,'w') as z:z.writestr('../escape','bad')
            with self.assertRaises(ValueError):audit_artifact(p)


if __name__=='__main__':unittest.main()
